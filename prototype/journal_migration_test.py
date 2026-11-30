"""Existing-journal startup and migration test (ticket 16, SPEC-1).

A usage journal created by the previous build (no ``scored_session_id``
column) must open, keep every stored event byte-for-byte, and open again on
the next start. A fresh data directory must start too.

The previous build's journal is reproduced here exactly as it wrote it: the
table and three indexes from its ``SCHEMA``, and rows inserted through its
sixteen-column ``INSERT``. Nothing is read from the live data dir.

Run:  python journal_migration_test.py
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import uuid

import study_test_support as support
from study_test_support import check, live_data_fingerprint, section, summary

from state import AppState  # noqa: E402
from journal import Journal  # noqa: E402

# Verbatim from the previous build's journal.py (git HEAD ef14c05).
PREVIOUS_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    sequence_number INTEGER NOT NULL UNIQUE,
    event_type TEXT NOT NULL,
    event_version INTEGER NOT NULL,
    occurred_at_utc TEXT NOT NULL,
    monotonic_time_ms INTEGER NOT NULL,
    app_version TEXT NOT NULL,
    app_run_id TEXT NOT NULL,
    testing_epoch_id TEXT NOT NULL,
    shuffle_session_id TEXT,
    queue_revision INTEGER,
    playback_encounter_id TEXT,
    track_id TEXT,
    queue_entry_id TEXT,
    cause_event_id TEXT,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
CREATE INDEX IF NOT EXISTS idx_events_track ON events(track_id);
CREATE INDEX IF NOT EXISTS idx_events_sequence ON events(sequence_number);
"""

PREVIOUS_COLUMNS = (
    "event_id", "sequence_number", "event_type", "event_version",
    "occurred_at_utc", "monotonic_time_ms", "app_version", "app_run_id",
    "testing_epoch_id", "shuffle_session_id", "queue_revision",
    "playback_encounter_id", "track_id", "queue_entry_id", "cause_event_id",
    "payload",
)

PREVIOUS_SELECT = (
    "SELECT " + ", ".join(PREVIOUS_COLUMNS) + " FROM events ORDER BY sequence_number"
)

EPOCH = str(uuid.uuid4())
RUN = str(uuid.uuid4())
SESSION = str(uuid.uuid4())
ENCOUNTER = str(uuid.uuid4())
TRACK = "t_0123456789abcdef0123456789abcdef"
OTHER_TRACK = "t_fedcba9876543210fedcba9876543210"

# One ordinary listening stretch. Event type names are the previous build's;
# payloads are simplified stand-ins.
# The epoch-start row (sequence 1) is written separately.
PREVIOUS_EVENTS: list[tuple[str, int, dict, dict]] = [
    ("app_run_started", 1, {}, {}),
    ("library_scan", 1, {"track_count": 2}, {}),
    ("shuffle_pool_snapshot", 1,
     {"pool_id": "p_1", "name": "Everything", "track_ids": [TRACK, OTHER_TRACK]}, {}),
    ("algorithm_armed", 1, {"algorithm": "candidate_b"}, {}),
    ("shuffle_requested", 1, {"pool_id": "p_1"},
     {"shuffle_session_id": SESSION, "queue_revision": 1}),
    ("queue_generated", 1, {"track_ids": [TRACK, OTHER_TRACK]},
     {"shuffle_session_id": SESSION, "queue_revision": 1}),
    ("playback_started", 1, {"source": "queue", "position": 0.0},
     {"shuffle_session_id": SESSION, "queue_revision": 1,
      "playback_encounter_id": ENCOUNTER, "track_id": TRACK}),
    ("playback_checkpoint", 1, {"position": 50.0, "playing": True},
     {"shuffle_session_id": SESSION, "queue_revision": 1,
      "playback_encounter_id": ENCOUNTER, "track_id": TRACK}),
    ("playback_checkpoint", 1, {"position": 150.0, "playing": True},
     {"shuffle_session_id": SESSION, "queue_revision": 1,
      "playback_encounter_id": ENCOUNTER, "track_id": TRACK}),
    ("playback_transition", 1, {"kind": "listened"},
     {"shuffle_session_id": SESSION, "queue_revision": 1,
      "playback_encounter_id": ENCOUNTER, "track_id": TRACK}),
    ("playback_ended", 1,
     {"reason": "natural_completion", "natural_end": True},
     {"shuffle_session_id": SESSION, "queue_revision": 1,
      "playback_encounter_id": ENCOUNTER, "track_id": TRACK}),
    ("preference_changed", 1,
     {"track_id": OTHER_TRACK, "from": None, "to": "favorite"},
     {"track_id": OTHER_TRACK}),
]


def write_previous_journal(db_path: str) -> None:
    """Create the journal the previous build left on disk."""
    conn = sqlite3.connect(db_path)
    conn.executescript(PREVIOUS_SCHEMA)
    conn.execute("INSERT INTO events (" + ", ".join(PREVIOUS_COLUMNS) + ") "
                 "VALUES (" + ", ".join("?" for _ in PREVIOUS_COLUMNS) + ")",
                 (str(uuid.uuid4()), 1, "testing_epoch_started", 1,
                  "2026-08-01T00:00:00+00:00", 1000, "prototype-1", RUN, EPOCH,
                  None, None, None, None, None, None,
                  json.dumps({"reason": "first_run"})))
    sequence = 1
    for event_type, version, payload, links in PREVIOUS_EVENTS:
        sequence += 1
        row = [str(uuid.uuid4()), sequence, event_type, version,
               f"2026-08-01T00:00:{sequence:02d}+00:00", 1000 + sequence * 1000,
               "prototype-1", RUN, EPOCH]
        row += [links.get(name) for name in PREVIOUS_COLUMNS[9:15]]
        row.append(json.dumps(payload))
        conn.execute("INSERT INTO events (" + ", ".join(PREVIOUS_COLUMNS) + ") "
                     "VALUES (" + ", ".join("?" for _ in PREVIOUS_COLUMNS) + ")",
                     tuple(row))
    conn.commit()
    conn.close()


def previous_rows(db_path: str) -> list[tuple]:
    conn = sqlite3.connect(db_path)
    rows = conn.execute(PREVIOUS_SELECT).fetchall()
    conn.close()
    return rows


def scored_links(db_path: str) -> list[tuple[int, object]]:
    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        "SELECT sequence_number, scored_session_id FROM events ORDER BY sequence_number"
    ).fetchall()
    conn.close()
    return rows


def column_names(db_path: str) -> list[str]:
    conn = sqlite3.connect(db_path)
    names = [row[1] for row in conn.execute("PRAGMA table_info(events)")]
    conn.close()
    return names


def index_names(db_path: str) -> list[str]:
    conn = sqlite3.connect(db_path)
    names = [row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='events'")]
    conn.close()
    return names


def inject_tracks(state: AppState) -> None:
    tracks = support.fixture_tracks(10)
    state.tracks = {t.track_id: t for t in tracks}
    return tracks


def listen_once(state: AppState) -> tuple[str, str]:
    """One full listen of the first queued track and one preference change."""
    pool = state.create_pool("Migration Pool", list(state.tracks))
    state.arm_algorithm("candidate_b")
    session = state.shuffle(pool.pool_id, seed=7)
    listened_id = session.queue[0].track_id
    state.start_encounter(source="queue")
    state.checkpoint(50.0, playing=True)
    state.checkpoint(150.0, playing=True)
    state.end_encounter(reason="natural_completion", natural_end=True,
                        final_position=200.0)
    favorite_id = session.queue[1].track_id
    state.set_preference(favorite_id, "favorite")
    state.skip()
    return listened_id, favorite_id


def case_previous_journal() -> None:
    section("1. Journal from the previous build opens, migrates, keeps its events")
    tmp = tempfile.mkdtemp(prefix="prototype_migration_old_")
    try:
        db_path = os.path.join(tmp, "usage_journal.db")
        write_previous_journal(db_path)
        before = previous_rows(db_path)
        check("fixture holds the previous build's 16 columns, no scored column",
              column_names(db_path) == list(PREVIOUS_COLUMNS))
        check("fixture has no scored-session index",
              "idx_events_scored" not in index_names(db_path))
        old_count = len(before)
        check("fixture holds stored events", old_count == len(PREVIOUS_EVENTS) + 1,
              f"{old_count} events")
        check("fixture sequences are gap-free",
              [row[1] for row in before] == list(range(1, old_count + 1)))

        section("2. First start on the existing journal")
        state1 = AppState(data_dir=tmp)
        state1.start()
        check("startup did not raise", True)
        check("column added, last position, old columns untouched",
              column_names(db_path) == list(PREVIOUS_COLUMNS) + ["scored_session_id"],
              str(column_names(db_path)[-2:]))
        check("scored-session index created after the column",
              "idx_events_scored" in index_names(db_path))
        check("previous-build indexes kept",
              {"idx_events_type", "idx_events_track", "idx_events_sequence"}
              <= set(index_names(db_path)))
        check("no scored index duplicated",
              index_names(db_path).count("idx_events_scored") == 1)
        check("every pre-existing event is unchanged in its 16 old columns",
              previous_rows(db_path)[:old_count] == before,
              f"{len(before)} events compared")
        check("pre-existing events have a null scored_session_id (unknown, not invented)",
              all(link is None for _, link in scored_links(db_path)[:old_count]))
        after_start = previous_rows(db_path)
        check("startup appended exactly one app_run_started event",
              len(after_start) == old_count + 1
              and after_start[-1][2] == "app_run_started",
              f"{len(after_start) - old_count} new")
        check("previous testing epoch resumed, not reset",
              state1.journal.testing_epoch_id == EPOCH,
              f"epoch={state1.journal.testing_epoch_id}")
        check("journal reads the pre-existing events",
              state1.journal.event_count() == old_count + 1)
        check("new event has a null scored link outside a scored session",
              scored_links(db_path)[-1][1] is None)
        state1.close()

        section("3. Ordinary listening on the migrated journal")
        state2 = AppState(data_dir=tmp)
        inject_tracks(state2)
        state2.start()
        listened_id, favorite_id = listen_once(state2)
        state2.close()
        mid = previous_rows(db_path)
        check("pre-existing events still unchanged after listening",
              mid[:old_count] == before)
        check("new events continue the sequence after the old ones",
              [row[1] for row in mid] == list(range(1, len(mid) + 1)),
              f"{len(mid)} events")

        section("4. Restart on the migrated journal")
        state3 = AppState(data_dir=tmp)
        state3.start()
        check("startup after restart did not raise", True)
        check("pre-existing events still unchanged after restart",
              previous_rows(db_path)[:old_count] == before)
        check("listened track restored from the migrated journal's state",
              state3.listening.get(listened_id).is_listened)
        check("preference restored", state3.preference(favorite_id) == "favorite")
        check("testing epoch still the original one",
              state3.journal.testing_epoch_id == EPOCH)
        state3.close()

        section("5. Direct reopen of the journal file")
        journal = Journal(db_path)
        try:
            check("Journal opens directly on the migrated file", True)
            check("event count preserved",
                  journal.event_count() == len(previous_rows(db_path)))
            check("pre-existing events still unchanged",
                  previous_rows(db_path)[:old_count] == before)
        finally:
            journal.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def case_fresh_journal() -> None:
    section("6. Fresh data directory starts with no journal present")
    tmp = tempfile.mkdtemp(prefix="prototype_migration_fresh_")
    try:
        state1 = AppState(data_dir=tmp)
        inject_tracks(state1)
        state1.start()
        db_path = os.path.join(tmp, "usage_journal.db")
        check("startup on a fresh database did not raise", True)
        check("fresh table has all 17 columns",
              column_names(db_path) == list(PREVIOUS_COLUMNS) + ["scored_session_id"])
        check("scored-session index created once",
              index_names(db_path).count("idx_events_scored") == 1)
        check("fresh journal begins with one epoch start and one run start",
              [row[2] for row in previous_rows(db_path)]
              == ["testing_epoch_started", "app_run_started"])
        journal = state1.journal
        linked_id = journal.append("playback_checkpoint", 1, {"position": 1.0},
                                   scored_session_id="s_linked")
        unlinked_id = journal.append("playback_checkpoint", 1, {"position": 2.0})
        linked = journal.events_for_scored_session("s_linked")
        check("a scored-linked event is stored and found by its session id",
              [e["event_id"] for e in linked] == [linked_id]
              and linked[0]["scored_session_id"] == "s_linked")
        check("an unlinked event keeps a null scored link",
              all(e["scored_session_id"] is None
                  for e in journal.all_events() if e["event_id"] == unlinked_id))
        state1.close()

        state2 = AppState(data_dir=tmp)
        state2.start()
        check("restart on the fresh database did not raise", True)
        check("scored-session index still present exactly once",
              index_names(db_path).count("idx_events_scored") == 1)
        check("scored link survived the restart",
              [e["event_id"] for e in
               state2.journal.events_for_scored_session("s_linked")] == [linked_id])
        check("column set unchanged by the restart (17 columns)",
              len(column_names(db_path)) == 17)
        state2.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    live_before = live_data_fingerprint()
    case_previous_journal()
    case_fresh_journal()
    section("Live data untouched")
    live_after = live_data_fingerprint()
    check("live data dir byte-identical before and after",
          live_before == live_after, f"{len(live_before)} files")
    sys.exit(summary("journal migration"))


if __name__ == "__main__":
    main()
