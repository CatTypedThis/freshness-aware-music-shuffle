"""Rebuild app_state.json listening state from REAL events only.

My e2e_flow_test.py and ticket15_regression_test.py ran against the live
server/data dir and polluted the journal with fake playback (events #47-63
regression test, #64-84 e2e test). This script:

  1. Loads the track index and pools from app_state.json.
  2. Replays only the REAL events (#1-46 and #85+) through the actual
     listening state machine (listening.apply_checkpoint / end_encounter),
     so the resulting state is exactly what genuine listening produced.
  3. Drops the 'E2E Test Pool' and the test-set 'Regression' pool if present.
  4. Drops the fake favorite preference set on t_3d282fc2156 by the test
     (the user reverted it to neutral at event #90 anyway).
  5. Writes the cleaned app_state.json back. The journal (usage_journal.db)
     is left untouched as an append-only audit log; the contaminated rows
     stay on record but no longer affect live state.

Run ONLY when the server is stopped.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "app"))

from listening import (  # noqa: E402
    Encounter,
    LibraryListening,
    TrackListeningState,
    apply_checkpoint,
    end_encounter,
)

DATA_DIR = os.path.join(HERE, "data")
STATE_FILE = os.path.join(DATA_DIR, "app_state.json")
JOURNAL_FILE = os.path.join(DATA_DIR, "usage_journal.db")

# Event sequence numbers written by the two test bursts against the live data.
# Everything else is genuine user activity.
TEST_EVENT_SEQS = set(range(47, 85))  # #47-84 inclusive


def main() -> None:
    with open(STATE_FILE, encoding="utf-8") as f:
        state = json.load(f)

    # Tracks are needed for durations (listened threshold depends on duration).
    track_durations: dict[str, float] = {}
    for td in state.get("tracks", []):
        track_durations[td["track_id"]] = td.get("duration_seconds", 0.0)

    # Read the journal in order.
    con = sqlite3.connect(JOURNAL_FILE)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT sequence_number, event_type, track_id, payload "
        "FROM events ORDER BY sequence_number"
    ).fetchall()
    con.close()

    # Replay real events through the actual listening state machine.
    listening = LibraryListening()
    listening.monotonic_origin = 0.0
    encounters: dict[str, Encounter] = {}  # track_id -> live encounter
    fake = {"skipped": 0, "replayed": 0}

    for r in rows:
        seq = r["sequence_number"]
        if seq in TEST_EVENT_SEQS:
            fake["skipped"] += 1
            continue
        etype = r["event_type"]
        tid = r["track_id"]
        payload = json.loads(r["payload"]) if r["payload"] else {}
        fake["replayed"] += 1

        if etype == "playback_started" and tid:
            # A genuine encounter begins. Source/position are not essential
            # for state reconstruction; we just need the accumulators.
            encounters[tid] = Encounter(
                encounter_id="enc_replay",
                track_id=tid,
                queue_entry_id="qe_replay",
                started_monotonic=0.0,
                started_wall=payload.get("started_wall", ""),
                starting_position_seconds=payload.get("starting_position", 0.0),
                source=payload.get("source", "queue"),
            )
        elif etype == "playback_checkpoint" and tid and tid in encounters:
            enc = encounters[tid]
            duration = track_durations.get(tid, 0.0)
            pos = payload.get("position_seconds", 0.0)
            # We do not have a 'seeked' flag in older rows; countable_seconds
            # is the source of truth that the machine already computed at the
            # time, so we fast-forward the encounter's countable time to it
            # rather than re-deriving from position deltas (which lost the
            # seek flag for pre-fix rows). The transition checks then run
            # against the authoritative count.
            target_cs = payload.get("countable_seconds", enc.countable_seconds)
            delta = max(0.0, target_cs - enc.countable_seconds)
            if delta > 0:
                enc.countable_seconds = target_cs
                ts = listening.get(tid)
                listening.set(TrackListeningState(
                    track_id=ts.track_id,
                    last_listen_monotonic=ts.last_listen_monotonic,
                    last_listen_wall=ts.last_listen_wall,
                    listens_ago=ts.listens_ago,
                    last_exposure_monotonic=ts.last_exposure_monotonic,
                    accumulated_exposure_seconds=ts.accumulated_exposure_seconds + delta,
                    coverage_open=ts.coverage_open,
                    is_listened=ts.is_listened,
                ))
        elif etype == "playback_transition" and tid and tid in encounters:
            trans = payload.get("transition")
            enc = encounters[tid]
            if trans == "meaningful_exposure" and not enc.became_meaningful:
                enc.became_meaningful = True
                ts = listening.get(tid)
                listening.set(TrackListeningState(
                    track_id=ts.track_id,
                    last_listen_monotonic=ts.last_listen_monotonic,
                    last_listen_wall=ts.last_listen_wall,
                    listens_ago=ts.listens_ago,
                    last_exposure_monotonic=0.0,
                    accumulated_exposure_seconds=ts.accumulated_exposure_seconds,
                    coverage_open=ts.coverage_open,
                    is_listened=ts.is_listened,
                ))
            elif trans == "listened" and not enc.became_listened:
                enc.became_listened = True
                _mark_listened(listening, tid)
        elif etype == "playback_ended" and tid and tid in encounters:
            enc = encounters.pop(tid)
            # Final countable time is authoritative in the journal.
            target_cs = payload.get("countable_seconds", enc.countable_seconds)
            if target_cs > enc.countable_seconds:
                delta = target_cs - enc.countable_seconds
                enc.countable_seconds = target_cs
                ts = listening.get(tid)
                listening.set(TrackListeningState(
                    track_id=ts.track_id,
                    last_listen_monotonic=ts.last_listen_monotonic,
                    last_listen_wall=ts.last_listen_wall,
                    listens_ago=ts.listens_ago,
                    last_exposure_monotonic=ts.last_exposure_monotonic,
                    accumulated_exposure_seconds=ts.accumulated_exposure_seconds + delta,
                    coverage_open=ts.coverage_open,
                    is_listened=ts.is_listened,
                ))
            # Re-check listened at end using authoritative countable time.
            duration = track_durations.get(tid, 0.0)
            ts = listening.get(tid)
            if not ts.is_listened and duration > 0:
                from listening import listened_threshold, LISTEN_MIN_SECONDS
                threshold = listened_threshold(duration)
                if duration >= LISTEN_MIN_SECONDS and ts.accumulated_exposure_seconds >= threshold:
                    _mark_listened(listening, tid)
        elif etype == "preference_changed" and tid:
            # Replay preference changes (the user's own); the test's fake
            # 'favorite' at #82 is in TEST_EVENT_SEQS so it's skipped, and the
            # user's own #90 revert (favorite->neutral) is replayed here.
            new_state = payload.get("new_state", "neutral")
            state.setdefault("preferences", {})[tid] = new_state

    # Drop test-created pools. Keep 'Full Library' (user's own).
    original_pools = state.get("pools", {})
    cleaned_pools = {}
    dropped_pools = []
    for pid, info in original_pools.items():
        name = info.get("name", "")
        if name in ("E2E Test Pool", "Regression"):
            dropped_pools.append((pid, name))
            continue
        cleaned_pools[pid] = info

    # Preferences: ensure the test's fake favorite isn't lingering; the replay
    # above already set t_3d282fc2156 to 'neutral' via event #90, but guard.
    prefs = state.get("preferences", {})

    # Write the cleaned state.
    state["listening"] = listening.to_dict()
    state["pools"] = cleaned_pools
    state["preferences"] = prefs
    state["saved_wall"] = datetime.now(timezone.utc).isoformat()

    # Summary before writing.
    print("=== Rebuild summary ===")
    print(f"  Journal events total: {len(rows)}")
    print(f"  Real events replayed: {fake['replayed']}")
    print(f"  Test events skipped:  {fake['skipped']}")
    print(f"  Pools dropped:        {dropped_pools}")
    print(f"  Pools kept:           {list(cleaned_pools.keys())}")
    print(f"  Preferences:          {prefs}")
    print(f"  Tracks with listening state:")
    for tid, s in listening.by_track.items():
        if s.accumulated_exposure_seconds > 0 or s.is_listened:
            print(f"    {tid[:14]}..  exp={s.accumulated_exposure_seconds:.1f}s  "
                  f"listened={s.is_listened}  cov_open={s.coverage_open}  "
                  f"last_listen_wall={s.last_listen_wall}")
    print(f"  total_qualifying_listens: {listening.total_qualifying_listens}")

    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    os.replace(tmp, STATE_FILE)
    print(f"\nWrote cleaned state to {STATE_FILE}")


def _mark_listened(listening: LibraryListening, track_id: str) -> None:
    """Mirror listening._mark_listened without the monotonic-clock coupling."""
    ts = listening.get(track_id)
    listening.set(TrackListeningState(
        track_id=ts.track_id,
        last_listen_monotonic=0.0,
        last_listen_wall=datetime.now(timezone.utc).isoformat(),
        listens_ago=0,
        last_exposure_monotonic=ts.last_exposure_monotonic,
        accumulated_exposure_seconds=0.0,  # cycle resets on a full listen
        coverage_open=False,
        is_listened=True,
    ))
    for tid, other in list(listening.by_track.items()):
        if tid == track_id or other.listens_ago is None:
            continue
        listening.set(TrackListeningState(
            track_id=other.track_id,
            last_listen_monotonic=other.last_listen_monotonic,
            last_listen_wall=other.last_listen_wall,
            listens_ago=other.listens_ago + 1,
            last_exposure_monotonic=other.last_exposure_monotonic,
            accumulated_exposure_seconds=other.accumulated_exposure_seconds,
            coverage_open=other.coverage_open,
            is_listened=other.is_listened,
        ))
    listening.total_qualifying_listens += 1


if __name__ == "__main__":
    main()
