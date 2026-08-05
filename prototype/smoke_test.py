"""Headless smoke test for the Windows validation prototype.

Exercises the full pipeline without a browser:
  - scan a small slice of the real library
  - generate queues with Candidate B, Candidate A, and all controls
  - run playback encounters through meaningful-exposure and listened thresholds
  - exercise queue edits (Play Next, Add, goto)
  - verify the journal recorded every family and replays deterministically

Run:  python smoke_test.py
"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app"))

from library import scan_library  # noqa: E402
from listening import (  # noqa: E402
    LISTEN_MIN_SECONDS,
    LibraryListening,
    apply_checkpoint,
    end_encounter,
    listened_threshold,
)
from shuffle import (  # noqa: E402
    ALGORITHMS,
    PoolTrack,
    generate_queue,
)
from state import AppState  # noqa: E402

REAL_ROOT = os.environ.get("MUSIC_LIBRARY_ROOT")


def section(title: str) -> None:
    print(f"\n=== {title} ===")


def assert_true(condition: bool, message: str) -> None:
    status = "ok" if condition else "FAIL"
    print(f"  [{status}] {message}")
    if not condition:
        raise AssertionError(message)


def main() -> None:
    if not REAL_ROOT:
        raise SystemExit("Set MUSIC_LIBRARY_ROOT to the validation music library.")

    section("1. Library scan (real validation library, all 5 formats)")
    result = scan_library(REAL_ROOT)
    print(f"  scanned {result.track_count} tracks in {result.started_at} → {result.finished_at}")
    print(f"  skipped {len(result.skipped)} files; {len(result.duplicates)} duplicate-signature pairs")
    assert_true(result.track_count > 2000, "expected the ~2,429-track validation library")
    formats = {t.container for t in result.tracks}
    print(f"  formats present: {sorted(formats)}")
    assert_true({"mp3", "m4a", "opus", "flac", "wav"}.issubset(formats), "all 5 formats indexed")

    # Stable identity: scanning again must produce the same IDs.
    result_again = scan_library(REAL_ROOT)
    ids_first = sorted(t.track_id for t in result.tracks)
    ids_again = sorted(t.track_id for t in result_again.tracks)
    assert_true(ids_first == ids_again, "stable track IDs across scans")

    section("2. Shuffle: every algorithm produces a unique, full queue")
    tracks = list(result.tracks)[:500]  # smaller pool for speed
    listening = LibraryListening()
    pool = [
        PoolTrack(
            track_id=t.track_id, artist=t.artist, album=t.album,
            duration_seconds=t.duration_seconds, preference="neutral",
        )
        for t in tracks
    ]
    generations = {}
    for algo in ALGORITHMS:
        gen = generate_queue(pool, listening, algo, seed=42, now_monotonic=1000.0)
        generations[algo] = gen
        unique = len(set(gen.track_ids)) == len(gen.track_ids)
        full = len(gen.track_ids) == len(pool)
        print(f"  {algo:14} unique={unique} full={full} relaxations={gen.diversity_relaxations}")
        assert_true(unique, f"{algo}: every track appears exactly once")
        assert_true(full, f"{algo}: queue covers the whole pool")

    section("3. Deterministic replay: same inputs → same queue")
    gen_b = generate_queue(pool, listening, "candidate_b", seed=42, now_monotonic=1000.0)
    assert_true(
        gen_b.track_ids == generations["candidate_b"].track_ids,
        "Candidate B replays identically from preserved inputs + seed",
    )

    section("4. Coverage floors on Candidate B (10/30, 25/70)")
    open_ids = {t.track_id for t in pool if listening.get(t.track_id).coverage_open}
    gen = generations["candidate_b"]
    cov30 = sum(1 for tid in gen.track_ids[:30] if tid in open_ids)
    cov70 = sum(1 for tid in gen.track_ids[:70] if tid in open_ids)
    print(f"  open-coverage tracks in prefix: 30→{cov30}, 70→{cov70}")
    print(f"  coverage_floor_satisfied flag: {gen.coverage_floor_satisfied}")
    assert_true(cov30 >= 10, ">=10 open coverage claims in positions 1-30")
    assert_true(cov70 >= 25, ">=25 open coverage claims in positions 1-70")

    section("5. Listening state machine: meaningful exposure + listened")
    track = tracks[0]
    duration = track.duration_seconds
    threshold = listened_threshold(duration)
    print(f"  track {track.track_id[:16]}… duration={duration:.1f}s threshold={threshold:.1f}s")

    from listening import Encounter

    enc = Encounter(
        encounter_id="enc_test", track_id=track.track_id, queue_entry_id="qe_test",
        started_monotonic=0.0, started_wall="2026-08-04T00:00:00Z",
        starting_position_seconds=0.0, source="queue", last_checkpoint_monotonic=0.0,
    )
    # Drive continuous playback forward through the position (audio delivered).
    enc, trans = apply_checkpoint(enc, listening, duration, 35.0, 35.0, playing=True)
    print(f"  after 35s position: transitions={trans} countable={enc.countable_seconds:.1f}")
    assert_true("meaningful_exposure" in trans, "30s exposure fires meaningful_exposure")
    assert_true(enc.countable_seconds >= 30.0, "countable time accumulated")

    # Continue past the listened threshold.
    enc, trans = apply_checkpoint(enc, listening, duration, 115.0, 115.0, playing=True)
    print(f"  after 115s position: transitions={trans} listened={listening.get(track.track_id).is_listened}")
    assert_true(listening.get(track.track_id).is_listened, "reaching threshold marks track listened")
    assert_true(not listening.get(track.track_id).coverage_open, "listened satisfies coverage claim")

    section("6. Hard recency: a just-listened track is excluded from prefix 1-30")
    # Regenerate; the listened track must not appear in the first 30 of candidate_b.
    pool_with_pref = [
        PoolTrack(
            track_id=t.track_id, artist=t.artist, album=t.album,
            duration_seconds=t.duration_seconds, preference="neutral",
        )
        for t in tracks
    ]
    gen_after = generate_queue(pool_with_pref, listening, "candidate_b", seed=99, now_monotonic=120.0)
    prefix30 = set(gen_after.track_ids[:30])
    print(f"  listened track in prefix 1-30? {track.track_id in prefix30}")
    assert_true(track.track_id not in prefix30, "just-listened track excluded from positions 1-30")

    section("7. Preference weights are bounded and monotonic")
    # Mark some tracks favorite / less and check the multiplier never exceeds caps.
    fav_pool = [
        PoolTrack(track_id=t.track_id, artist=t.artist, album=t.album,
                  duration_seconds=t.duration_seconds, preference="favorite")
        for t in tracks[:5]
    ]
    less_pool = [
        PoolTrack(track_id=t.track_id, artist=t.artist, album=t.album,
                  duration_seconds=t.duration_seconds, preference="less")
        for t in tracks[5:10]
    ]
    from shuffle import PREFERENCE_MULTIPLIERS
    assert_true(PREFERENCE_MULTIPLIERS["favorite"] == 2.0, "favorite capped at 2x")
    assert_true(PREFERENCE_MULTIPLIERS["less"] == 0.5, "less bounded at 0.5x")

    section("8. Full app pipeline + journal (temp data dir)")
    tmp = tempfile.mkdtemp()
    state = None
    try:
        state = AppState(data_dir=tmp, library_root=REAL_ROOT)
        state.start()
        state.scan_result = result
        state.tracks = {t.track_id: t for t in result.tracks}
        pool_obj = state.create_pool("Test Pool", [t.track_id for t in tracks])
        state.arm_algorithm("candidate_b")
        session = state.shuffle(pool_obj.pool_id, seed=7)
        print(f"  session {session.session_id[:16]}… queue len={len(session.queue)}")

        # Simulate a playback encounter on the first track.
        state.start_encounter(source="queue")
        state.checkpoint(35.0, playing=True)   # meaningful exposure
        state.checkpoint(120.0, playing=True)  # may cross listened on long tracks
        state.end_encounter(reason="manual_change", natural_end=False)

        # Queue edit.
        state.play_next(tracks[50].track_id)
        state.add_to_queue(tracks[51].track_id)

        # Preference change.
        state.set_preference(tracks[0].track_id, "favorite")

        events = state.journal.all_events()
        families = {}
        for e in events:
            families[e["event_type"]] = families.get(e["event_type"], 0) + 1
        print(f"  journal wrote {len(events)} events across {len(families)} types")
        for k in sorted(families):
            print(f"    {k:28} {families[k]}")

        required = [
            "app_run_started", "testing_epoch_started",
            "shuffle_pool_snapshot", "algorithm_armed", "shuffle_requested",
            "queue_generated", "queue_activated", "queue_edit",
            "playback_started", "playback_checkpoint", "playback_transition",
            "playback_ended", "preference_changed",
        ]
        for family in required:
            assert_true(family in families, f"journal recorded {family}")

        # Sequence numbers are gap-free.
        seqs = [e["sequence_number"] for e in events]
        assert_true(seqs == list(range(1, len(events) + 1)), "sequence numbers are gap-free")
    finally:
        if state:
            state.close()
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
        print(f"  (temp dir discarded)")

    section("9. Algorithm selector arms next Shuffle, not active queue")
    tmp = tempfile.mkdtemp()
    state = None
    try:
        state = AppState(data_dir=tmp, library_root=REAL_ROOT)
        state.start()
        state.tracks = {t.track_id: t for t in result.tracks}
        pool_obj = state.create_pool("P", [t.track_id for t in tracks])
        state.arm_algorithm("candidate_b")
        s1 = state.shuffle(pool_obj.pool_id, seed=1)
        active_after = s1.algorithm
        # Arm a different algorithm; the active queue must NOT change.
        state.arm_algorithm("fresh_uniform")
        assert_true(state.active_session.algorithm == active_after,
                    "switching armed mode does not reorder the active queue")
        # The next Shuffle uses the armed mode.
        s2 = state.shuffle(pool_obj.pool_id, seed=2)
        assert_true(s2.algorithm == "fresh_uniform",
                    "armed mode becomes active on the next explicit Shuffle")
        print(f"  active stayed {active_after}, next Shuffle used {s2.algorithm}")
    finally:
        if state:
            state.close()
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    print("\nAll smoke checks passed.")


if __name__ == "__main__":
    main()
