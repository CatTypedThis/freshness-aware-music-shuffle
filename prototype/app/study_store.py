"""Append-only study store for scored-session evidence (tickets 13 and 16).

One SQLite file per data dir (``scored_study.db``), separate from the usage
journal. It holds the study's preregistration, the authoritative assignment
schedule, and every scored-session event: boundaries, context, interruptions,
feedback, corrections, exclusions, block choices, reveals, and one anchor per
linked usage-journal event.

Integrity rules, all enforced here rather than by convention:

- events are insert-only; triggers abort any UPDATE or DELETE;
- each event carries the hash of the previous event, so an edit, a deletion, or
  a reordering anywhere in the file breaks the chain at a detectable point;
- study metadata rows are immutable once written;
- nothing is ever rewritten to correct it; a correction is a new event that
  links to the one it corrects.

The store keeps two kinds of metadata under distinct keys and never mixes them:
``study`` and ``pool_snapshot`` are participant-safe, while
``authoritative`` holds the assignment schedule and the seed that generated it.
Only the reveal path and a fully revealed export ever read the authoritative
row; no participant-facing view is built from it.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

STUDY_FORMAT_VERSION = 1

GENESIS_HASH = "0" * 64

SCHEMA = """
CREATE TABLE IF NOT EXISTS study_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS study_events (
    sequence_number INTEGER PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE,
    occurred_at_utc TEXT NOT NULL,
    monotonic_time_ms INTEGER NOT NULL,
    app_run_id TEXT NOT NULL,
    session_id TEXT,
    event_type TEXT NOT NULL,
    event_version INTEGER NOT NULL,
    payload TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    event_hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_study_events_session ON study_events(session_id);
CREATE INDEX IF NOT EXISTS idx_study_events_type ON study_events(event_type);

CREATE TRIGGER IF NOT EXISTS study_events_no_update BEFORE UPDATE ON study_events
BEGIN SELECT RAISE(ABORT, 'study events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS study_events_no_delete BEFORE DELETE ON study_events
BEGIN SELECT RAISE(ABORT, 'study events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS study_meta_no_update BEFORE UPDATE ON study_meta
BEGIN SELECT RAISE(ABORT, 'study metadata is immutable'); END;
CREATE TRIGGER IF NOT EXISTS study_meta_no_delete BEFORE DELETE ON study_meta
BEGIN SELECT RAISE(ABORT, 'study metadata is immutable'); END;
"""

_COLUMNS = (
    "sequence_number", "event_id", "occurred_at_utc", "monotonic_time_ms",
    "app_run_id", "session_id", "event_type", "event_version", "payload",
    "prev_hash", "event_hash",
)
_SELECT_ALL = "SELECT " + ", ".join(_COLUMNS) + " FROM study_events ORDER BY sequence_number"


def event_hash(
    sequence_number: int, event_id: str, occurred_at_utc: str, monotonic_time_ms: int,
    app_run_id: str, session_id: str | None, event_type: str, event_version: int,
    payload_text: str, prev_hash: str,
) -> str:
    material = "\x1f".join(str(part) for part in (
        sequence_number, event_id, occurred_at_utc, monotonic_time_ms, app_run_id,
        session_id or "", event_type, event_version, payload_text, prev_hash,
    ))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


@dataclass
class ChainReport:
    event_count: int = 0
    first_bad_sequence: int | None = None
    problem: str | None = None

    @property
    def ok(self) -> bool:
        return self.first_bad_sequence is None


class StudyStore:
    """Insert-only event store with a verifiable hash chain."""

    def __init__(self, path: str | Path, clock: Any) -> None:
        self.path = Path(path)
        self.created_new = not self.path.exists()
        self.clock = clock
        self.app_run_id = ""  # set by the harness to the usage journal's run id
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    @contextmanager
    def transaction(self):
        """Group inserts so they commit together or not at all."""
        with self._lock:
            try:
                yield
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    # --- Metadata ----------------------------------------------------------

    def meta_get(self, key: str) -> Any:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM study_meta WHERE key = ?", (key,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def _insert_meta(self, key: str, value: Any) -> None:
        self._conn.execute(
            "INSERT INTO study_meta (key, value) VALUES (?, ?)",
            (key, json.dumps(value, ensure_ascii=False, sort_keys=True)),
        )

    def add_meta(self, key: str, value: Any) -> None:
        """Insert one immutable metadata row (an existing key is never replaced)."""
        with self.transaction():
            self._insert_meta(key, value)

    # --- Events ------------------------------------------------------------

    def append(self, event_type: str, payload: dict[str, Any], *,
               session_id: str | None = None, event_version: int = 1,
               at: Any = None) -> dict[str, Any]:
        """Insert one chained event. Never edits a prior row.

        ``at`` lets a caller stamp the event with a wall-clock time it has
        already used in the payload, so the two can never disagree.
        """
        with self.transaction():
            return self._insert_event(event_type, event_version, payload, session_id, at)

    def initialize(self, meta: dict[str, Any], event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Create the study: its metadata and first event in one transaction."""
        return self.append_with_meta(meta, event_type, payload)

    def append_with_meta(self, meta: dict[str, Any], event_type: str,
                         payload: dict[str, Any]) -> dict[str, Any]:
        """Insert metadata rows and one chained event together: either all of
        them are stored or none are."""
        with self.transaction():
            for key, value in meta.items():
                self._insert_meta(key, value)
            return self._insert_event(event_type, 1, payload, None, None)

    def event_count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM study_events").fetchone()[0])

    def _insert_event(self, event_type: str, event_version: int, payload: dict[str, Any],
                      session_id: str | None, at: Any = None) -> dict[str, Any]:
        event_id = "sev_" + uuid.uuid4().hex[:20]
        now = (at or self.clock.utc_now()).isoformat()
        monotonic = int(self.clock.monotonic() * 1000)
        payload_text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        row = self._conn.execute(
            "SELECT sequence_number, event_hash FROM study_events "
            "ORDER BY sequence_number DESC LIMIT 1"
        ).fetchone()
        sequence = (row[0] + 1) if row else 1
        prev_hash = row[1] if row else GENESIS_HASH
        digest = event_hash(
            sequence, event_id, now, monotonic, self.app_run_id, session_id,
            event_type, event_version, payload_text, prev_hash,
        )
        self._conn.execute(
            "INSERT INTO study_events (" + ", ".join(_COLUMNS) + ") VALUES ("
            + ", ".join("?" for _ in _COLUMNS) + ")",
            (sequence, event_id, now, monotonic, self.app_run_id, session_id,
             event_type, event_version, payload_text, prev_hash, digest),
        )
        return {
            "sequence_number": sequence, "event_id": event_id,
            "occurred_at_utc": now, "monotonic_time_ms": monotonic,
            "app_run_id": self.app_run_id, "session_id": session_id,
            "event_type": event_type, "event_version": event_version,
            "payload": payload, "payload_text": payload_text,
            "prev_hash": prev_hash, "event_hash": digest,
        }

    def events(self) -> list[dict[str, Any]]:
        """Every event in chain order, with its parsed and raw payload."""
        with self._lock:
            rows = self._conn.execute(_SELECT_ALL).fetchall()
        return [
            dict(zip(_COLUMNS, row), payload=json.loads(row[8]), payload_text=row[8])
            for row in rows
        ]

    def verify_chain(self) -> ChainReport:
        """Recompute every event hash and link. Stops at the first break."""
        with self._lock:
            rows = self._conn.execute(_SELECT_ALL).fetchall()
        report = ChainReport(event_count=len(rows))
        prev = GENESIS_HASH
        for index, row in enumerate(rows):
            (sequence, event_id, occurred_at_utc, monotonic, app_run_id, session_id,
             event_type, event_version, payload_text, prev_hash, stored_hash) = row
            if sequence != index + 1:
                report.first_bad_sequence, report.problem = sequence, "sequence gap"
                break
            if prev_hash != prev:
                report.first_bad_sequence, report.problem = sequence, "broken link"
                break
            if event_hash(sequence, event_id, occurred_at_utc, monotonic, app_run_id,
                          session_id, event_type, event_version, payload_text,
                          prev_hash) != stored_hash:
                report.first_bad_sequence, report.problem = sequence, "content hash mismatch"
                break
            prev = stored_hash
        return report
