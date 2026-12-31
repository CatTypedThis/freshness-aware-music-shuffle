"""Application state: ties the scanner, shuffle, listening, and journal together.

Holds the active shuffle session, queue revisions, the current playback
encounter, per-track preferences, and the player-first hierarchy settled in
ticket 08:
  - selecting an algorithm arms the NEXT explicit Shuffle
  - the active stable queue keeps its own visible mode and never reorders
    merely because a different mode was selected
  - pressing Shuffle snapshots the selected pool and makes the armed mode active

Scored studies (ticket 16) add a harness beside the player. While a scored
session is active its assigned behavior generates the queue, every journal
event is linked to the session, and the participant sees only a blind code.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from clock import SystemClock
from journal import Journal
from library import ScannedTrack, ScanResult, read_artwork, scan_library
from listening import (
    Encounter,
    LibraryListening,
    end_encounter,
)
from shuffle import (
    ALGORITHMS,
    BLINDED_CODES,
    PoolTrack,
    QueueGeneration,
    generate_queue,
)
from study import (
    WITHHELD_NOTE,
    WITHHELD_USAGE_TYPES,
    StudyHarness,
    default_origin,
    guard_live_data_dir,
    resolve_evidence_class,
)

PREFERENCE_STATES = ("less", "neutral", "liked", "favorite")
DEFAULT_ROOT = os.environ.get("MUSIC_LIBRARY_ROOT", str(Path.home() / "Music"))


@dataclass
class ShufflePool:
    pool_id: str
    name: str
    track_ids: list[str]


@dataclass
class QueueEntry:
    """One slot in a shuffle session. May be generated or explicitly added."""

    queue_entry_id: str
    track_id: str
    index: int
    reached: bool = False


@dataclass
class ShuffleSession:
    session_id: str
    pool_id: str
    algorithm: str
    queue_generation: QueueGeneration
    queue: list[QueueEntry] = field(default_factory=list)
    current_index: int = 0
    revision: int = 1
    created_monotonic: float = 0.0


class AppState:
    """In-memory app state. Disposable snapshots cache startup; the journal is
    authoritative. Persisted to a small JSON sidecar for restart restoration."""

    def __init__(self, data_dir: str | Path, library_root: str = DEFAULT_ROOT,
                 evidence_class: str | None = None, origin: str | None = None,
                 clock: Any = None) -> None:
        self.data_dir = Path(data_dir)
        # Refuse, do not merely avoid: a test process must never open the live
        # data directory, however it was constructed (ticket 17's lesson).
        guard_live_data_dir(self.data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.library_root = library_root
        # Timestamps are evidence, so the clock is a dependency rather than a
        # direct call. Tests inject a deterministic clock.
        self.clock = clock or SystemClock()
        # Evidence classification: only the live data directory records
        # genuine listening by default; anything else is synthetic (ticket 16).
        self.evidence_class = resolve_evidence_class(self.data_dir, evidence_class)
        self.origin = origin or default_origin()
        self.journal = Journal(self.data_dir / "usage_journal.db", clock=self.clock)
        self.tracks: dict[str, ScannedTrack] = {}
        self.scan_result: ScanResult | None = None
        self.pools: dict[str, ShufflePool] = {}
        self.preferences: dict[str, str] = {}  # track_id -> preference state
        self.listening = LibraryListening()
        # Player-first hierarchy state.
        self.armed_algorithm: str = "candidate_b"
        self.blinded_mode: bool = False
        self.active_session: ShuffleSession | None = None
        self.current_encounter: Encounter | None = None
        self._state_file = self.data_dir / "app_state.json"
        self._restore()
        # The scored-study harness reads the journal, so it is built last. Its
        # hooks let it anchor every journal event and mark a session unscorable
        # when a required write fails.
        self.study = StudyHarness(self, evidence_class=self.evidence_class, origin=self.origin)
        self.journal.on_append = self.study.on_usage_event
        self.journal.on_write_failure = self.study.on_usage_write_failure

    # --- Lifecycle ---------------------------------------------------------

    def start(self) -> None:
        self.journal.record_app_run_start()
        self.study.on_app_start()

    def close(self) -> None:
        self._persist()
        self.journal.close()
        self.study.close()

    def _save(self) -> None:
        """Persist after a state mutation so an abrupt stop loses nothing."""
        self._persist()

    def _persist(self) -> None:
        snapshot = {
            "version": 2,
            "saved_wall": datetime.now(timezone.utc).isoformat(),
            "library_root": self.library_root,
            "preferences": self.preferences,
            "pools": {
                pid: {"name": p.name, "track_ids": p.track_ids}
                for pid, p in self.pools.items()
            },
            "armed_algorithm": self.armed_algorithm,
            "listening": self.listening.to_dict(),
            "active_session": self._session_to_dict() if self.active_session else None,
            # Cache the track index so a restart doesn't force a 90-second rescan.
            "tracks": [self._track_to_dict(t) for t in self.tracks.values()],
        }
        tmp = self._state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._state_file)  # atomic on same filesystem

    def _restore(self) -> None:
        if not self._state_file.exists():
            return
        try:
            data = json.loads(self._state_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return
        self.library_root = data.get("library_root", self.library_root)
        self.preferences = data.get("preferences", {})
        self.armed_algorithm = data.get("armed_algorithm", "candidate_b")
        for pid, info in data.get("pools", {}).items():
            self.pools[pid] = ShufflePool(pid, info["name"], info["track_ids"])

        # Restore the track index from cache (avoids a full rescan on restart).
        restored_tracks = {}
        for td in data.get("tracks", []):
            track = self._track_from_dict(td)
            if track:
                restored_tracks[track.track_id] = track
        self.tracks = restored_tracks

        # Restore listening state, re-anchoring monotonic timestamps to the
        # current process clock so recency math stays correct across restarts.
        if "listening" in data:
            self.listening = LibraryListening.from_dict(data["listening"])
            self._reanchor_monotonic_clocks(data.get("saved_wall"))

        # Restore the active shuffle session so the queue survives restarts.
        sess_data = data.get("active_session")
        if sess_data and self.tracks:
            self.active_session = self._session_from_dict(sess_data)

    def _reanchor_monotonic_clocks(self, saved_wall: str | None) -> None:
        """Shift restored monotonic timestamps onto the current process clock.

        time.monotonic() resets to zero each process, so old values are
        meaningless. We compute the real-world elapsed since the save and
        shift every saved monotonic timestamp back by that delta, so the
        differences (now - last_listen) used by recency math stay correct.
        """
        if not saved_wall:
            return
        try:
            saved_dt = datetime.fromisoformat(saved_wall)
        except ValueError:
            return
        elapsed_real = (datetime.now(timezone.utc) - saved_dt).total_seconds()
        now_mono = time.monotonic()
        shift = now_mono - elapsed_real
        from listening import TrackListeningState
        for tid, state in list(self.listening.by_track.items()):
            new_ll = shift + state.last_listen_monotonic if state.last_listen_monotonic is not None else None
            new_le = shift + state.last_exposure_monotonic if state.last_exposure_monotonic is not None else None
            self.listening.by_track[tid] = TrackListeningState(
                track_id=state.track_id,
                last_listen_monotonic=new_ll,
                last_listen_wall=state.last_listen_wall,
                listens_ago=state.listens_ago,
                last_exposure_monotonic=new_le,
                accumulated_exposure_seconds=state.accumulated_exposure_seconds,
                coverage_open=state.coverage_open,
                is_listened=state.is_listened,
            )
        self.listening.monotonic_origin = shift

    @staticmethod
    def _track_to_dict(track: ScannedTrack) -> dict:
        return {
            "track_id": track.track_id,
            "file_signature": track.file_signature,
            "container": track.container,
            "duration_seconds": track.duration_seconds,
            "title": track.title,
            "artist": track.artist,
            "album": track.album,
            "track_number": track.track_number,
            "disc_number": track.disc_number,
            "has_artwork": track.has_artwork,
            "byte_size": track.byte_size,
            "file_path": track.file_path,
        }

    @staticmethod
    def _track_from_dict(d: dict) -> ScannedTrack | None:
        try:
            return ScannedTrack(
                track_id=d["track_id"],
                file_signature=d["file_signature"],
                container=d["container"],
                duration_seconds=d["duration_seconds"],
                title=d["title"],
                artist=d["artist"],
                album=d["album"],
                track_number=d.get("track_number"),
                disc_number=d.get("disc_number"),
                has_artwork=d.get("has_artwork", False),
                byte_size=d["byte_size"],
                file_path=d["file_path"],
            )
        except (KeyError, TypeError):
            return None

    def _session_to_dict(self) -> dict:
        s = self.active_session
        return {
            "session_id": s.session_id,
            "pool_id": s.pool_id,
            "algorithm": s.algorithm,
            "current_index": s.current_index,
            "revision": s.revision,
            "queue_generation": {
                "algorithm": s.queue_generation.algorithm,
                "algorithm_version": s.queue_generation.algorithm_version,
                "config_fingerprint": s.queue_generation.config_fingerprint,
                "seed": s.queue_generation.seed,
                "track_ids": list(s.queue_generation.track_ids),
            },
            "queue": [
                {"queue_entry_id": e.queue_entry_id, "track_id": e.track_id,
                 "index": e.index, "reached": e.reached}
                for e in s.queue
            ],
        }

    def _session_from_dict(self, d: dict) -> ShuffleSession | None:
        try:
            gen_data = d["queue_generation"]
            from shuffle import PositionEvidence
            gen = QueueGeneration(
                algorithm=gen_data["algorithm"],
                algorithm_version=gen_data["algorithm_version"],
                config_fingerprint=gen_data["config_fingerprint"],
                seed=gen_data["seed"],
                track_ids=tuple(gen_data["track_ids"]),
                positions=tuple(),  # per-position evidence not needed for restore
                diversity_relaxations=0,
                recent_fallbacks=0,
                coverage_floor_satisfied=True,
            )
            session = ShuffleSession(
                session_id=d["session_id"],
                pool_id=d["pool_id"],
                algorithm=d["algorithm"],
                queue_generation=gen,
                current_index=d.get("current_index", 0),
                revision=d.get("revision", 1),
                created_monotonic=time.monotonic(),
            )
            session.queue = [
                QueueEntry(
                    queue_entry_id=e["queue_entry_id"],
                    track_id=e["track_id"],
                    index=e["index"],
                    reached=e.get("reached", False),
                )
                for e in d["queue"]
            ]
            return session
        except (KeyError, TypeError):
            return None

    # --- Library -----------------------------------------------------------

    def scan(self, progress=None) -> ScanResult:
        self.journal.record_library_scan("started", root=self.library_root)
        result = scan_library(self.library_root, progress=progress)
        self.scan_result = result
        self.tracks = {t.track_id: t for t in result.tracks}
        self.journal.record_library_scan(
            "completed",
            track_count=result.track_count,
            skipped_count=len(result.skipped),
        )
        self._save()
        return result

    def track(self, track_id: str) -> ScannedTrack | None:
        return self.tracks.get(track_id)

    def artwork_for(self, track_id: str) -> tuple[bytes, str] | None:
        track = self.track(track_id)
        return read_artwork(track) if track else None

    # --- Pools -------------------------------------------------------------

    def create_pool(self, name: str, track_ids: list[str] | None = None) -> ShufflePool:
        pool_id = "pool_" + uuid.uuid4().hex[:10]
        ids = track_ids if track_ids is not None else list(self.tracks.keys())
        pool = ShufflePool(pool_id, name, ids)
        self.pools[pool_id] = pool
        self.journal.record_pool_snapshot(pool_id, name, ids)
        self._save()
        return pool

    # --- Preferences -------------------------------------------------------

    def preference(self, track_id: str) -> str:
        return self.preferences.get(track_id, "neutral")

    def set_preference(self, track_id: str, new_state: str) -> None:
        if new_state not in PREFERENCE_STATES:
            raise ValueError(new_state)
        old = self.preference(track_id)
        if old == new_state:
            return
        self.preferences[track_id] = new_state
        self.journal.record_preference_change(track_id, old, new_state)
        self._save()

    # --- Algorithm selector (arms next Shuffle; never reorders active) -----

    def armed_label(self) -> str:
        code = BLINDED_CODES[self.armed_algorithm]
        return code if self.blinded_mode else ALGORITHMS[self.armed_algorithm]["label"]

    def arm_algorithm(self, algorithm: str) -> None:
        if algorithm not in ALGORITHMS:
            raise ValueError(algorithm)
        if self.active_session and algorithm == self.active_session.algorithm:
            return  # already active
        self.armed_algorithm = algorithm
        self.journal.record_algorithm_armed(algorithm, self.armed_label())

    def toggle_blinded(self, blinded: bool) -> None:
        self.blinded_mode = blinded

    # --- Shuffle -----------------------------------------------------------

    def _pool_tracks(self, pool: ShufflePool,
                     track_ids: list[str] | None = None) -> list[PoolTrack]:
        ids = track_ids if track_ids is not None else pool.track_ids
        return [
            PoolTrack(
                track_id=tid,
                artist=self.tracks[tid].artist,
                album=self.tracks[tid].album,
                duration_seconds=self.tracks[tid].duration_seconds,
                preference=self.preference(tid),
            )
            for tid in ids if tid in self.tracks
        ]

    def shuffle(self, pool_id: str, seed: int | None = None, *,
                algorithm: str | None = None, track_ids: list[str] | None = None,
                blind_code: str | None = None) -> ShuffleSession:
        """Snapshot the pool, generate a fresh queue, and make the armed mode active.

        A scored study passes the session's assigned ``algorithm``, its frozen
        ``track_ids``, and the participant's ``blind_code`` explicitly; ordinary
        shuffles use the armed algorithm over the pool as it is now. Either way
        the journal records the real algorithm, version, and seed.
        """
        pool = self.pools[pool_id]
        algorithm = algorithm or self.armed_algorithm
        effective_ids = [
            tid for tid in (track_ids if track_ids is not None else pool.track_ids)
            if tid in self.tracks
        ]
        if seed is None:
            seed = random.randrange(1, 2**31)
        now = time.monotonic()

        # Playback still open on the outgoing queue ends here, so every playback
        # attempt has an end event and stays inside exactly one queue.
        self.end_encounter(reason="queue_replacement", natural_end=False)
        # End any prior session first, recording reached/unreached counts.
        self._end_active_session(cause="replaced")

        request_id = self.journal.record_shuffle_requested(
            pool_id, algorithm, seed,
            pool_track_count=len(effective_ids),
            pool_snapshot_sha256=hashlib.sha256(
                "\n".join(effective_ids).encode("utf-8")).hexdigest(),
        )
        generation = generate_queue(
            self._pool_tracks(pool, effective_ids), self.listening, algorithm, seed, now,
        )
        session_id = "sess_" + uuid.uuid4().hex[:10]
        session = ShuffleSession(
            session_id=session_id,
            pool_id=pool_id,
            algorithm=algorithm,
            queue_generation=generation,
            created_monotonic=now,
        )
        session.queue = [
            QueueEntry(queue_entry_id="qe_" + uuid.uuid4().hex[:8], track_id=tid, index=i)
            for i, tid in enumerate(generation.track_ids)
        ]
        self.active_session = session

        # Record the full generated order plus per-position decision evidence.
        self.journal.record_queue_generated(
            session_id, session.revision,
            {
                "algorithm": algorithm,
                "algorithm_version": generation.algorithm_version,
                "config_fingerprint": generation.config_fingerprint,
                "seed": seed,
                "blind_code": blind_code,
                "full_order": list(generation.track_ids),
                "coverage_floor_satisfied": generation.coverage_floor_satisfied,
                "diversity_relaxations": generation.diversity_relaxations,
                "recent_fallbacks": generation.recent_fallbacks,
                "positions": [
                    {
                        "position": p.position,
                        "track_id": p.track_id,
                        "lane": p.lane,
                        "coverage_open": p.coverage_open,
                        "preference_weight": p.preference_weight,
                        "diversity_relaxed": p.diversity_relaxed,
                        "protection_triggered": p.protection_triggered,
                        "alternatives": list(p.alternatives),
                    }
                    for p in generation.positions
                ],
            },
            cause_event_id=request_id,
        )
        self.journal.record_queue_activated(session_id, session.revision)
        self._save()
        return session

    def _end_active_session(self, cause: str) -> None:
        if not self.active_session:
            return
        session = self.active_session
        reached = sum(1 for e in session.queue if e.reached)
        unreached = len(session.queue) - reached
        if cause == "replaced":
            self.journal.record_queue_replaced(session.session_id, reached, unreached)
        self.active_session = None

    # --- Queue navigation & edits -----------------------------------------

    def current_track_id(self) -> str | None:
        if not self.active_session:
            return None
        idx = self.active_session.current_index
        if idx >= len(self.active_session.queue):
            return None
        return self.active_session.queue[idx].track_id

    def advance(self) -> str | None:
        """Auto-advance after natural completion (called by the player)."""
        return self._move_to(self.current_index_safe() + 1, cause="auto_advance", end_reason="natural_completion")

    def skip(self) -> str | None:
        """User-initiated skip: ends the current encounter as a brief skip and
        advances. Playback under 30s changes neither freshness nor coverage."""
        return self._move_to(self.current_index_safe() + 1, cause="skip", end_reason="brief_skip")

    def previous(self) -> str | None:
        """Jump to the previous track without ending the current as listened."""
        new_index = max(0, self.current_index_safe() - 1)
        return self._move_to(new_index, cause="previous", end_reason="manual_change")

    def current_index_safe(self) -> int:
        if not self.active_session:
            return 0
        return self.active_session.current_index

    def _move_to(self, new_index: int, cause: str, end_reason: str) -> str | None:
        """End the current encounter (if any), move position, and journal it."""
        if not self.active_session:
            return None
        session = self.active_session
        # End the active encounter with the given reason so listening state is
        # finalized before the position moves.
        if self.current_encounter is not None:
            natural = end_reason == "natural_completion"
            self.end_encounter(reason=end_reason, natural_end=natural)
        # Mark skipped-away tracks as reached so queue burial metrics are honest.
        old_index = session.current_index
        if new_index > old_index:
            for i in range(old_index, min(new_index, len(session.queue))):
                session.queue[i].reached = True
        session.current_index = max(0, min(new_index, len(session.queue) - 1))
        self.journal.record_position_changed(
            session.session_id, session.revision, session.current_index, cause,
        )
        self._save()
        return self.current_track_id()

    def go_to(self, index: int, cause: str = "manual") -> str | None:
        if not self.active_session:
            return None
        session = self.active_session
        # Playback open on the track being left ends here; the player has
        # already banked the real stop position whenever it knows it.
        self.end_encounter(reason="manual_change", natural_end=False)
        for i in range(min(index, len(session.queue))):
            session.queue[i].reached = True
        session.current_index = max(0, min(index, len(session.queue) - 1))
        self.journal.record_position_changed(
            session.session_id, session.revision, session.current_index, cause,
        )
        self._save()
        return self.current_track_id()

    def play_next(self, track_id: str) -> None:
        """Insert a duplicate entry right after the current position."""
        session = self.active_session
        if not session:
            return
        session.revision += 1
        entry = QueueEntry(
            queue_entry_id="qe_" + uuid.uuid4().hex[:8],
            track_id=track_id,
            index=session.current_index + 1,
        )
        session.queue.insert(session.current_index + 1, entry)
        for i, e in enumerate(session.queue):
            e.index = i
        self.journal.record_queue_edit(
            session.session_id, session.revision, "play_next", track_id,
            entry.index, True, entry.queue_entry_id,
        )
        self._save()

    def add_to_queue(self, track_id: str) -> None:
        session = self.active_session
        if not session:
            return
        session.revision += 1
        entry = QueueEntry(
            queue_entry_id="qe_" + uuid.uuid4().hex[:8],
            track_id=track_id,
            index=len(session.queue),
        )
        session.queue.append(entry)
        self.journal.record_queue_edit(
            session.session_id, session.revision, "add", track_id,
            entry.index, True, entry.queue_entry_id,
        )
        self._save()

    # --- Playback encounters ----------------------------------------------

    def start_encounter(self, source: str = "queue") -> Encounter | None:
        track_id = self.current_track_id()
        if not track_id or not self.active_session:
            return None
        session = self.active_session
        entry = session.queue[session.current_index]
        # An attempt still open from before (for example after a page reload)
        # ends here, so playback attempts never overlap and each has an end event.
        self.end_encounter(reason="app_exit", natural_end=False)
        encounter = Encounter(
            encounter_id="enc_" + uuid.uuid4().hex[:10],
            track_id=track_id,
            queue_entry_id=entry.queue_entry_id,
            started_monotonic=time.monotonic(),
            started_wall=datetime.now(timezone.utc).isoformat(),
            starting_position_seconds=0.0,
            source=source,
            last_checkpoint_monotonic=time.monotonic(),
            shuffle_session_id=session.session_id,
            queue_revision=session.revision,
        )
        self.current_encounter = encounter
        self.journal.record_encounter_start(
            encounter.encounter_id, track_id, entry.queue_entry_id,
            0.0, source, shuffle_session_id=session.session_id,
            queue_revision=session.revision,
        )
        self.study.on_encounter_started(encounter)
        return encounter

    def checkpoint(self, position_seconds: float, playing: bool, seeked: bool = False) -> list[str]:
        """Accumulate countable time and fire threshold transitions."""
        encounter = self.current_encounter
        if not encounter:
            return []
        track = self.tracks.get(encounter.track_id)
        duration = track.duration_seconds if track else 0.0
        from listening import apply_checkpoint

        encounter, transitions = apply_checkpoint(
            encounter, self.listening, duration, time.monotonic(),
            position_seconds, playing=playing, seeked=seeked,
            margin_seconds=self.study.threshold_margin(),
        )
        self.current_encounter = encounter
        self.journal.record_playback_checkpoint(
            encounter.encounter_id, encounter.track_id,
            position_seconds, encounter.countable_seconds,
            shuffle_session_id=encounter.shuffle_session_id,
            queue_revision=encounter.queue_revision,
        )
        for t in transitions:
            self.journal.record_playback_transition(
                encounter.encounter_id, encounter.track_id, t,
                shuffle_session_id=encounter.shuffle_session_id,
                queue_revision=encounter.queue_revision,
            )
        if transitions:  # meaningful_exposure / listened change the durable state
            self._save()
        return transitions

    def record_state_change(self, kind: str, detail: dict | None = None) -> None:
        if not self.current_encounter:
            return
        self.journal.record_playback_state(
            self.current_encounter.encounter_id,
            self.current_encounter.track_id,
            kind, detail,
            shuffle_session_id=self.current_encounter.shuffle_session_id,
            queue_revision=self.current_encounter.queue_revision,
        )

    def end_encounter(self, reason: str, natural_end: bool, final_position: float | None = None) -> None:
        encounter = self.current_encounter
        if not encounter:
            return
        track = self.tracks.get(encounter.track_id)
        duration = track.duration_seconds if track else 0.0
        encounter, transitions = end_encounter(
            encounter, self.listening, duration, time.monotonic(),
            reason, natural_end, final_position_seconds=final_position,
            margin_seconds=self.study.threshold_margin(),
        )
        self.current_encounter = None
        self.journal.record_encounter_end(
            encounter.encounter_id, encounter.track_id, reason,
            encounter.countable_seconds, natural_end,
            shuffle_session_id=encounter.shuffle_session_id,
            queue_revision=encounter.queue_revision,
        )
        for t in transitions:
            self.journal.record_playback_transition(
                encounter.encounter_id, encounter.track_id, t,
                shuffle_session_id=encounter.shuffle_session_id,
                queue_revision=encounter.queue_revision,
            )
        self._save()  # listening state always changes on encounter end

    # --- Read-only views for the UI ---------------------------------------

    def public_journal_events(self, limit: int = 200) -> list[dict]:
        """Participant-safe journal view.

        The raw payload text is dropped, and a payload that would name a
        blinded scored session's algorithm (or carry its seed and decision
        diagnostics) is withheld on the server until that session is revealed.
        """
        blinded = self.study.blinded_session_ids()
        events = self.journal.all_events()[-limit:]
        for event in events:
            event.pop("payload_text", None)
            if (event.get("scored_session_id") in blinded
                    and event["event_type"] in WITHHELD_USAGE_TYPES):
                event["payload"] = {"withheld": WITHHELD_NOTE}
        return events

    def queue_view(self) -> list[dict]:
        if not self.active_session:
            return []
        session = self.active_session
        view = []
        for entry in session.queue:
            track = self.tracks.get(entry.track_id)
            state = self.listening.get(entry.track_id)
            # Freshness summary so the UI can show whether the algorithm is
            # surfacing unheard / long-unheard tracks vs. recently played.
            if state.is_listened:
                freshness = "listened"
            elif state.last_listen_wall is not None:
                freshness = "heard"
            elif state.accumulated_exposure_seconds > 0:
                freshness = "exposed"
            else:
                freshness = "unheard"
            view.append({
                "queue_entry_id": entry.queue_entry_id,
                "track_id": entry.track_id,
                "index": entry.index,
                "title": track.title if track else "?",
                "artist": track.artist if track else "",
                "duration": track.duration_seconds if track else 0,
                "current": entry.index == session.current_index,
                "reached": entry.reached,
                "preference": self.preference(entry.track_id),
                "freshness": freshness,
                "coverage_open": state.coverage_open,
                "last_listen_wall": state.last_listen_wall,
                "exposure_seconds": round(state.accumulated_exposure_seconds, 0),
            })
        return view

    def now_playing(self) -> dict | None:
        track_id = self.current_track_id()
        if not track_id:
            return None
        track = self.tracks[track_id]
        session = self.active_session
        # A queue generated for a scored session shows only the participant's
        # blind code until that session's block is revealed.
        blind_code = (self.study.blind_code_for_shuffle(session.session_id)
                      if session else None)
        return {
            "track_id": track_id,
            "title": track.title,
            "artist": track.artist,
            "album": track.album,
            "duration": track.duration_seconds,
            "preference": self.preference(track_id),
            "active_algorithm": blind_code or (
                ALGORITHMS[session.algorithm]["label"] if session else None),
            "armed_algorithm": ("Assigned by study" if self.study.has_active_session()
                                else self.armed_label()),
            "session_id": session.session_id if session else None,
            "scored_session_active": self.study.has_active_session(),
        }

    def history_view(self, limit: int = 100) -> list[dict]:
        rows = []
        for tid, state in self.listening.by_track.items():
            if not state.is_listened and state.accumulated_exposure_seconds == 0:
                continue
            track = self.tracks.get(tid)
            rows.append({
                "track_id": tid,
                "title": track.title if track else "?",
                "artist": track.artist if track else "",
                "is_listened": state.is_listened,
                "last_listen_wall": state.last_listen_wall,
                "accumulated_exposure": round(state.accumulated_exposure_seconds, 1),
                "coverage_open": state.coverage_open,
            })
        rows.sort(key=lambda r: r["last_listen_wall"] or "", reverse=True)
        return rows[:limit]
