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

Scored-study linkage (ticket 16): every event written while a scored session is
active carries that session's id in ``scored_session_id``, and playback events
also carry the shuffle session and queue revision they belong to. Adding the
column to an existing journal is a purely additive migration; no stored event
is ever rewritten.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any

from clock import SystemClock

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
    payload TEXT NOT NULL,
    scored_session_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
CREATE INDEX IF NOT EXISTS idx_events_track ON events(track_id);
CREATE INDEX IF NOT EXISTS idx_events_sequence ON events(sequence_number);
"""

_COLUMNS = (
    "event_id", "sequence_number", "event_type", "event_version",
    "occurred_at_utc", "monotonic_time_ms", "app_version", "app_run_id",
    "testing_epoch_id", "shuffle_session_id", "queue_revision",
    "playback_encounter_id", "track_id", "queue_entry_id", "cause_event_id",
    "payload", "scored_session_id",
)

_INSERT = (
    "INSERT INTO events (" + ", ".join(_COLUMNS) + ") VALUES ("
    + ", ".join("?" for _ in _COLUMNS) + ")"
)
# Public alias for readers (export, verifier) that need the full column set.
COLUMNS = _COLUMNS


def row_hash(row: dict[str, Any]) -> str:
    """Content hash of one stored event, used to anchor journal evidence in the
    study's hash chain and to detect later edits at verification time.

    The payload is hashed as the exact stored text. Rows read back from the
    journal carry it as ``payload_text``; freshly written rows as ``payload``.
    """
    payload_text = row["payload_text"] if "payload_text" in row else row.get("payload")
    material = "\x1f".join(
        "" if row.get(column) is None else str(row.get(column))
        for column in _COLUMNS if column != "payload"
    )
    material += "\x1f" + ("" if payload_text is None else str(payload_text))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class Journal:
    """Append-only event store. Reads reconstruct state; writes never edit."""

    def __init__(self, db_path: str | Path, app_version: str = "prototype-1",
                 clock: Any = None) -> None:
        self.db_path = str(db_path)
        self.app_version = app_version
        self.clock = clock or SystemClock()
        self.app_run_id = str(uuid.uuid4())
        # A testing epoch begins fresh on first creation or explicit reset.
        self.testing_epoch_id = str(uuid.uuid4())
        # Linkage context: when a scored session is active, every event written
        # is tagged with it so no playback evidence can float free of its session.
        self.scored_session_id: str | None = None
        # Hooks used by the scored-study harness (set by AppState).
        self.on_append: Any = None  # callable(row) after a successful commit
        self.on_write_failure: Any = None  # callable(error_type_name)
        self.failed_writes = 0
        self.notify_failures = 0
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.executescript(SCHEMA)
        self._add_scored_session_column()
        self._conn.commit()
        # Re-entrant: a caller may hold the lock across several appends (for
        # example sealing a scored session) and each append re-acquires it.
        self._lock = threading.RLock()
        if self._has_prior_epoch():
            self._resume_epoch()
        else:
            self.record_epoch_start()

    def _add_scored_session_column(self) -> None:
        """Additive migration for journals created before scored sessions existed.

        ``ALTER TABLE ... ADD COLUMN`` only records a new nullable column; it
        rewrites no stored event.
        """
        columns = {row[1] for row in self._conn.execute("PRAGMA table_info(events)")}
        if "scored_session_id" not in columns:
            self._conn.execute("ALTER TABLE events ADD COLUMN scored_session_id TEXT")
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_events_scored ON events(scored_session_id)"
        )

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
        scored_session_id: str | None = None,
    ) -> str:
        """Write one event. Returns its event_id; never edits a prior row.

        While a scored session is active the event is linked to it (an explicit
        argument wins over the active-session context). A failed write is
        reported through ``on_write_failure`` before the error is re-raised, so
        the harness can mark the affected scored session unscorable while
        playback carries on.
        """
        event_id = str(uuid.uuid4())
        now = self.clock.utc_now().isoformat()
        monotonic = int(self.clock.monotonic() * 1000)
        row = {
            "event_id": event_id,
            "sequence_number": None,
            "event_type": event_type,
            "event_version": event_version,
            "occurred_at_utc": now,
            "monotonic_time_ms": monotonic,
            "app_version": self.app_version,
            "app_run_id": self.app_run_id,
            "testing_epoch_id": self.testing_epoch_id,
            "shuffle_session_id": shuffle_session_id,
            "queue_revision": queue_revision,
            "playback_encounter_id": playback_encounter_id,
            "track_id": track_id,
            "queue_entry_id": queue_entry_id,
            "cause_event_id": cause_event_id,
            "payload": json.dumps(payload, ensure_ascii=False),
            "scored_session_id": scored_session_id or self.scored_session_id,
        }
        try:
            with self._lock:
                cur = self._conn.execute(
                    "SELECT COALESCE(MAX(sequence_number), 0) + 1 FROM events"
                )
                sequence = cur.fetchone()[0]
                row["sequence_number"] = sequence
                self._conn.execute(_INSERT, tuple(row[c] for c in _COLUMNS))
                self._conn.commit()
                self._notify(row)
        except Exception as err:  # noqa: BLE001 - every lost write must be counted
            self.failed_writes += 1
            if self.on_write_failure is not None:
                try:
                    self.on_write_failure(type(err).__name__, row)
                except Exception:  # noqa: BLE001
                    pass
            raise
        return event_id

    def _notify(self, row: dict[str, Any]) -> None:
        """Hand the committed row to the harness inside the journal lock, so
        anchored copies keep the journal's own order."""
        if self.on_append is None:
            return
        try:
            self.on_append(row)
        except Exception:  # noqa: BLE001 - anchoring must never break playback
            self.notify_failures += 1

    def last_sequence(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COALESCE(MAX(sequence_number), 0) FROM events"
            ).fetchone()
        return int(row[0])

    def epoch_id(self) -> str:
        return self.testing_epoch_id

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
        pool_track_count: int | None = None, pool_snapshot_sha256: str | None = None,
    ) -> str:
        payload: dict[str, Any] = {"pool_id": pool_id, "algorithm": algorithm, "seed": seed}
        if pool_track_count is not None:
            payload["pool_track_count"] = pool_track_count
        if pool_snapshot_sha256 is not None:
            payload["pool_snapshot_sha256"] = pool_snapshot_sha256
        return self.append("shuffle_requested", 1, payload)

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
        shuffle_session_id: str | None = None, queue_revision: int | None = None,
    ) -> None:
        self.append(
            "playback_started", 1,
            {"starting_position": starting_position, "source": source},
            playback_encounter_id=encounter_id,
            track_id=track_id,
            queue_entry_id=queue_entry_id,
            shuffle_session_id=shuffle_session_id,
            queue_revision=queue_revision,
        )

    def record_playback_checkpoint(
        self, encounter_id: str, track_id: str, position: float,
        countable_seconds: float, shuffle_session_id: str | None = None,
        queue_revision: int | None = None,
    ) -> None:
        self.append(
            "playback_checkpoint", 1,
            {"position": position, "countable_seconds": countable_seconds},
            playback_encounter_id=encounter_id,
            track_id=track_id,
            shuffle_session_id=shuffle_session_id,
            queue_revision=queue_revision,
        )

    def record_playback_state(
        self, encounter_id: str, track_id: str, kind: str, detail: dict | None = None,
        shuffle_session_id: str | None = None, queue_revision: int | None = None,
    ) -> None:
        payload = {"kind": kind}
        if detail:
            payload.update(detail)
        self.append(
            "playback_state", 1, payload,
            playback_encounter_id=encounter_id,
            track_id=track_id,
            shuffle_session_id=shuffle_session_id,
            queue_revision=queue_revision,
        )

    def record_playback_transition(
        self, encounter_id: str, track_id: str, transition: str,
        shuffle_session_id: str | None = None, queue_revision: int | None = None,
    ) -> None:
        self.append(
            "playback_transition", 1, {"transition": transition},
            playback_encounter_id=encounter_id,
            track_id=track_id,
            shuffle_session_id=shuffle_session_id,
            queue_revision=queue_revision,
        )

    def record_encounter_end(
        self, encounter_id: str, track_id: str, reason: str,
        countable_seconds: float, natural_end: bool,
        shuffle_session_id: str | None = None, queue_revision: int | None = None,
    ) -> None:
        self.append(
            "playback_ended", 1,
            {"reason": reason, "countable_seconds": countable_seconds,
             "natural_end": natural_end},
            playback_encounter_id=encounter_id,
            track_id=track_id,
            shuffle_session_id=shuffle_session_id,
            queue_revision=queue_revision,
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

    _SELECT_ALL = (
        "SELECT " + ", ".join(_COLUMNS) + " FROM events ORDER BY sequence_number"
    )

    @staticmethod
    def _to_event(row: tuple, *, parsed_payload: bool = True) -> dict[str, Any]:
        event = dict(zip(_COLUMNS, row))
        if parsed_payload:
            event["payload_text"] = event["payload"]
            event["payload"] = json.loads(event["payload"])
        return event

    def exclusive(self):
        """Re-entrant journal lock, so a caller can make several writes and the
        scored-session linkage change around them one uninterrupted step."""
        return self._lock

    def all_events(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(self._SELECT_ALL).fetchall()
        return [self._to_event(row) for row in rows]

    def events_for_scored_session(self, session_id: str) -> list[dict[str, Any]]:
        """Full rows linked to one scored session, in journal order."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT " + ", ".join(_COLUMNS) + " FROM events "
                "WHERE scored_session_id = ? ORDER BY sequence_number",
                (session_id,),
            ).fetchall()
        return [self._to_event(row) for row in rows]

    def events_between(self, first_sequence: int, last_sequence: int) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT " + ", ".join(_COLUMNS) + " FROM events "
                "WHERE sequence_number BETWEEN ? AND ? ORDER BY sequence_number",
                (first_sequence, last_sequence),
            ).fetchall()
        return [self._to_event(row) for row in rows]

    def event_count(self) -> int:
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
