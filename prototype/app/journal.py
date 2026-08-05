"""Append-only usage journal: the authoritative validation record (ticket 13).

Replaying the journal must reconstruct every shuffle session, queue revision,
playback-derived history, coverage state, feedback, and failures exactly.

Design:
  - one append-only SQLite database; writes are transactional
  - every event shares a compact envelope (event_id, type, version, sequence,
    wall + monotonic time, app/run/epoch ids, optional session/queue/encounter/
    track/queue-entry ids, cause, and a typed payload)
  - event types and the packaging format are versioned independently of the
    algorithm/config fingerprint
  - raw evidence is never rewritten on upgrade; compatibility readers represent
    absent facts as unknown
  - the journal records information only; it never captures audio, credentials,
    memory dumps, or ordinary full file paths
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

JOURNAL_FORMAT_VERSION = 1

SCHEMA = """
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


class Journal:
    """Append-only event store. Reads reconstruct state; writes never edit."""

    def __init__(self, db_path: str | Path, app_version: str = "prototype-1") -> None:
        self.db_path = str(db_path)
        self.app_version = app_version
        self.app_run_id = str(uuid.uuid4())
        # A testing epoch begins fresh on first creation or explicit reset.
        self.testing_epoch_id = str(uuid.uuid4())
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.executescript(SCHEMA)
        self._conn.commit()
        self._lock = threading.Lock()
        if self._has_prior_epoch():
            self._resume_epoch()
        else:
            self.record_epoch_start()

    def _has_prior_epoch(self) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM events WHERE event_type='testing_epoch_started' LIMIT 1"
            ).fetchone()
        return row is not None

    def _resume_epoch(self) -> None:
        """Continue the most recent testing epoch if the journal already exists."""
        with self._lock:
            row = self._conn.execute(
                "SELECT testing_epoch_id FROM events "
                "WHERE event_type='testing_epoch_started' "
                "ORDER BY sequence_number DESC LIMIT 1"
            ).fetchone()
        if row:
            self.testing_epoch_id = row[0]

    def close(self) -> None:
        self._conn.close()

    # --- Envelope ----------------------------------------------------------

    def append(
        self,
        event_type: str,
        event_version: int,
        payload: dict[str, Any],
        *,
        shuffle_session_id: str | None = None,
        queue_revision: int | None = None,
        playback_encounter_id: str | None = None,
        track_id: str | None = None,
        queue_entry_id: str | None = None,
        cause_event_id: str | None = None,
    ) -> str:
        """Write one event. Returns its event_id; never edits a prior row."""
        event_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        monotonic = int(time.monotonic() * 1000)
        with self._lock:
            cur = self._conn.execute(
                "SELECT COALESCE(MAX(sequence_number), 0) + 1 FROM events"
            )
            sequence = cur.fetchone()[0]
            self._conn.execute(
                """INSERT INTO events (
                    event_id, sequence_number, event_type, event_version,
                    occurred_at_utc, monotonic_time_ms, app_version, app_run_id,
                    testing_epoch_id, shuffle_session_id, queue_revision,
                    playback_encounter_id, track_id, queue_entry_id, cause_event_id,
                    payload
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    event_id, sequence, event_type, event_version,
                    now, monotonic, self.app_version, self.app_run_id,
                    self.testing_epoch_id, shuffle_session_id, queue_revision,
                    playback_encounter_id, track_id, queue_entry_id, cause_event_id,
                    json.dumps(payload, ensure_ascii=False),
                ),
            )
            self._conn.commit()
        return event_id

    # --- Typed event families (ticket 13) ---------------------------------

    def record_epoch_start(self) -> None:
        self.append("testing_epoch_started", 1, {"epoch_id": self.testing_epoch_id})

    def record_app_run_start(self) -> None:
        self.append("app_run_started", 1, {"run_id": self.app_run_id})

    def record_library_scan(
        self, stage: str, track_count: int | None = None,
        skipped_count: int | None = None, root: str | None = None,
    ) -> None:
        payload: dict[str, Any] = {"stage": stage}
        if track_count is not None:
            payload["track_count"] = track_count
        if skipped_count is not None:
            payload["skipped_count"] = skipped_count
        if root is not None:
            payload["root_display"] = Path(root).name  # no full paths in journal
        self.append("library_scan", 1, payload)

    def record_pool_snapshot(self, pool_id: str, name: str, track_ids: list[str]) -> None:
        self.append(
            "shuffle_pool_snapshot", 1,
            {"pool_id": pool_id, "name": name, "track_count": len(track_ids),
             "track_ids": track_ids},
        )

    def record_preference_change(
        self, track_id: str, old: str, new: str,
    ) -> None:
        self.append(
            "preference_changed", 1,
            {"track_id": track_id, "old_state": old, "new_state": new},
            track_id=track_id,
        )

    def record_algorithm_armed(self, algorithm: str, blinded_label: str) -> None:
        self.append(
            "algorithm_armed", 1,
            {"algorithm": algorithm, "blinded_label": blinded_label},
        )

    def record_shuffle_requested(
        self, pool_id: str, algorithm: str, seed: int,
    ) -> str:
        return self.append(
            "shuffle_requested", 1,
            {"pool_id": pool_id, "algorithm": algorithm, "seed": seed},
        )

    def record_queue_generated(
        self, shuffle_session_id: str, queue_revision: int,
        generation_payload: dict[str, Any], cause_event_id: str | None = None,
    ) -> str:
        return self.append(
            "queue_generated", 1, generation_payload,
            shuffle_session_id=shuffle_session_id,
            queue_revision=queue_revision,
            cause_event_id=cause_event_id,
        )

    def record_queue_activated(
        self, shuffle_session_id: str, queue_revision: int,
    ) -> None:
        self.append(
            "queue_activated", 1, {"status": "active"},
            shuffle_session_id=shuffle_session_id,
            queue_revision=queue_revision,
        )

    def record_queue_edit(
        self, shuffle_session_id: str, queue_revision: int, edit_kind: str,
        track_id: str, position: int | None, applied: bool, queue_entry_id: str,
    ) -> None:
        self.append(
            "queue_edit", 1,
            {"kind": edit_kind, "track_id": track_id, "position": position,
             "applied": applied, "queue_entry_id": queue_entry_id},
            shuffle_session_id=shuffle_session_id,
            queue_revision=queue_revision,
            track_id=track_id,
            queue_entry_id=queue_entry_id,
        )

    def record_position_changed(
        self, shuffle_session_id: str, queue_revision: int,
        new_index: int, cause: str,
    ) -> None:
        self.append(
            "queue_position_changed", 1,
            {"new_index": new_index, "cause": cause},
            shuffle_session_id=shuffle_session_id,
            queue_revision=queue_revision,
        )

    def record_queue_replaced(
        self, shuffle_session_id: str, reached_entries: int, unreached_entries: int,
    ) -> None:
        self.append(
            "queue_replaced", 1,
            {"reached": reached_entries, "unreached": unreached_entries},
            shuffle_session_id=shuffle_session_id,
        )

    def record_encounter_start(
        self, encounter_id: str, track_id: str, queue_entry_id: str,
        starting_position: float, source: str,
        shuffle_session_id: str | None = None,
    ) -> None:
        self.append(
            "playback_started", 1,
            {"starting_position": starting_position, "source": source},
            playback_encounter_id=encounter_id,
            track_id=track_id,
            queue_entry_id=queue_entry_id,
            shuffle_session_id=shuffle_session_id,
        )

    def record_playback_checkpoint(
        self, encounter_id: str, track_id: str, position: float,
        countable_seconds: float,
    ) -> None:
        self.append(
            "playback_checkpoint", 1,
            {"position": position, "countable_seconds": countable_seconds},
            playback_encounter_id=encounter_id,
            track_id=track_id,
        )

    def record_playback_state(
        self, encounter_id: str, track_id: str, kind: str, detail: dict | None = None,
    ) -> None:
        payload = {"kind": kind}
        if detail:
            payload.update(detail)
        self.append(
            "playback_state", 1, payload,
            playback_encounter_id=encounter_id,
            track_id=track_id,
        )

    def record_playback_transition(
        self, encounter_id: str, track_id: str, transition: str,
    ) -> None:
        self.append(
            "playback_transition", 1, {"transition": transition},
            playback_encounter_id=encounter_id,
            track_id=track_id,
        )

    def record_encounter_end(
        self, encounter_id: str, track_id: str, reason: str,
        countable_seconds: float, natural_end: bool,
    ) -> None:
        self.append(
            "playback_ended", 1,
            {"reason": reason, "countable_seconds": countable_seconds,
             "natural_end": natural_end},
            playback_encounter_id=encounter_id,
            track_id=track_id,
        )

    def record_failure(
        self, operation: str, stage: str, category: str, severity: str,
        user_visible_effect: str, detail: dict | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "operation": operation, "stage": stage, "category": category,
            "severity": severity, "user_visible_effect": user_visible_effect,
        }
        if detail:
            payload["context"] = detail
        self.append("failure", 1, payload)

    def record_friction(self, surface: str, action: str, outcome: str,
                        duration_ms: int | None = None) -> None:
        payload: dict[str, Any] = {
            "surface": surface, "action": action, "outcome": outcome,
        }
        if duration_ms is not None:
            payload["duration_ms"] = duration_ms
        self.append("friction", 1, payload)

    # --- Query helpers for replay / UI ------------------------------------

    def all_events(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT event_id, sequence_number, event_type, event_version, "
                "occurred_at_utc, monotonic_time_ms, shuffle_session_id, "
                "queue_revision, playback_encounter_id, track_id, queue_entry_id, "
                "payload FROM events ORDER BY sequence_number"
            ).fetchall()
        events = []
        for row in rows:
            events.append({
                "event_id": row[0], "sequence_number": row[1],
                "event_type": row[2], "event_version": row[3],
                "occurred_at_utc": row[4], "monotonic_time_ms": row[5],
                "shuffle_session_id": row[6], "queue_revision": row[7],
                "playback_encounter_id": row[8], "track_id": row[9],
                "queue_entry_id": row[10], "payload": json.loads(row[11]),
            })
        return events

    def event_count(self) -> int:
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
