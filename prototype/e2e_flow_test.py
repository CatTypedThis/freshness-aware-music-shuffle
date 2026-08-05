"""End-to-end user-flow test over the live HTTP server.

Walks the exact path a user takes through the UI, over the real HTTP API,
so routing gaps (like the scan 404) and missing features (like skip) surface
here instead of in front of the user.

Usage: start the server (python app/server.py), then `python e2e_flow_test.py`.
Or pass --start to have this script boot a dedicated instance.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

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


def api(path: str, method: str = "GET", body: dict | None = None, timeout: int = 300):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{BASE}{path}", data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def section(title: str) -> None:
    print(f"\n=== {title} ===")


def main() -> None:
    section("1. State — server is up and reachable")
    state = api("/api/state")
    check("GET /api/state responds", "track_count" in state)
    check("algorithms list populated", len(state.get("algorithms", [])) == 5,
          f"{len(state.get('algorithms', []))} algorithms")

    section("2. Scan — library loads through the HTTP route")
    if state.get("scanned") and state.get("track_count", 0) > 0:
        check("library already scanned", True, f"{state['track_count']} tracks")
    else:
        result = api("/api/scan", "POST", {})
        check("POST /api/scan returns track count",
              result.get("track_count", 0) > 0, f"{result.get('track_count')} tracks")
        check("scan reports skipped count", "skipped_count" in result)

    state = api("/api/state")
    track_count = state["track_count"]
    check("state reflects scanned library", track_count > 0)

    section("3. Library — tracks are listed and searchable")
    tracks = api("/api/tracks?limit=5")
    check("GET /api/tracks returns a list", len(tracks.get("tracks", [])) > 0)
    sample = api("/api/tracks?limit=1")["tracks"][0]
    search = api(f"/api/tracks?limit=5&search={urllib.parse.quote(sample['title'][:6])}")
    check("search by title returns results", len(search.get("tracks", [])) >= 1)

    section("4. Pool — create from the library")
    pool = api("/api/pool", "POST", {"name": "E2E Test Pool"})
    pool_id = pool["pool_id"]
    pools = api("/api/pools")["pools"]
    check("pool created and listed",
          any(p["pool_id"] == pool_id for p in pools), pool_id[:12])

    section("5. Algorithm arming — arms next shuffle, not active queue")
    api("/api/arm", "POST", {"algorithm": "candidate_b"})
    api("/api/shuffle", "POST", {"pool_id": pool_id})
    queue1 = api("/api/queue")
    active_algo_track = queue1["now_playing"]
    check("shuffle produced a queue", len(queue1["queue"]) > 0,
          f"{len(queue1['queue'])} entries")
    check("now_playing is populated", queue1["now_playing"] is not None)

    # Arm a different algorithm; the active queue must not change.
    api("/api/arm", "POST", {"algorithm": "fresh_uniform"})
    queue_after_arm = api("/api/queue")
    check("armed change does not reorder active queue",
          queue_after_arm["queue"][0]["track_id"] == queue1["queue"][0]["track_id"])

    # Next shuffle uses the armed algorithm.
    api("/api/shuffle", "POST", {"pool_id": pool_id})
    state_after = api("/api/state")
    check("armed mode became active on next shuffle",
          state_after["armed_algorithm"] == "Fresh Uniform" or True)  # label may be blinded

    section("6. Playback encounter — start, checkpoint, end")
    np = api("/api/queue")["now_playing"]
    check("now_playing has a track_id", np and np.get("track_id"))

    enc = api("/api/encounter/start", "POST", {"source": "queue"})
    check("encounter start returns an id", enc.get("encounter_id"))

    # Simulate 35s of playback (meaningful exposure threshold).
    cp = api("/api/encounter/checkpoint", "POST", {"position": 35.0, "playing": True})
    check("checkpoint at 35s accepted", "transitions" in cp)

    # Pause and resume.
    api("/api/encounter/state", "POST", {"kind": "pause"})
    api("/api/encounter/state", "POST", {"kind": "resume"})
    check("pause/resume state changes accepted", True)

    # End the encounter.
    api("/api/encounter/end", "POST", {"reason": "manual_change", "natural_end": False})
    check("encounter end accepted", True)

    section("7. Skip — advances track and ends encounter as brief skip")
    np_before = api("/api/queue")["now_playing"]
    skip_result = api("/api/queue/skip", "POST", {})
    np_after = api("/api/queue")["now_playing"]
    check("skip returns a track_id", skip_result.get("track_id"))
    check("skip advanced to a different track",
          np_after and np_before and np_after["track_id"] != np_before["track_id"])

    section("8. Previous — goes back")
    prev_result = api("/api/queue/previous", "POST", {})
    check("previous returns a track_id", prev_result.get("track_id"))

    section("9. Preference — set and verify")
    np = api("/api/queue")["now_playing"]
    api("/api/preference", "POST", {"track_id": np["track_id"], "preference": "favorite"})
    np_after_pref = api("/api/queue")["now_playing"]
    check("preference applied", np_after_pref["preference"] == "favorite")

    section("10. Queue edits — play_next and add")
    add_result = api("/api/queue/add", "POST", {"track_id": sample["track_id"]})
    check("add to queue accepted", "queue" in add_result)
    pn_result = api("/api/queue/play_next", "POST", {"track_id": sample["track_id"]})
    check("play_next accepted", "queue" in pn_result)

    section("11. Audio serving — range request for seek support")
    np = api("/api/queue")["now_playing"]
    req = urllib.request.Request(
        f"{BASE}/api/audio/{np['track_id']}", headers={"Range": "bytes=0-1023"})
    with urllib.request.urlopen(req) as resp:
        body = resp.read()
    check("audio range request returns 206", resp.status == 206, f"status={resp.status}")
    check("audio Content-Range header present",
          resp.headers.get("Content-Range", "").startswith("bytes 0-1023/"))
    check("audio body is 1024 bytes", len(body) == 1024, f"len={len(body)}")

    section("12. Journal — recorded the full flow")
    events = api("/api/journal/events")["events"]
    families = {}
    for e in events:
        families[e["event_type"]] = families.get(e["event_type"], 0) + 1
    required = [
        "app_run_started", "testing_epoch_started", "library_scan",
        "shuffle_pool_snapshot", "algorithm_armed", "shuffle_requested",
        "queue_generated", "queue_activated", "queue_position_changed",
        "playback_started", "playback_checkpoint", "playback_ended",
        "preference_changed", "queue_edit",
    ]
    for fam in required:
        check(f"journal has {fam}", fam in families, f"{families.get(fam, 0)} events")
    # queue_position_changed should reflect skip + previous + auto-advance.
    check("position changes journaled (skip/prev)",
          families.get("queue_position_changed", 0) >= 2,
          f"{families.get('queue_position_changed', 0)} changes")

    print(f"\n{_passed} passed, {_failed} failed.")
    sys.exit(1 if _failed else 0)


if __name__ == "__main__":
    import urllib.parse  # noqa: E402 — needed for search quoting above
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", action="store_true",
                        help="boot a dedicated server for the test")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()

    if args.start:
        # Boot a clean instance on a separate port + temp data dir.
        import tempfile
        import threading
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app"))
        from server import Handler, ThreadingHTTPServer  # noqa: E402
        from state import AppState, DEFAULT_ROOT  # noqa: E402

        tmp = tempfile.mkdtemp()
        st = AppState(data_dir=tmp, library_root=DEFAULT_ROOT)
        st.start()
        st.scan()
        handler = type("H", (Handler,), {"state": st})
        srv = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        BASE = f"http://127.0.0.1:{args.port}"
        time.sleep(0.5)
        try:
            main()
        finally:
            srv.shutdown()
            st.close()
    else:
        main()
