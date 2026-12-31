"""Scored-session validation harness (ticket 16).

Runs the label-hidden randomized crossover study that the validation standard
(ticket 06) specifies, and records the evidence the observability contract
(ticket 13) requires. It sits beside the player: the player keeps writing its
usage journal, and while a scored session is active every journal event is
linked to that session and anchored into the study's hash chain.

Where truth lives
-----------------
- Usage journal: playback, queue, and shuffle evidence, tagged with
  ``scored_session_id`` (and, for playback, the shuffle session and queue
  revision). Authoritative for what was heard.
- Study store (``study_store.py``): study design, session boundaries, context,
  interruptions, validity, feedback, corrections, exclusions, block choices,
  reveals, and one anchor per linked journal event. Authoritative for the study.
- Inside the study store, the assignment schedule is kept in a separate
  authoritative metadata row. No participant-facing view is ever built from it;
  it is read only to generate a session's queue, to reveal a block, and to
  export a fully revealed study.

Blinding
--------
A session is "blinded" until its block is revealed. Every public view is
assembled from participant-safe fields only, so algorithm names never pass
through a filter on the way out: they are simply never read on the way out.
Journal payloads that name the algorithm are withheld from participant views
and from exports of blinded sessions. Refusals carry a stable code and a fixed
sentence, never an exception message.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sys
import threading
import uuid
from dataclasses import dataclass, field
from datetime import date
from datetime import datetime
from pathlib import Path
from typing import Any

import study_protocol as protocol
import study_replay
from study_replay import WITHHELD_USAGE_TYPES
from journal import COLUMNS as JOURNAL_COLUMNS
from journal import row_hash
from shuffle import ALGORITHMS, config_fingerprint
from study_store import STUDY_FORMAT_VERSION, StudyStore

STUDY_FILE_NAME = "scored_study.db"
# The user's live data directory. Any other data directory is, by default,
# synthetic evidence: a test, a preview, or a rehearsal.
LIVE_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TEST_PROCESS_ENV = "MUSIC_SHUFFLE_TEST_PROCESS"

EVIDENCE_CLASSES = ("genuine", "synthetic")

# WITHHELD_USAGE_TYPES lives in study_replay so the export verifier, which
# must not import the running app, shares the exporter's definition.
WITHHELD_NOTE = "withheld until this session's block is revealed"

ACTIVE = "active"
AWAITING_FEEDBACK = "awaiting_feedback"
COMPLETE = "complete"
INVALID = "invalid"
EXCLUDED = "excluded"
UNSCORABLE = "unscorable"
CLOCK_TOLERANCE_SECONDS = 60.0

# Fixed, participant-safe sentences. None of them is ever built from the
# assignment schedule, an algorithm name, a seed, or an exception string.
REASONS = {
    "session_active": "A scored session is already in progress. End it first.",
    "session_revealed": "This block has been revealed, so its answers and exclusions can no longer change.",
    "block_sealed": "The everyday-use choice for this block is recorded, so its answers and exclusions can no longer change.",
    "feedback_pending": "Rate or skip the session that is waiting for feedback before starting another.",
    "feedback_already_submitted": "This session already has a rating. Use a correction to change it.",
    "feedback_not_submitted": "This session has no rating to correct.",
    "feedback_not_skippable": "Only an ended session without a rating can skip the questionnaire.",
    "session_excluded": "An excluded session is never rated. It is replaced in the same slot.",
    "interruption_decision_required": "This session logged an interruption or a restart. Exclude it or keep it before rating it.",
    "decision_not_required": "This session has no interruption or restart to decide on.",
    "not_excludable": "Only an ended session that is not unscorable can be excluded.",
    "study_complete": "Every session of this study is complete.",
    "block_not_complete": "Finish a rated valid session in each of the three slots of this block first.",
    "block_choice_required": "Record the everyday-use choice for this block before revealing it.",
    "block_choice_submitted": "The everyday-use choice for this block is already recorded. Use a correction to change it.",
    "choice_not_submitted": "This block has no everyday-use choice to correct.",
    "invalid_choice": "Choose one of this block's rated valid sessions.",
    "main_study_incomplete": "The six main blocks must be complete and revealed before the extension can be added.",
    "already_extended": "The extension has already been added to this study.",
    "preregistered_version_changed": "A queue behavior this study preregistered has changed version, so the study cannot continue on this build.",
}
EPOCH_MISMATCH = "The usage journal was reset after this study began, so the study cannot continue in this testing epoch."
PROTOCOL_MISMATCH = "This study was preregistered under a different protocol version, so it cannot continue on this build."
STORE_IS_SYNTHETIC = "This data directory holds synthetic evidence and cannot record a genuine study."
STORE_IS_GENUINE = "This data directory holds genuine study evidence and cannot be written by a practice instance."
CHAIN_BROKEN = "The study evidence has been altered or damaged, so the study is read-only in this instance."
WRITE_FAILED = "The study evidence could not be written. Nothing was recorded; try again."


class StudyError(Exception):
    """A participant-safe refusal: a stable code and a fixed sentence."""

    def __init__(self, code: str, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


# --- Evidence class and origin ----------------------------------------------

def _same_dir(left, right) -> bool:
    return (os.path.normcase(os.path.realpath(str(left)))
            == os.path.normcase(os.path.realpath(str(right))))


def guard_live_data_dir(data_dir) -> None:
    """A test process never opens the live data directory, even by accident."""
    if os.environ.get(TEST_PROCESS_ENV) and _same_dir(data_dir, LIVE_DATA_DIR):
        raise RuntimeError(
            "This process is marked as a test process, so it refuses to open the "
            "live data directory. Start the app on a temporary data directory instead.")


def resolve_evidence_class(data_dir, explicit: str | None = None) -> str:
    """Genuine only for the live data directory or an explicit request."""
    if explicit is not None:
        if explicit not in EVIDENCE_CLASSES:
            raise ValueError(f"unknown evidence class: {explicit}")
        return explicit
    return "genuine" if _same_dir(data_dir, LIVE_DATA_DIR) else "synthetic"


def default_origin() -> str:
    if os.environ.get(TEST_PROCESS_ENV):
        return "test"
    if Path(sys.argv[0]).name == "server.py":
        return "server"
    return "programmatic"


def _ids_sha256(track_ids: list[str]) -> str:
    return hashlib.sha256("\n".join(track_ids).encode("utf-8")).hexdigest()


def _parse(iso: str) -> datetime:
    return datetime.fromisoformat(iso)


def _slot_id(block: int, position: int) -> str:
    return f"b{block:02d}s{position}"


# --- In-memory state, rebuilt from the study store's events ------------------

@dataclass
class BlockState:
    choice_session_id: str | None = None
    choice_event_id: str | None = None
    choice_corrections: int = 0
    sealed: bool = False
    revealed: bool = False


@dataclass
class SessionState:
    session_id: str
    number: int = 0
    block: int = 0
    position: int = 0
    slot_id: str = ""
    attempt: int = 0
    blind_code: str = ""
    started_at: datetime | None = None
    context: str = ""
    output: str = ""
    output_detail: str | None = None
    usage_first_sequence: int = 0
    status: str = ACTIVE
    shuffle_session_ids: list[str] = field(default_factory=list)
    reshuffles: int = 0
    ended_at: datetime | None = None
    validity: dict | None = None
    interruptions: list[dict] = field(default_factory=list)
    restarts: int = 0
    kept: dict | None = None
    unscorable_reasons: list[str] = field(default_factory=list)
    write_failed: bool = False
    chain_broken: bool = False
    feedback_original: dict | None = None
    feedback_current: dict | None = None
    feedback_skipped: dict | None = None
    corrections: list[dict] = field(default_factory=list)
    exclusion: dict | None = None
    revealed: dict | None = None
    questionnaire_shown: bool = False
    baselines: dict[str, dict] = field(default_factory=dict)
    anchors: dict[int, dict] = field(default_factory=dict)
    # The numeric policy its session_started record names; None when that
    # record names one this build does not know.
    numeric_policy: study_replay.NumericPolicy | None = None
    unanchored: int = 0
    last_event_at: datetime | None = None


class StudyHarness:
    """Owns the study store and enforces the protocol's ordering and blinding."""

    def __init__(self, state, evidence_class: str, origin: str) -> None:
        self.state = state
        self.clock = state.clock
        self.journal = state.journal
        self.path = Path(state.data_dir) / STUDY_FILE_NAME
        self.evidence_class = evidence_class
        self.origin = origin
        self.store: StudyStore | None = None
        self.study: dict | None = None
        self.readonly_reason: str | None = None
        self.chain_ok = True
        self.chain_problem: str | None = None
        # Authoritative assignment data. Private on purpose: it is read only by
        # the queue generation for a slot, the reveal, and a fully revealed
        # export. No view builder touches it.
        self._schedule: list[dict] = []
        self._assigned: dict[str, str] = {}
        self._pinned: dict[str, dict] = {}
        self._pool_track_ids: list[str] = []

        self.sessions: dict[str, SessionState] = {}
        self.by_slot: dict[str, list[str]] = {}
        self.blocks: dict[int, BlockState] = {}
        self._shuffle_owner: dict[str, str] = {}
        self._live_listened: dict[str, set] = {}

        # _lock orders commands and view building. _live_lock guards the small
        # structures updated from the journal callback and is always a leaf.
        self._lock = threading.RLock()
        self._live_lock = threading.Lock()
        self._load()

    # --- Loading -----------------------------------------------------------

    def _load(self) -> None:
        if not self.path.exists():
            return
        self.store = self._open_store()
        stored = self.store.meta_get("study")
        if stored is None:
            return  # a store file without a study; one may still be preregistered
        self.study = stored
        stored_class = self.store.meta_get("evidence_class")
        if stored_class == "synthetic" and self.evidence_class == "genuine":
            self.readonly_reason = "store_is_synthetic"
        elif stored_class == "genuine" and self.evidence_class == "synthetic":
            self.readonly_reason = "store_is_genuine"
        elif stored.get("usage_epoch_id") != self.journal.testing_epoch_id:
            self.readonly_reason = "epoch_mismatch"
        elif stored.get("protocol_fingerprint") != protocol.protocol_fingerprint():
            self.readonly_reason = "protocol_mismatch"

        self._pool_track_ids = [str(tid) for tid in (self.store.meta_get("pool_snapshot") or [])]
        # The evidence class and origin are properties of the evidence, so once
        # a study exists the store's own stamp is what every view reports,
        # whatever this process asked for.
        self.evidence_class = self.store.meta_get("evidence_class") or self.evidence_class
        self.origin = self.store.meta_get("origin") or self.origin
        self._register_schedule(self.store.meta_get("authoritative") or {})
        self._register_schedule(self.store.meta_get("authoritative_extension") or {})

        events = self.store.events()
        # Pass 1 creates sessions so the anchors written just before a
        # session's start event (its queue generation) find it in pass 2.
        for event in events:
            if event["event_type"] == "session_started":
                self._apply(event)
        for event in events:
            self._apply(event)

        report = self.store.verify_chain()
        self.chain_ok, self.chain_problem = report.ok, report.problem
        if not report.ok:
            # Evidence at or after the break can no longer be trusted: every
            # session it belongs to becomes unscorable, the study stops
            # accepting changes, and the detection itself is put on record.
            broken_from = report.first_bad_sequence or 0
            for event in events:
                if event["sequence_number"] >= broken_from:
                    session = self.sessions.get(event.get("session_id") or "")
                    if session is not None:
                        session.chain_broken = True
            for session in self.sessions.values():
                if session.chain_broken and session.status in (AWAITING_FEEDBACK, COMPLETE, INVALID):
                    session.status = UNSCORABLE
                    session.unscorable_reasons.append("study_chain_broken")
                    if session.validity is not None:
                        session.validity["status"] = UNSCORABLE
                        session.validity["integrity_ok"] = False
                        session.validity["integrity_problems"] = list(session.unscorable_reasons)
            self.readonly_reason = self.readonly_reason or "evidence_chain_broken"
            self._record_chain_failure(report, events)

        # An ended session is only as good as the evidence that survives it. A
        # journal event edited or lost after the session ended, or a required
        # record the store could not write, breaks its anchors, so each is
        # judged again from what is stored rather than trusted.
        if self.readonly_reason is None:
            for session in list(self.sessions.values()):
                if session.status in (AWAITING_FEEDBACK, COMPLETE, INVALID):
                    self._recheck_evidence(session)

        for index, session in enumerate(
                s for s in self.sessions.values() if s.status == ACTIVE):
            if index > 0:
                # Two sessions cannot be active at once; the later one is unsound.
                session.unscorable_reasons.append("concurrent_active_session")
                continue
            self._rebuild_live_listened(session)
            self.journal.scored_session_id = session.session_id

    def _recheck_evidence(self, session: SessionState) -> None:
        """Mark an ended session unscorable when its stored evidence is
        incomplete. The original end record stays as written; the finding is
        one new event, so nothing is rewritten."""
        found = self._evidence_problems(
            session, self.journal.events_for_scored_session(session.session_id))
        if not found:
            return
        # Held in memory first: the outcome must not depend on the store
        # accepting the record. Appending replays the same demotion, and a
        # refused write is retried by the next startup's judgement.
        self._demote(session, "evidence_incomplete", found)
        try:
            self._append("session_unscorable", {
                "category": "evidence_incomplete", "problems": found,
            }, session_id=session.session_id)
        except StudyError:
            pass

    def _demote(self, session: SessionState, category: str,
                problems: list[str] | None = None) -> None:
        """Hold in memory that a session is unscorable and why. An ended
        session's validity is read back with its original end record, so it is
        corrected here; the stored records are never rewritten."""
        if category not in session.unscorable_reasons:
            session.unscorable_reasons.append(category)
        if session.status not in (ACTIVE, UNSCORABLE):
            session.status = UNSCORABLE
        if session.validity is not None:
            session.validity["status"] = UNSCORABLE
            session.validity["integrity_ok"] = False
            session.validity["integrity_problems"] = list(dict.fromkeys(
                list(session.validity.get("integrity_problems") or [])
                + list(problems or [category])))

    def _record_chain_failure(self, report, events: list[dict]) -> None:
        """Append one detection event per break, never one per restart."""
        already = any(
            e["event_type"] == "evidence_integrity_failure"
            and e["payload"].get("first_bad_sequence") == report.first_bad_sequence
            for e in events)
        if already:
            return
        try:
            self._append("evidence_integrity_failure", {
                "category": "study_chain_broken",
                "problem": report.problem,
                "first_bad_sequence": report.first_bad_sequence,
                "event_count": report.event_count,
            })
        except StudyError:
            pass

    def _open_store(self) -> StudyStore:
        if self.store is None:
            self.store = StudyStore(self.path, self.clock)
        self.store.app_run_id = self.journal.app_run_id
        return self.store

    def _register_schedule(self, data: dict) -> None:
        if not data:
            return
        self._schedule.extend(data["schedule"])
        for entry in data["schedule"]:
            self._assigned[entry["slot_id"]] = entry["algorithm"]
            self.blocks.setdefault(int(entry["block"]), BlockState())
        for arm in data["arms"]:
            self._pinned[arm["algorithm"]] = {
                "version": arm["algorithm_version"],
                "fingerprint": arm["config_fingerprint"],
            }

    def _rebuild_live_listened(self, session: SessionState) -> None:
        tracks = set()
        for event in self.journal.events_for_scored_session(session.session_id):
            if (event["event_type"] == "playback_transition"
                    and event["payload"].get("transition") == "listened"):
                tracks.add(event["track_id"])
        self._live_listened[session.session_id] = tracks

    # --- Event application: the only way in-memory state changes -----------

    def _append(self, event_type: str, payload: dict, *, session_id: str | None = None,
                at: datetime | None = None) -> dict:
        try:
            event = self.store.append(event_type, payload, session_id=session_id, at=at)
        except Exception:  # noqa: BLE001 - never surface a database error text
            raise StudyError("evidence_write_failed", WRITE_FAILED, 500) from None
        self._apply(event)
        return event

    def _apply(self, event: dict) -> None:
        kind = event["event_type"]
        payload = event["payload"]
        stamp = {
            "event_id": event["event_id"],
            "sequence_number": event["sequence_number"],
            "at": event["occurred_at_utc"],
        }
        session_id = event.get("session_id") or ""
        session = self.sessions.get(session_id)

        if kind == "session_started":
            session = self.sessions.get(session_id) or SessionState(session_id=session_id)
            self.sessions[session_id] = session
            session.number = int(payload["number"])
            session.block = int(payload["block"])
            session.position = int(payload["position"])
            session.slot_id = payload["slot_id"]
            session.attempt = int(payload["attempt"])
            session.blind_code = payload["blind_code"]
            session.started_at = _parse(event["occurred_at_utc"])
            session.context = payload["context"]
            session.output = payload["output"]
            session.output_detail = payload.get("output_detail")
            session.usage_first_sequence = int(payload["usage_first_sequence"])
            session.numeric_policy = study_replay.session_numeric_policy(payload)
            if session.session_id not in self.by_slot.setdefault(session.slot_id, []):
                self.by_slot[session.slot_id].append(session.session_id)
            self.blocks.setdefault(session.block, BlockState())
        elif kind == "block_choice_submitted":
            # Block-level events belong to no single session, so they are
            # handled before the "unknown session" check below.
            block = self.blocks.setdefault(int(payload["block"]), BlockState())
            block.choice_session_id = payload["chosen_session_id"]
            block.choice_event_id = event["event_id"]
            block.sealed = True
        elif kind == "block_choice_corrected":
            block = self.blocks.setdefault(int(payload["block"]), BlockState())
            block.choice_session_id = payload["chosen_session_id"]
            block.choice_event_id = event["event_id"]
            block.choice_corrections += 1
        elif session is None:
            return  # an event for a session that never started; kept for audit
        elif kind == "session_shuffle_linked":
            shuffle_session_id = payload["shuffle_session_id"]
            if shuffle_session_id not in session.shuffle_session_ids:
                session.shuffle_session_ids.append(shuffle_session_id)
            self._shuffle_owner[shuffle_session_id] = session.session_id
            if payload.get("cause") == "early_reshuffle":
                session.reshuffles += 1
        elif kind == "session_resumed":
            session.restarts += 1
        elif kind == "session_interruption":
            session.interruptions.append({**payload, **stamp})
        elif kind == "session_kept":
            session.kept = {**payload, **stamp}
        elif kind == "session_track_baseline":
            session.baselines.setdefault(payload["track_id"], {
                **payload, "study_sequence_number": event["sequence_number"]})
        elif kind == "usage_event_anchored":
            session.anchors[int(payload["usage_sequence_number"])] = {
                **payload, "anchor_sequence_number": event["sequence_number"]}
        elif kind == "session_unscorable":
            self._demote(session, payload.get("category", "unspecified"),
                         payload.get("problems"))
        elif kind == "session_ended":
            session.ended_at = _parse(event["occurred_at_utc"])
            session.validity = payload["validity"]
            session.status = payload["status"]
        elif kind == "questionnaire_shown":
            session.questionnaire_shown = True
        elif kind == "feedback_submitted":
            session.feedback_original = {**payload, **stamp}
            session.feedback_current = dict(payload["answers"])
            if session.status == AWAITING_FEEDBACK:
                session.status = COMPLETE
        elif kind == "feedback_skipped":
            session.feedback_skipped = {**payload, **stamp}
            if session.status == AWAITING_FEEDBACK:
                session.status = INVALID
        elif kind == "feedback_corrected":
            session.corrections.append({**payload, **stamp})
            session.feedback_current = dict(payload["answers"])
        elif kind == "session_excluded":
            session.exclusion = {**payload, **stamp}
            if session.status in (AWAITING_FEEDBACK, COMPLETE, INVALID):
                session.status = EXCLUDED
        elif kind == "algorithm_revealed":
            session.revealed = {**payload, **stamp}
            self.blocks.setdefault(session.block, BlockState()).revealed = True
        # study_preregistered, study_extended, study_operation_rejected and
        # evidence_integrity_failure carry no in-memory effect.
        if session is not None:
            session.last_event_at = _parse(event["occurred_at_utc"])

    def threshold_margin(self) -> float:
        """The threshold margin the player applies right now: the policy of the
        scored session its playback belongs to, so a session an older build
        started is played under the rule it was recorded under and replay
        reads. Without an active session, or under a policy this build cannot
        read, it is the player's own margin."""
        with self._lock:
            session = self._active()
            policy = session.numeric_policy if session is not None else None
            return (study_replay.NUMERIC_POLICIES[study_replay.CURRENT_NUMERIC_POLICY].margin_seconds
                    if policy is None else policy.margin_seconds)

    # --- Hooks called by the journal and the app ---------------------------

    def on_usage_event(self, row: dict) -> None:
        """Anchor one committed journal event into the study chain.

        Called inside the journal's lock, in journal order, so anchored copies
        keep that order. It never takes the command lock and never raises:
        losing an anchor is reported as a count and must not stop playback.
        """
        session_id = row.get("scored_session_id")
        if not session_id or self.store is None:
            return
        digest = row_hash(row)
        event = None
        try:
            event = self.store.append("usage_event_anchored", {
                "usage_event_id": row["event_id"],
                "usage_sequence_number": row["sequence_number"],
                "usage_event_type": row["event_type"],
                "usage_event_sha256": digest,
                "shuffle_session_id": row.get("shuffle_session_id"),
            }, session_id=session_id)
        except Exception:  # noqa: BLE001 - reported through the count
            pass
        anchored = event is not None
        with self._live_lock:
            session = self.sessions.get(session_id)
            if session is None:
                return
            if anchored:
                # Taken from the stored record, not from what was meant to be
                # stored, so a mis-recorded anchor is seen before an export.
                session.anchors[int(row["sequence_number"])] = {
                    **event["payload"], "anchor_sequence_number": event["sequence_number"]}
            else:
                session.unanchored += 1
            if row["event_type"] == "playback_transition":
                transition = json.loads(row["payload"]).get("transition")
                if transition == "listened":
                    self._live_listened.setdefault(session_id, set()).add(row["track_id"])

    def on_usage_write_failure(self, error_type: str, row: dict) -> None:
        """A required journal write failed inside a scored session.

        Ticket 13: the session becomes unscorable; playback may continue.
        Called from inside the journal's lock, so it must not take the command
        lock; it only marks the session and appends one study event.
        """
        session_id = row.get("scored_session_id") or next(
            (s.session_id for s in self.sessions.values() if s.status == ACTIVE), None)
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            return
        session.write_failed = True
        try:
            self.store.append("session_unscorable", {
                "category": "required_write_failed",
                "event_type": row.get("event_type"),
                "error": error_type,
            }, session_id=session.session_id)
        except Exception:  # noqa: BLE001 - the in-memory flag still holds
            pass

    def on_encounter_started(self, encounter) -> None:
        """Capture a track's listening state the first time it is played in a
        session, so replay can re-derive its later threshold transitions."""
        with self._lock:
            session = self._active()
            if session is None or encounter.track_id in session.baselines:
                return
            track = self.state.tracks.get(encounter.track_id)
            listening = self.state.listening.get(encounter.track_id)
            try:
                self._append("session_track_baseline", {
                    "track_id": encounter.track_id,
                    "title": track.title if track else None,
                    "artist": track.artist if track else None,
                    "album": track.album if track else None,
                    "duration_seconds": track.duration_seconds if track else None,
                    "accumulated_exposure_seconds": listening.accumulated_exposure_seconds,
                    "is_listened": listening.is_listened,
                    "coverage_open": listening.coverage_open,
                }, session_id=session.session_id)
            except StudyError:
                pass  # a lost baseline shows up as an unverifiable track in replay

    def on_app_start(self) -> None:
        """Resume a scored session that was active when the app last stopped."""
        with self._lock:
            session = self._active()
            if session is None:
                return
            now = self.clock.utc_now()
            reference = session.last_event_at or session.started_at
            gap = max(0.0, (now - reference).total_seconds())
            recovered = not self._has_live_queue(session)
            if recovered:
                self._session_shuffle(session, cause="recovery")
            self._append("session_resumed", {
                "gap_seconds": round(gap, 3), "recovery_shuffle": recovered,
            }, session_id=session.session_id, at=now)

    def _has_live_queue(self, session: SessionState) -> bool:
        active = self.state.active_session
        return active is not None and active.session_id in session.shuffle_session_ids

    def close(self) -> None:
        if self.store is not None:
            self.store.close()

    # --- Small helpers -----------------------------------------------------

    def _active(self) -> SessionState | None:
        for session in self.sessions.values():
            if session.status == ACTIVE:
                return session
        return None

    def active_session_id(self) -> str | None:
        with self._lock:
            session = self._active()
            return session.session_id if session else None

    def has_active_session(self) -> bool:
        with self._lock:
            return self._active() is not None

    def blinded_session_ids(self) -> set[str]:
        """Sessions whose algorithm must not be named yet."""
        with self._lock:
            return {sid for sid, s in self.sessions.items() if s.revealed is None}

    def is_blinded_shuffle(self, shuffle_session_id: str | None) -> bool:
        with self._lock:
            return self._owner_is_blinded(shuffle_session_id)

    def blind_code_for_shuffle(self, shuffle_session_id: str | None) -> str | None:
        """The participant's blind code for a queue that belongs to a session
        which is still blinded; None for every other queue."""
        with self._lock:
            if not self._owner_is_blinded(shuffle_session_id):
                return None
            return self.sessions[self._shuffle_owner[shuffle_session_id]].blind_code

    def _owner_is_blinded(self, shuffle_session_id: str | None) -> bool:
        if not shuffle_session_id:
            return False
        session = self.sessions.get(self._shuffle_owner.get(shuffle_session_id) or "")
        return session is not None and session.revealed is None

    def _session(self, session_id) -> SessionState:
        session = self.sessions.get(session_id)
        if session is None:
            raise StudyError("session_not_found", "No scored session has that id.", 404)
        return session

    def _block(self, block) -> BlockState:
        try:
            number = int(block)
        except (TypeError, ValueError):
            number = None
        state = self.blocks.get(number) if number is not None else None
        if state is None:
            raise StudyError("block_not_found", "That block does not exist.", 404)
        return state

    def _require_mutable(self) -> None:
        if self.study is None:
            raise StudyError("no_study", "No study has been set up yet.", 404)
        if self.readonly_reason == "epoch_mismatch":
            raise StudyError("epoch_mismatch", EPOCH_MISMATCH)
        if self.readonly_reason == "protocol_mismatch":
            raise StudyError("protocol_mismatch", PROTOCOL_MISMATCH)
        if self.readonly_reason == "store_is_synthetic":
            raise StudyError("store_is_synthetic", STORE_IS_SYNTHETIC)
        if self.readonly_reason == "store_is_genuine":
            raise StudyError("store_is_genuine", STORE_IS_GENUINE)
        if self.readonly_reason == "evidence_chain_broken":
            raise StudyError("evidence_chain_broken", CHAIN_BROKEN)

    def _reject(self, operation: str, reason: str) -> StudyError:
        """Refuse an operation and leave the refusal in the audit trail."""
        try:
            self._append("study_operation_rejected",
                         {"operation": operation, "reason": reason})
        except StudyError:
            pass
        return StudyError(reason, REASONS.get(reason, "That action is not available."))

    def _block_attempts(self, block: int) -> list[SessionState]:
        return sorted(
            (s for s in self.sessions.values() if s.block == block),
            key=lambda s: (s.position, s.attempt, s.number),
        )

    def _slot_complete(self, slot_id: str) -> bool:
        return any(self.sessions[sid].status == COMPLETE
                   for sid in self.by_slot.get(slot_id, []))

    def _next_slot(self) -> dict | None:
        for entry in self._schedule:
            if not self._slot_complete(entry["slot_id"]):
                return entry
        return None

    def _needs_decision(self, session: SessionState) -> bool:
        invalidating = any(
            item.get("kind") in protocol.INVALIDATING_INTERRUPTIONS
            for item in session.interruptions)
        return (invalidating or session.restarts > 0) and session.kept is None

    def _guard_unblinded(self, session: SessionState, *, operation: str) -> None:
        """Ordering rule: answers and exclusions may change only while the
        session is still blinded and its block is not sealed."""
        block = self.blocks.get(session.block) or BlockState()
        if block.revealed or session.revealed is not None:
            raise self._reject(operation, "session_revealed")
        if block.sealed:
            raise self._reject(operation, "block_sealed")

    def _played_tracks(self, session: SessionState, usage: list[dict]) -> list[dict]:
        order: list[str] = []
        countable: dict[str, float] = {}
        for event in usage:
            if event["event_type"] == "playback_started":
                if event["track_id"] not in order:
                    order.append(event["track_id"])
            elif event["event_type"] == "playback_ended":
                countable[event["track_id"]] = countable.get(event["track_id"], 0.0) + float(
                    event["payload"].get("countable_seconds", 0.0))
        rows = []
        for track_id in order:
            baseline = session.baselines.get(track_id, {})
            rows.append({
                "track_id": track_id,
                "title": baseline.get("title"),
                "artist": baseline.get("artist"),
                "album": baseline.get("album"),
                "duration_seconds": baseline.get("duration_seconds"),
                "countable_seconds": round(countable.get(track_id, 0.0), 1),
            })
        return rows

    def _track_snapshot(self, track_id: str) -> dict:
        track = self.state.tracks.get(track_id)
        if track is None:
            return {"track_id": track_id}
        # Readable metadata only; the file path never leaves the app.
        return {
            "track_id": track_id, "title": track.title, "artist": track.artist,
            "album": track.album, "duration_seconds": track.duration_seconds,
            "track_number": track.track_number, "disc_number": track.disc_number,
            "container": track.container,
        }

    # --- Study setup -------------------------------------------------------

    def _current_arms(self) -> list[dict]:
        return [
            {"algorithm": arm, "algorithm_version": ALGORITHMS[arm]["version"],
             "config_fingerprint": config_fingerprint()}
            for arm in protocol.ARMS
        ]

    def preregister(self, pool_id: str, *, seed: int | None = None) -> dict:
        """Freeze the design: arms with versions, the pool snapshot, and the
        balanced randomized schedule, all before any session exists."""
        with self._lock:
            if self.study is not None:
                raise StudyError("study_exists", "A study is already set up in this data directory.")
            pool = self.state.pools.get(pool_id)
            if pool is None:
                raise StudyError("pool_not_found", "Choose an existing shuffle pool for the study.", 404)
            track_ids = [tid for tid in pool.track_ids if tid in self.state.tracks]
            if not track_ids:
                raise StudyError("pool_empty", "The study pool has no tracks from the scanned library.")
            seed = secrets.randbits(64) if seed is None else int(seed)
            schedule = protocol.generate_schedule(seed)
            study = {
                "study_id": "study_" + uuid.uuid4().hex[:12],
                "protocol_id": protocol.PROTOCOL_ID,
                "protocol_version": protocol.PROTOCOL_VERSION,
                "protocol_fingerprint": protocol.protocol_fingerprint(),
                "main_blocks": protocol.MAIN_BLOCKS,
                "sessions_per_block": protocol.SESSIONS_PER_BLOCK,
                "pool": {
                    "pool_id": pool_id, "name": pool.name, "track_count": len(track_ids),
                    "snapshot_sha256": _ids_sha256(track_ids),
                },
                "usage_epoch_id": self.journal.testing_epoch_id,
                "evidence_class": self.evidence_class,
                "origin": self.origin,
                "created_at_utc": self.clock.utc_now().isoformat(),
            }
            try:
                event = self._open_store().initialize({
                    "format_version": STUDY_FORMAT_VERSION,
                    "study": study,
                    "pool_snapshot": track_ids,
                    "authoritative": {"seed": seed, "schedule": schedule,
                                      "arms": self._current_arms()},
                    "evidence_class": self.evidence_class,
                    "origin": self.origin,
                }, "study_preregistered", {
                    **study,
                    "balance": {
                        "blocks": protocol.MAIN_BLOCKS,
                        "sessions_per_block": protocol.SESSIONS_PER_BLOCK,
                        "each_block_contains_each_arm_once": True,
                        "sessions_per_arm": protocol.MAIN_BLOCKS,
                    },
                })
            except Exception:  # noqa: BLE001 - never surface a database error text
                raise StudyError("evidence_write_failed", WRITE_FAILED, 500) from None
            self.study = study
            self._pool_track_ids = track_ids
            self._register_schedule({
                "schedule": schedule, "arms": self._current_arms()})
            self._apply(event)
            return self.public_view()

    def extend(self) -> dict:
        """Add the preregistered extension: six more sessions, two per arm,
        in two further balanced blocks. Only after the main study is revealed."""
        with self._lock:
            self._require_mutable()
            main_blocks = range(1, protocol.MAIN_BLOCKS + 1)
            if not all(self.blocks.get(b) is not None and self.blocks[b].revealed
                       for b in main_blocks):
                raise StudyError("main_study_incomplete", REASONS["main_study_incomplete"])
            if any(entry["block"] > protocol.MAIN_BLOCKS for entry in self._schedule):
                raise StudyError("already_extended", REASONS["already_extended"])
            seed = secrets.randbits(64)
            first = protocol.MAIN_BLOCKS + 1
            schedule = protocol.generate_schedule(
                seed, first_block=first, blocks=protocol.EXTENSION_BLOCKS)
            try:
                event = self.store.append_with_meta({
                    "authoritative_extension": {
                        "seed": seed, "schedule": schedule, "arms": self._current_arms(),
                    },
                }, "study_extended", {
                    "first_block": first,
                    "last_block": first + protocol.EXTENSION_BLOCKS - 1,
                    "sessions": len(schedule),
                    "each_block_contains_each_arm_once": True,
                })
            except Exception:  # noqa: BLE001
                raise StudyError("evidence_write_failed", WRITE_FAILED, 500) from None
            self._register_schedule({"schedule": schedule, "arms": self._current_arms()})
            self._apply(event)
            return self.public_view()

    # --- Session lifecycle -------------------------------------------------

    def _session_shuffle(self, session: SessionState, *, cause: str) -> tuple[int, int]:
        """Generate a queue for the session with its assigned behavior, over the
        frozen study pool and the shared global listening history.

        Returns the journal sequence range the generation wrote, so a session's
        evidence window starts at its own queue request.
        """
        if not any(tid in self.state.tracks for tid in self._pool_track_ids):
            raise StudyError(
                "pool_unavailable",
                "The study pool has no tracks in the scanned library. Scan the library first.")
        before = self.journal.last_sequence()
        shuffle_session = self.state.shuffle(
            self.study["pool"]["pool_id"],
            algorithm=self._assigned[session.slot_id],
            track_ids=list(self._pool_track_ids),
            blind_code=session.blind_code,
        )
        after = self.journal.last_sequence()
        self._append("session_shuffle_linked", {
            "shuffle_session_id": shuffle_session.session_id,
            "cause": cause,
            "usage_first_sequence": before + 1,
            "usage_last_sequence": after,
        }, session_id=session.session_id)
        return before + 1, after

    def start_session(self, context: str, output: str,
                      output_detail: str | None = None) -> dict:
        with self._lock:
            self._require_mutable()
            if self._active() is not None:
                raise StudyError("session_active", REASONS["session_active"])
            if any(s.status == AWAITING_FEEDBACK for s in self.sessions.values()):
                raise StudyError("feedback_pending", REASONS["feedback_pending"])
            context = context.strip() if isinstance(context, str) else ""
            if not context or len(context) > protocol.MAX_CONTEXT_CHARS:
                raise StudyError(
                    "context_required",
                    f"Describe the listening context in up to {protocol.MAX_CONTEXT_CHARS} characters.",
                    400)
            if output not in protocol.OUTPUT_CATEGORIES:
                raise StudyError(
                    "invalid_output",
                    "Choose how you are listening: headphones, speakers, bluetooth, or other.", 400)
            output_detail = (output_detail or "").strip() or None
            slot = self._next_slot()
            if slot is None:
                raise StudyError("study_complete", REASONS["study_complete"])
            algorithm_id = self._assigned[slot["slot_id"]]
            pinned = self._pinned.get(algorithm_id, {})
            if (pinned.get("version") != ALGORITHMS.get(algorithm_id, {}).get("version")
                    or pinned.get("fingerprint") != config_fingerprint()):
                raise self._reject("start_session", "preregistered_version_changed")

            number = len(self.sessions) + 1
            session = SessionState(
                session_id="std_" + uuid.uuid4().hex[:12],
                number=number, block=int(slot["block"]), position=int(slot["position"]),
                slot_id=slot["slot_id"],
                attempt=len(self.by_slot.get(slot["slot_id"], [])) + 1,
                blind_code=f"Q{number:02d}",
            )
            self.sessions[session.session_id] = session
            self.by_slot.setdefault(session.slot_id, []).append(session.session_id)

            # Close any playback still open on the outgoing queue before the
            # new session's linkage begins, then link everything from here on.
            self.state.end_encounter(reason="queue_replacement", natural_end=False)
            self.journal.scored_session_id = session.session_id
            try:
                first_sequence, _last = self._session_shuffle(session, cause="initial")
                self._append("session_started", {
                    "number": session.number, "block": session.block,
                    "position": session.position, "slot_id": session.slot_id,
                    "attempt": session.attempt, "blind_code": session.blind_code,
                    "context": context, "output": output, "output_detail": output_detail,
                    "protocol_version": protocol.PROTOCOL_VERSION,
                    study_replay.NUMERIC_POLICY_KEY: study_replay.CURRENT_NUMERIC_POLICY,
                    "evidence_class": self.evidence_class, "origin": self.origin,
                    "usage_first_sequence": first_sequence,
                }, session_id=session.session_id)
            except StudyError:
                self._abandon_start(session)
                raise
            except Exception:  # noqa: BLE001 - never surface an error text
                self._abandon_start(session)
                raise StudyError("evidence_write_failed", WRITE_FAILED, 500) from None
            return self.public_session(session)

    def _abandon_start(self, session: SessionState) -> None:
        """Undo the in-memory half of a session whose start could not be
        recorded. Its journal events stay in the journal, unclaimed."""
        self.journal.scored_session_id = None
        self.sessions.pop(session.session_id, None)
        claimed = self.by_slot.get(session.slot_id, [])
        if session.session_id in claimed:
            claimed.remove(session.session_id)

    def reshuffle(self) -> dict | None:
        """An early reshuffle inside the active session: same assigned behavior,
        same frozen pool, logged as part of the session."""
        with self._lock:
            session = self._active()
            if session is None:
                return None
            self._session_shuffle(session, cause="early_reshuffle")
            return {"scored_session_id": session.session_id,
                    "blind_code": session.blind_code}

    def record_interruption(self, kind: str, note: str | None = None) -> dict:
        with self._lock:
            session = self._active()
            if session is None:
                raise StudyError("no_active_session", "No scored session is in progress.")
            if kind not in protocol.INTERRUPTION_KINDS:
                raise StudyError("invalid_interruption_kind",
                                 "Choose the kind of interruption.", 400)
            note = (note or "").strip() or None
            elapsed = (self.clock.utc_now() - session.started_at).total_seconds()
            self._append("session_interruption", {
                "kind": kind, "note": note, "elapsed_seconds": round(elapsed, 3),
            }, session_id=session.session_id)
            return self.public_session(session)

    def keep_session(self, session_id: str, note: str | None = None) -> dict:
        """The listener decides an interruption or restart did not invalidate
        the session. Recorded while still blinded."""
        with self._lock:
            self._require_mutable()
            session = self._session(session_id)
            if not self._needs_decision(session):
                raise StudyError("decision_not_required", REASONS["decision_not_required"])
            if session.status != ACTIVE:
                self._guard_unblinded(session, operation="keep_session")
            note = (note or "").strip() or None
            self._append("session_kept", {"note": note}, session_id=session.session_id)
            return self.public_session(session)

    def end_session(self) -> dict:
        """End the active session, check evidence integrity, and determine
        validity exactly by the rule: 45 minutes OR 10 qualifying listened tracks."""
        with self._lock:
            session = self._active()
            if session is None:
                raise StudyError("no_active_session", "No scored session is in progress.")
            # Seal the session in one uninterrupted step: end any open playback,
            # note the last journal sequence, and stop linking. Nothing after
            # this point can be attributed to the session.
            try:
                with self.journal.exclusive():
                    self.state.end_encounter(reason="manual_change", natural_end=False)
                    last_sequence = self.journal.last_sequence()
            finally:
                self.journal.scored_session_id = None
            usage = self.journal.events_for_scored_session(session.session_id)

            ended_at = self.clock.utc_now()
            duration = max(0.0, (ended_at - session.started_at).total_seconds())
            counts = study_replay.summarize(usage)
            validity = protocol.assess_validity(duration, counts["qualifying_listened"])
            integrity = self._integrity(session, usage, last_sequence)
            in_app = _in_app_seconds(usage, self.journal.app_run_id, self.clock.monotonic())
            single_run = len({e["app_run_id"] for e in usage}) <= 1
            clock_check = "not_cross_checked" if not single_run else (
                "ok" if abs(in_app - duration) <= CLOCK_TOLERANCE_SECONDS else "anomaly")

            problems = list(integrity)
            if clock_check == "anomaly" and not validity["meets_listens"]:
                problems.append("clock_anomaly")
            if session.unscorable_reasons:
                problems.extend(r for r in session.unscorable_reasons
                                if r not in problems)
            status = UNSCORABLE if problems else (
                AWAITING_FEEDBACK if validity["meets_rule"] else INVALID)
            qualifying_rows = []
            seen_source: dict[str, str] = {}
            for event in usage:
                if event["event_type"] == "playback_started":
                    seen_source[event["playback_encounter_id"]] = str(
                        event["payload"].get("source"))
            for event in usage:
                if (event["event_type"] == "playback_transition"
                        and event["payload"].get("transition") == "listened"
                        and event["track_id"] in counts["qualifying_track_ids"]):
                    baseline = session.baselines.get(event["track_id"], {})
                    qualifying_rows.append({
                        "track_id": event["track_id"],
                        "title": baseline.get("title"),
                        "artist": baseline.get("artist"),
                        "source": seen_source.get(event["playback_encounter_id"]),
                        "elapsed_seconds": round(
                            (_parse(event["occurred_at_utc"]) - session.started_at).total_seconds(),
                            3),
                    })
            validity.update({
                "status": status,
                "in_app_seconds": round(in_app, 3),
                "clock_check": clock_check,
                "encounters": counts["encounters"],
                "brief_skips": counts["brief_skips"],
                "meaningful_exposures": counts["meaningful_exposures"],
                "countable_seconds": counts["countable_seconds"],
                "reshuffles": session.reshuffles,
                "queue_edits": counts["queue_edits"],
                "manual_selections": counts["manual_selections"],
                "end_reasons": counts["end_reasons"],
                "unterminated_encounters": counts["unterminated_encounters"],
                "interruptions": len(session.interruptions),
                "restarts": session.restarts,
                "integrity_ok": not problems,
                "integrity_problems": problems,
                "qualifying_tracks": qualifying_rows,
            })
            self._append("session_ended", {
                "status": status,
                "duration_seconds": validity["duration_seconds"],
                "validity": validity,
                "needs_decision": self._needs_decision(session),
                "protocol_version": protocol.PROTOCOL_VERSION,
                "usage_window": {
                    "first_sequence": session.usage_first_sequence,
                    "last_sequence": last_sequence,
                    "events": len(usage),
                },
            }, session_id=session.session_id, at=ended_at)
            return self.public_session(session)

    def _integrity(self, session: SessionState, usage: list[dict],
                   last_sequence: int) -> list[str]:
        """Evidence-integrity problems that make a session unscorable (ticket 13).

        Returns stable category names only; none of them names an algorithm.
        """
        problems: list[str] = []
        window = self.journal.events_between(session.usage_first_sequence, last_sequence)
        expected = last_sequence - session.usage_first_sequence + 1
        if expected >= 0 and len(window) != expected:
            problems.append("usage_sequence_gap")
        if any(event.get("scored_session_id") != session.session_id for event in window):
            problems.append("unlinked_events_in_window")
        if session.write_failed:
            problems.append("required_write_failed")
        if session.chain_broken or not self.chain_ok:
            problems.append("study_chain_broken")

        generated = [e for e in usage if e["event_type"] == "queue_generated"]
        if not generated:
            problems.append("no_queue_recorded")
        assigned = self._assigned.get(session.slot_id)
        pinned = self._pinned.get(assigned or "", {})
        for event in generated:
            payload = event["payload"]
            if (payload.get("algorithm") != assigned
                    or payload.get("algorithm_version") != pinned.get("version")
                    or payload.get("config_fingerprint") != pinned.get("fingerprint")):
                problems.append("assigned_algorithm_mismatch")
                break

        for problem in self._evidence_problems(session, usage):
            if problem not in problems:
                problems.append(problem)
        return problems

    def _evidence_problems(self, session: SessionState, usage: list[dict]) -> list[str]:
        """What the session's own journal events, anchors and baselines fail to
        prove. Derived from the stored records every time, so it holds after a
        restart even when the failed write itself could not be recorded."""
        problems = study_replay.evidence_problems(usage, session.anchors, session.baselines)
        # The transitions are replayed under the policy the session was
        # recorded under. One this build cannot read is reported as such and
        # the transitions are not judged at all.
        policy = session.numeric_policy
        if policy is None:
            problems.append("numeric_policy_unsupported")
        elif not study_replay.replay_transitions(usage, session.baselines, policy)["agrees"]:
            problems.append("replay_mismatch")
        return problems

    # --- Feedback, exclusions, block choices, reveal -----------------------

    def questionnaire(self, session_id: str) -> dict:
        with self._lock:
            session = self._session(session_id)
            if session.status == ACTIVE:
                raise StudyError("session_active", REASONS["session_active"])
            if not session.questionnaire_shown and session.revealed is None:
                self._append("questionnaire_shown", {}, session_id=session.session_id)
            usage = self.journal.events_for_scored_session(session.session_id)
            return {
                "questionnaire": _questionnaire_definition(),
                "played_tracks": self._played_tracks(session, usage),
                "answers": session.feedback_current,
                "submitted": session.feedback_original is not None,
                "skipped": session.feedback_skipped is not None,
                "needs_decision": self._needs_decision(session),
            }

    def _validate_submission(self, session: SessionState, answers) -> list[str]:
        problems = protocol.validate_answers(answers)
        if problems:
            return problems
        track_id = answers.get("implicated_track_id")
        if track_id is not None:
            usage = self.journal.events_for_scored_session(session.session_id)
            if track_id not in {row["track_id"] for row in self._played_tracks(session, usage)}:
                return ["implicated_track_id must be a track heard in this session"]
        return []

    def submit_feedback(self, session_id: str, answers: dict) -> dict:
        with self._lock:
            self._require_mutable()
            session = self._session(session_id)
            if session.status == ACTIVE:
                raise StudyError("session_active", REASONS["session_active"])
            if session.feedback_original is not None:
                raise StudyError("feedback_already_submitted",
                                 REASONS["feedback_already_submitted"])
            if session.status == EXCLUDED:
                raise StudyError("session_excluded", REASONS["session_excluded"])
            self._guard_unblinded(session, operation="submit_feedback")
            if self._needs_decision(session):
                raise StudyError("interruption_decision_required",
                                 REASONS["interruption_decision_required"])
            problems = self._validate_submission(session, answers)
            if problems:
                raise StudyError("invalid_answers", " ".join(problems), 400)
            answers = _normalized_answers(answers)
            self._append("feedback_submitted", {
                "answers": answers, "protocol_version": protocol.PROTOCOL_VERSION,
            }, session_id=session.session_id)
            return self.public_session(session)

    def skip_feedback(self, session_id: str, reason: str | None = None) -> dict:
        """Omit the questionnaire. A session without ratings cannot be scored,
        so its slot is replaced."""
        with self._lock:
            self._require_mutable()
            session = self._session(session_id)
            if session.status == ACTIVE:
                raise StudyError("session_active", REASONS["session_active"])
            if session.feedback_original is not None:
                raise StudyError("feedback_not_skippable", REASONS["feedback_not_skippable"])
            if session.status == EXCLUDED:
                raise StudyError("session_excluded", REASONS["session_excluded"])
            self._guard_unblinded(session, operation="skip_feedback")
            self._append("feedback_skipped", {
                "reason": (reason or "").strip() or None,
            }, session_id=session.session_id)
            return self.public_session(session)

    def correct_feedback(self, session_id: str, answers: dict, reason: str) -> dict:
        """Append a correction that links to the original submission. The
        original is never rewritten."""
        with self._lock:
            self._require_mutable()
            session = self._session(session_id)
            if session.feedback_original is None:
                raise StudyError("feedback_not_submitted", REASONS["feedback_not_submitted"])
            if session.status == EXCLUDED:
                # The exclusion closed this session; its answers go with it.
                raise StudyError("session_excluded", REASONS["session_excluded"])
            self._guard_unblinded(session, operation="correct_feedback")
            reason = (reason or "").strip()
            if not reason:
                raise StudyError("correction_reason_required",
                                 "Say why the answer is being corrected.", 400)
            problems = self._validate_submission(session, answers)
            if problems:
                raise StudyError("invalid_answers", " ".join(problems), 400)
            self._append("feedback_corrected", {
                "corrects": session.feedback_original["event_id"],
                "answers": _normalized_answers(answers),
                "reason": reason,
            }, session_id=session.session_id)
            return self.public_session(session)

    def exclude(self, session_id: str, reason: str, note: str | None = None) -> dict:
        """Declare an exclusion. Allowed only before the block is revealed and
        sealed; an excluded session is replaced in the same slot."""
        with self._lock:
            self._require_mutable()
            session = self._session(session_id)
            if session.status not in (AWAITING_FEEDBACK, COMPLETE, INVALID):
                raise StudyError("not_excludable", REASONS["not_excludable"])
            if reason not in protocol.EXCLUSION_REASONS:
                raise StudyError("invalid_exclusion_reason",
                                 "Choose the reason for the exclusion.", 400)
            self._guard_unblinded(session, operation="exclude")
            self._append("session_excluded", {
                "reason": reason, "note": (note or "").strip() or None,
            }, session_id=session.session_id)
            return self.public_session(session)

    def _complete_sessions(self, block: int) -> dict[str, SessionState]:
        return {s.session_id: s for s in self._block_attempts(block)
                if s.status == COMPLETE}

    def submit_block_choice(self, block: int, chosen_session_id: str) -> dict:
        """The label-hidden everyday-use choice. Submitting it seals the block."""
        with self._lock:
            self._require_mutable()
            state = self._block(block)
            if state.choice_session_id is not None:
                raise StudyError("block_choice_submitted", REASONS["block_choice_submitted"])
            attempts = self._block_attempts(int(block))
            complete = self._complete_sessions(int(block))
            slots_complete = sum(
                1 for position in range(1, protocol.SESSIONS_PER_BLOCK + 1)
                if self._slot_complete(_slot_id(int(block), position)))
            if (slots_complete < protocol.SESSIONS_PER_BLOCK
                    or any(s.status == ACTIVE for s in attempts)):
                raise StudyError("block_not_complete", REASONS["block_not_complete"])
            chosen = complete.get(chosen_session_id)
            if chosen is None:
                raise StudyError("invalid_choice", REASONS["invalid_choice"], 400)
            self._append("block_choice_submitted", {
                "block": int(block), "chosen_session_id": chosen.session_id,
                "chosen_blind_code": chosen.blind_code,
            })
            return self.public_block(int(block))

    def correct_block_choice(self, block: int, chosen_session_id: str, reason: str) -> dict:
        with self._lock:
            self._require_mutable()
            state = self._block(block)
            if state.choice_session_id is None:
                raise StudyError("choice_not_submitted", REASONS["choice_not_submitted"])
            if state.revealed:
                raise self._reject("correct_block_choice", "session_revealed")
            chosen = self._complete_sessions(int(block)).get(chosen_session_id)
            if chosen is None:
                raise StudyError("invalid_choice", REASONS["invalid_choice"], 400)
            reason = (reason or "").strip()
            if not reason:
                raise StudyError("correction_reason_required",
                                 "Say why the choice is being corrected.", 400)
            self._append("block_choice_corrected", {
                "corrects": state.choice_event_id,
                "block": int(block), "chosen_session_id": chosen.session_id,
                "chosen_blind_code": chosen.blind_code, "reason": reason,
            })
            return self.public_block(int(block))

    def reveal_block(self, block: int) -> dict:
        """Unblind a block. Permitted only once every slot holds a rated valid
        session and the label-hidden everyday-use choice is recorded."""
        with self._lock:
            self._require_mutable()
            state = self._block(block)
            if state.choice_session_id is None:
                raise StudyError("block_choice_required", REASONS["block_choice_required"])
            attempts = self._block_attempts(int(block))
            if any(s.status == ACTIVE for s in attempts):
                raise StudyError("session_active", REASONS["session_active"])
            for session in attempts:
                if session.revealed is not None:
                    continue
                generated = [
                    e["payload"] for e in self.journal.events_for_scored_session(session.session_id)
                    if e["event_type"] == "queue_generated"]
                last = generated[-1] if generated else {}
                assigned = self._assigned.get(session.slot_id)
                self._append("algorithm_revealed", {
                    "block": int(block), "blind_code": session.blind_code,
                    "algorithm": last.get("algorithm"),
                    "algorithm_version": last.get("algorithm_version"),
                    "config_fingerprint": last.get("config_fingerprint"),
                    "matches_assignment": last.get("algorithm") == assigned,
                }, session_id=session.session_id)
            return self.public_block(int(block))

    def _extension_registered(self) -> bool:
        return any(number > protocol.MAIN_BLOCKS for number in self.blocks)

    def _main_revealed(self) -> bool:
        return self._schedule_revealed(1, protocol.MAIN_BLOCKS)

    def _extension_revealed(self) -> bool:
        return self._schedule_revealed(protocol.MAIN_BLOCKS + 1,
                                       protocol.MAIN_BLOCKS + protocol.EXTENSION_BLOCKS)

    def _schedule_revealed(self, first: int, last: int) -> bool:
        """Whether every registered block from ``first`` to ``last`` is
        revealed. A block that is registered but not revealed counts against,
        so a schedule with none of its blocks registered is not revealed."""
        return all(self.blocks.get(number) is not None and self.blocks[number].revealed
                   for number in range(first, last + 1))

    # --- Participant-safe views --------------------------------------------

    def _live_listened_count(self, session: SessionState) -> int:
        with self._live_lock:
            return len(self._live_listened.get(session.session_id, ()))

    def public_session(self, session: SessionState) -> dict:
        """Everything a participant may see about one session. Built only from
        fields that never held the assignment; the algorithm appears solely via
        the reveal record."""
        block = self.blocks.get(session.block) or BlockState()
        if session.status == ACTIVE:
            elapsed = max(0.0, (self.clock.utc_now() - session.started_at).total_seconds())
            validity = {**protocol.assess_validity(elapsed, self._live_listened_count(session)),
                        "status": ACTIVE}
        else:
            validity = dict(session.validity) if session.validity else {"status": session.status}
        blinded = session.revealed is None
        open_for_change = blinded and not block.sealed
        original = session.feedback_original
        view = {
            "session_id": session.session_id,
            "number": session.number,
            "blind_code": session.blind_code,
            "block": session.block,
            "position": session.position,
            "slot_id": session.slot_id,
            "attempt": session.attempt,
            "status": session.status,
            "started_at": session.started_at.isoformat() if session.started_at else None,
            "ended_at": session.ended_at.isoformat() if session.ended_at else None,
            "context": session.context,
            "output": session.output,
            "output_detail": session.output_detail,
            "validity": validity,
            "feedback": {
                "submitted": original is not None,
                "skipped": session.feedback_skipped is not None,
                "answers": session.feedback_current,
                "original_answers": original["answers"] if original else None,
                "event_id": original["event_id"] if original else None,
                "sequence_number": original["sequence_number"] if original else None,
                "submitted_at": original["at"] if original else None,
                "corrections": [
                    {"answers": c["answers"], "reason": c["reason"], "at": c["at"],
                     "sequence_number": c["sequence_number"], "corrects": c["corrects"]}
                    for c in session.corrections
                ],
            },
            "revealed": session.revealed is not None,
            "interruptions": [
                {"kind": i["kind"], "note": i.get("note"), "at": i["at"],
                 "elapsed_seconds": i.get("elapsed_seconds"),
                 "sequence_number": i["sequence_number"]}
                for i in session.interruptions
            ],
            "restarts": session.restarts,
            "needs_decision": self._needs_decision(session),
            "kept_despite_interruption": session.kept is not None,
            "exclusion": ({
                "reason": session.exclusion["reason"], "note": session.exclusion.get("note"),
                "at": session.exclusion["at"],
                "sequence_number": session.exclusion["sequence_number"],
            } if session.exclusion else None),
            "can_keep": self._needs_decision(session) and open_for_change,
            "can_rate": (session.status in (AWAITING_FEEDBACK, INVALID, UNSCORABLE)
                         and original is None and open_for_change),
            "can_exclude": (session.status in (AWAITING_FEEDBACK, COMPLETE, INVALID)
                            and open_for_change),
            "can_correct": (original is not None and session.status != EXCLUDED
                            and open_for_change),
        }
        # The behavior is named only once the block is revealed. Until then the
        # keys are absent, not merely null, so a blinded response has nothing
        # that even refers to an algorithm.
        if session.revealed is not None:
            view["algorithm"] = session.revealed["algorithm"]
            view["algorithm_version"] = session.revealed.get("algorithm_version")
            view["matches_assignment"] = session.revealed.get("matches_assignment")
        return view

    def public_block(self, block: int) -> dict:
        state = self._block(block)
        attempts = self._block_attempts(block)
        chosen = self.sessions.get(state.choice_session_id or "")
        return {
            "block": block,
            "sealed": state.sealed,
            "revealed": state.revealed,
            "complete": all(
                self._slot_complete(_slot_id(block, position))
                for position in range(1, protocol.SESSIONS_PER_BLOCK + 1)
            ) and not any(s.status == ACTIVE for s in attempts),
            "choice": ({
                "session_id": chosen.session_id, "blind_code": chosen.blind_code,
                "corrections": state.choice_corrections,
            } if chosen else None),
            "slots": [
                {"slot_id": _slot_id(block, position), "position": position,
                 "complete": self._slot_complete(_slot_id(block, position))}
                for position in range(1, protocol.SESSIONS_PER_BLOCK + 1)
            ],
            "sessions": [self.public_session(s) for s in attempts],
        }

    def public_view(self) -> dict:
        with self._lock:
            view: dict[str, Any] = {
                "evidence_class": self.evidence_class,
                "origin": self.origin,
                "readonly_reason": self.readonly_reason,
                "integrity": {"chain_ok": self.chain_ok, "chain_problem": self.chain_problem},
                "study": None,
            }
            if self.study is None:
                # No session exists yet, so naming the arms on the set-up
                # screen unblinds nothing; it lets the listener preregister
                # knowing what is being compared.
                view["protocol"] = protocol.definition()
                return view
            attempts = list(self.sessions.values())
            blocks = [self.public_block(number) for number in sorted(self.blocks)]
            extended = self._extension_registered()
            # Counted over the registered blocks, not over the sessions started
            # so far: revealing block 1 leaves five blinded blocks.
            all_registered_revealed = self._main_revealed() and self._extension_revealed()
            status = "in_progress"
            if all_registered_revealed:
                status = "complete"
            elif self._main_revealed() and not extended:
                status = "main_complete"
            slot = self._next_slot()
            active = self._active()
            view["study"] = {
                "study_id": self.study["study_id"],
                "protocol_id": self.study["protocol_id"],
                "protocol_version": self.study["protocol_version"],
                "protocol_fingerprint": self.study["protocol_fingerprint"],
                # Arm names appear only on the preregistration screen, before
                # any session exists to unblind.
                "protocol": (protocol.definition() if not attempts
                             else protocol.public_definition()),
                "pool": self.study["pool"],
                "created_at_utc": self.study["created_at_utc"],
                "status": status,
                "blocks_total": len(self.blocks),
                "main_blocks": protocol.MAIN_BLOCKS,
                "sessions_per_block": protocol.SESSIONS_PER_BLOCK,
                "extension_blocks": max(0, len(self.blocks) - protocol.MAIN_BLOCKS),
                "extension_available": (self._main_revealed()
                                        and len(self.blocks) == protocol.MAIN_BLOCKS),
                "counts": {
                    "valid": sum(1 for s in attempts if s.status == COMPLETE),
                    "excluded": sum(1 for s in attempts if s.status == EXCLUDED),
                    "invalid": sum(1 for s in attempts if s.status == INVALID),
                    "unscorable": sum(1 for s in attempts if s.status == UNSCORABLE),
                    "awaiting_feedback": sum(1 for s in attempts
                                             if s.status == AWAITING_FEEDBACK),
                    "revealed": sum(1 for s in attempts if s.revealed is not None),
                },
                "blocks": blocks,
                "next": ({
                    "number": len(attempts) + 1, "block": int(slot["block"]),
                    "position": int(slot["position"]), "slot_id": slot["slot_id"],
                    "attempt": len(self.by_slot.get(slot["slot_id"], [])) + 1,
                    "blind_code": f"Q{len(attempts) + 1:02d}",
                } if slot and active is None else None),
                "active": (self.public_session(active) if active is not None else None),
                "pending": {
                    "feedback": [s.session_id for s in attempts
                                 if s.status == AWAITING_FEEDBACK],
                    "decisions": [s.session_id for s in attempts
                                  if s.status != ACTIVE and self._needs_decision(s)],
                    "block_choice": [b["block"] for b in blocks
                                     if b["complete"] and b["choice"] is None],
                    "reveal": [b["block"] for b in blocks
                               if b["choice"] is not None and not b["revealed"]],
                },
            }
            return view

    # --- Scorecard and export material -------------------------------------

    def _pacing(self) -> dict:
        starts = sorted(s.started_at for s in self.sessions.values()
                        if s.status == COMPLETE and s.started_at)
        if not starts:
            return {"rated_valid_sessions": 0}
        span_days = (starts[-1] - starts[0]).total_seconds() / 86400.0
        return {
            "rated_valid_sessions": len(starts),
            "listening_days": len({s.date().isoformat() for s in starts}),
            "first_session_utc": starts[0].isoformat(),
            "last_session_utc": starts[-1].isoformat(),
            "span_days": round(span_days, 2),
            "required_span_days": 14,
            # Reported, never enforced: the standard asks for at least two weeks.
            "meets_two_week_spread": True if span_days >= 14 else False,
        }

    def scorecard_data(self) -> dict:
        with self._lock:
            if self.study is None:
                raise StudyError("no_study", "No study has been set up yet.", 404)
            view = self.public_view()
            sessions = list(self.sessions.values())
            return {
                "generated_at_utc": self.clock.utc_now().isoformat(),
                "evidence_class": self.evidence_class,
                "origin": self.origin,
                "study": view["study"],
                "integrity": {
                    "chain_ok": self.chain_ok,
                    "chain_problem": self.chain_problem,
                    "chain_event_count": self.store.event_count(),
                    "readonly_reason": self.readonly_reason,
                    "journal_failed_writes": self.journal.failed_writes,
                    "anchor_notify_failures": self.journal.notify_failures,
                    # Counted from the evidence, not from a failure counter: an
                    # anchor the process never attempted is not in any counter.
                "unanchored_events": sum(self._unanchored_events(s) for s in sessions),
                },
                "pacing": self._pacing(),
            }

    def _unanchored_events(self, session: SessionState) -> int:
        return max(0, len(self.journal.events_for_scored_session(session.session_id))
                   - len(session.anchors))

    def export_bundle(self) -> dict:
        """Everything the export needs, already blinding-filtered."""
        with self._lock:
            if self.study is None:
                raise StudyError("no_study", "No study has been set up yet.", 404)
            sessions_out = []
            tracks: dict[str, dict] = {}
            for session in sorted(self.sessions.values(), key=lambda s: s.number):
                rows = []
                for event in self.journal.events_for_scored_session(session.session_id):
                    row = {column: event[column] for column in JOURNAL_COLUMNS}
                    if session.revealed is None and event["event_type"] in WITHHELD_USAGE_TYPES:
                        row["payload"] = {"withheld": WITHHELD_NOTE}
                        row["_withheld"] = True
                    else:
                        row["payload_text"] = event["payload_text"]
                    rows.append(row)
                for track_id in session.baselines:
                    tracks[track_id] = self._track_snapshot(track_id)
                answers = session.feedback_current or {}
                if answers.get("implicated_track_id"):
                    tracks[answers["implicated_track_id"]] = self._track_snapshot(
                        answers["implicated_track_id"])
                sessions_out.append({
                    "session_id": session.session_id,
                    "number": session.number,
                    "blind_code": session.blind_code,
                    "block": session.block,
                    "position": session.position,
                    "slot_id": session.slot_id,
                    "attempt": session.attempt,
                    "revealed": session.revealed is not None,
                    "event_file": f"study/sessions/{session.number:02d}-{session.session_id}/usage_events.ndjson",
                    "usage_first_sequence": session.usage_first_sequence,
                    "events": rows,
                })
            # An assignment record leaves the store only once every block it
            # schedules is revealed. The extension has its own seed, so the
            # main schedule is released without it.
            main_revealed = self._main_revealed()
            extension_revealed = self._extension_revealed()
            return {
                "created_at_utc": self.clock.utc_now().isoformat(),
                "evidence_class": self.evidence_class,
                "origin": self.origin,
                "study": self.study,
                "protocol": (protocol.definition() if main_revealed and extension_revealed
                             else protocol.public_definition()),
                "events": self.store.events(),
                "sessions": sessions_out,
                "tracks": tracks,
                "chain": self.store.verify_chain().__dict__,
                "readonly_reason": self.readonly_reason,
                "authoritative": ({
                    "main": self.store.meta_get("authoritative") if main_revealed else None,
                    "extension": (self.store.meta_get("authoritative_extension")
                                  if extension_revealed else None),
                } if main_revealed or extension_revealed else None),
            }


# --- Pure helpers -----------------------------------------------------------

def _questionnaire_definition() -> dict:
    public = protocol.public_definition()
    return {
        "protocol_id": public["protocol_id"],
        "protocol_version": public["protocol_version"],
        "ratings": public["ratings"],
        "favorite_balance": public["favorite_balance"],
        "repeated_too_soon": public["repeated_too_soon"],
        "note": public["note"],
    }


def _normalized_answers(answers: dict) -> dict:
    return {
        **{key: int(answers[key]) for key, _low, _high in protocol.RATINGS},
        "favorite_balance": int(answers["favorite_balance"]),
        "repeated_too_soon": bool(answers["repeated_too_soon"]),
        "implicated_track_id": answers.get("implicated_track_id"),
        "note": (answers.get("note") or "").strip() or None,
    }


def _in_app_seconds(usage: list[dict], current_run: str,
                    current_monotonic: float) -> float:
    """Time the app was running while the session was active, per app run.

    Wall-clock span is what the validity rule measures; this is its
    cross-check, and it excludes any time the app was stopped.
    """
    spans: dict[str, list[float]] = {}
    for event in usage:
        mono = event["monotonic_time_ms"] / 1000.0
        span = spans.setdefault(event["app_run_id"], [mono, mono])
        span[1] = max(span[1], mono)
    if current_run in spans:
        spans[current_run][1] = current_monotonic
    return sum(high - low for low, high in spans.values())
