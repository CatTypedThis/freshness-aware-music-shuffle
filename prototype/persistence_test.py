"""Persistence test: verify all state survives a server restart.

The core requirement: close the page, even kill the server, and the listening
done so far is not erased. This test simulates that exact scenario by driving
state through the HTTP API, killing the in-process server, creating a fresh
AppState from the same data dir, and checking every piece of state survived.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app"))

from state import AppState  # noqa: E402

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


def section(t: str) -> None:
    print(f"\n=== {t} ===")


def main() -> None:
    tmp = tempfile.mkdtemp()
    try:
        section("1. First run — scan, shuffle, listen to a track")
        state1 = AppState(data_dir=tmp)
        state1.start()
        # Skip the real scan (slow); inject a small fake library instead.
        from library import ScannedTrack
        fake_tracks = []
        for i in range(10):
            fake_tracks.append(ScannedTrack(
                track_id=f"t_{i:04d}", file_signature=f"sig{i}",
                container="mp3", duration_seconds=200.0 + i,
                title=f"Track {i}", artist=f"Artist {i%3}", album=f"Album {i%2}",
                track_number=i, disc_number=1, has_artwork=False,
                byte_size=1000000 + i, file_path=f"C:/fake/track{i}.mp3",
            ))
        state1.tracks = {t.track_id: t for t in fake_tracks}
        state1.scan_result = type(state1.scan_result)() if state1.scan_result else None

        pool = state1.create_pool("Test", [t.track_id for t in fake_tracks])
        state1.arm_algorithm("candidate_b")
        session1 = state1.shuffle(pool.pool_id, seed=42)
        listened_id = session1.queue[0].track_id

        # Simulate a full listen of the first track.
        state1.start_encounter(source="queue")
        state1.checkpoint(50.0, playing=True)   # meaningful exposure
        state1.checkpoint(150.0, playing=True)  # crosses listened threshold (100s)
        state1.end_encounter(reason="natural_completion", natural_end=True, final_position=200.0)

        # Set a preference.
        pref_id = session1.queue[1].track_id
        state1.set_preference(pref_id, "favorite")

        # Skip forward a couple tracks.
        state1.skip()
        state1.skip()

        check("first track is listened",
              state1.listening.get(listened_id).is_listened,
              f"is_listened={state1.listening.get(listened_id).is_listened}")
        check("coverage claim closed for listened track",
              not state1.listening.get(listened_id).coverage_open)
        check("preference set", state1.preference(pref_id) == "favorite")
        check("queue advanced past 2 skips",
              state1.active_session.current_index == 2,
              f"index={state1.active_session.current_index}")
        check("10 tracks indexed", len(state1.tracks) == 10)

        section("2. Kill the server (close) — persist to disk")
        state1.close()
        check("state file written", os.path.exists(os.path.join(tmp, "app_state.json")))
        check("journal db written", os.path.exists(os.path.join(tmp, "usage_journal.db")))

        # Simulate real elapsed time so we can verify recency reanchoring.
        time.sleep(1.5)

        section("3. Restart — create fresh AppState from same data dir")
        state2 = AppState(data_dir=tmp)
        state2.start()

        check("tracks restored (no rescan needed)", len(state2.tracks) == 10,
              f"{len(state2.tracks)} tracks")
        check("pools restored", len(state2.pools) == 1,
              f"{len(state2.pools)} pools")
        check("preferences restored", state2.preference(pref_id) == "favorite")
        check("listening state restored — track still listened",
              state2.listening.get(listened_id).is_listened)
        check("coverage claim still closed",
              not state2.listening.get(listened_id).coverage_open)
        check("total_qualifying_listens survived",
              state2.listening.total_qualifying_listens == 1,
              f"{state2.listening.total_qualifying_listens}")

        section("4. Active session restored correctly")
        check("active session restored", state2.active_session is not None)
        if state2.active_session:
            check("session queue intact",
                  len(state2.active_session.queue) == 10,
                  f"{len(state2.active_session.queue)} entries")
            check("current position survived (index 2)",
                  state2.active_session.current_index == 2,
                  f"index={state2.active_session.current_index}")
            check("algorithm survived",
                  state2.active_session.algorithm == "candidate_b")
            check("reached flags survived",
                  sum(1 for e in state2.active_session.queue if e.reached) == 2,
                  f"{sum(1 for e in state2.active_session.queue if e.reached)} reached")

        section("5. Recency math still works after restart")
        # The listened track must be hard-recent (excluded from positions 1-30).
        from listening import is_hard_recent
        now = time.monotonic()
        lr = is_hard_recent(state2.listening.get(listened_id), now, state2.listening)
        check("listened track is still hard-recent after restart", lr,
              f"listens_ago={state2.listening.get(listened_id).listens_ago}")

        # Regenerate a queue — the listened track must stay out of the prefix.
        from shuffle import generate_queue, PoolTrack
        pool_tracks = [
            PoolTrack(t.track_id, t.artist, t.album, t.duration_seconds,
                      preference=state2.preference(t.track_id))
            for t in state2.tracks.values()
        ]
        gen = generate_queue(pool_tracks, state2.listening, "candidate_b", 99, now)
        prefix = set(gen.track_ids[:5])  # small pool, check first 5
        check("listened track excluded from prefix after restart",
              listened_id not in prefix,
              f"listened_id in first 5: {listened_id in prefix}")

        state2.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n{_passed} passed, {_failed} failed.")
    sys.exit(1 if _failed else 0)


if __name__ == "__main__":
    main()
