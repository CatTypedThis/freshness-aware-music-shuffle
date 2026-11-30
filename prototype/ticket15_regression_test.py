"""Regression tests for ticket 15: seek inflation and sub-checkpoint loss.

Reproduces the exact scenarios documented in the ticket, mirroring how the
real frontend reports events:

Bug 1 — forward seeks must not count as delivered audio.
    Play 0→10s (checkpoint), seek to 40s (seeked checkpoint), play to 45s.
    True audible = 15s (0-10 + 40-45). The 30s seek jump must NOT count.

Bug 2 — short listens ending before the first checkpoint must not lose data.
    Play 0→20s then skip. No timeupdate checkpoint fired. The skip sends
    encounter/end with position=20.0. True audible = 20s.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app"))

BASE = "http://127.0.0.1:8765"
_passed = 0
_failed = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global _passed, _failed
    status = "ok" if ok else "FAIL"
    print(f"  [{status}] {label}" + (f"  ({detail})" if detail else ""))
    if ok:
        _passed += 1
    else:
        _failed += 1


def api(path: str, method: str = "GET", body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{BASE}{path}", data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def section(title: str) -> None:
    print(f"\n=== {title} ===")


def main() -> None:
    section("Setup — ensure library, pool, and a fresh shuffle")
    state = api("/api/state")
    if not state.get("scanned"):
        api("/api/scan", "POST", {})
    pools = api("/api/pools")["pools"]
    pool_id = (api("/api/pool", "POST", {"name": "Regression"})["pool_id"]
               if not pools else pools[0]["pool_id"])
    api("/api/shuffle", "POST", {"pool_id": pool_id})

    section("Bug 1 — forward seek must not count as delivered audio")
    np = api("/api/queue")["now_playing"]
    api("/api/encounter/start", "POST", {"source": "queue"})

    # Real playback 0→10s (no seek flag = continuous playback).
    api("/api/encounter/checkpoint", "POST", {"position": 10.0, "playing": True})
    # Seek 10→40s: frontend sends seeked=true so the jump banks zero.
    api("/api/encounter/checkpoint", "POST", {"position": 40.0, "playing": True, "seeked": True})
    # Real playback 40→45s.
    api("/api/encounter/checkpoint", "POST", {"position": 45.0, "playing": True})
    api("/api/encounter/end", "POST", {"reason": "manual_change", "natural_end": False, "position": 45.0})

    events = api("/api/journal/events")["events"]
    ended = [e for e in events if e["event_type"] == "playback_ended" and e.get("track_id") == np["track_id"]]
    check("encounter ended event exists", len(ended) > 0)
    if ended:
        recorded = ended[-1]["payload"]["countable_seconds"]
        check(
            "seek did NOT inflate countable time",
            13.0 <= recorded <= 17.0,
            f"recorded={recorded:.1f}s (expected ~15s: 10s + 5s, seek excluded; bug would show ~45s)",
        )

    section("Bug 2 — short listen before first checkpoint must not lose data")
    np2 = api("/api/queue")["now_playing"]
    api("/api/encounter/start", "POST", {"source": "queue"})
    # No checkpoint calls — simulate user skipping at 20s before timeupdate fires.
    # The end path banks the interval 0→20 via final_position.
    api("/api/encounter/end", "POST", {"reason": "brief_skip", "natural_end": False, "position": 20.0})
    api("/api/queue/skip", "POST", {})

    events = api("/api/journal/events")["events"]
    ended2 = [e for e in events if e["event_type"] == "playback_ended" and e.get("track_id") == np2["track_id"]]
    check("short-listen encounter ended event exists", len(ended2) > 0)
    if ended2:
        recorded2 = ended2[-1]["payload"]["countable_seconds"]
        check(
            "short listen captured ~20s (not zero)",
            18.0 <= recorded2 <= 22.0,
            f"recorded={recorded2:.1f}s (expected ~20s; bug would show 0s)",
        )

    section("Bug 1 regression — no-seek continuous playback still counts fully")
    # Verify normal playback without any seek still accumulates correctly.
    np3 = api("/api/queue")["now_playing"]
    api("/api/encounter/start", "POST", {"source": "queue"})
    api("/api/encounter/checkpoint", "POST", {"position": 0.0, "playing": True})
    api("/api/encounter/checkpoint", "POST", {"position": 50.0, "playing": True})
    api("/api/encounter/end", "POST", {"reason": "manual_change", "natural_end": False, "position": 50.0})
    events = api("/api/journal/events")["events"]
    ended3 = [e for e in events if e["event_type"] == "playback_ended" and e.get("track_id") == np3["track_id"]]
    if ended3:
        recorded3 = ended3[-1]["payload"]["countable_seconds"]
        check(
            "continuous playback counts fully (no false seek detection)",
            48.0 <= recorded3 <= 52.0,
            f"recorded={recorded3:.1f}s (expected ~50s)",
        )

    print(f"\n{_passed} passed, {_failed} failed.")
    sys.exit(1 if _failed else 0)


if __name__ == "__main__":
    import argparse  # noqa: E402
    import test_harness  # noqa: E402

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8770,
                        help="port for the isolated TEST server (must not be 8765)")
    args = parser.parse_args()

    if args.port == test_harness.LIVE_PORT:
        print(f"REFUSING to run: --port {test_harness.LIVE_PORT} is the live "
              f"server. This test must use an isolated instance.")
        sys.exit(2)

    BASE, srv, st, tmp = test_harness.boot_isolated_server(args.port)
    try:
        main()
    finally:
        test_harness.shutdown_isolated_server(srv, st, tmp)
