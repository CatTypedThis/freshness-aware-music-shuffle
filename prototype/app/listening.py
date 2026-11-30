"""Listening state machine: countable playback, exposure, listened, coverage.

Implements the listening semantics from the shuffle contract (ticket 05) and
the playback-event contract (ticket 13). Pure functions over immutable state
so the journal can replay every transition deterministically.

Glossary anchors (CONTEXT.md):
  - playback encounter: one continuous attempt to hear a track
  - countable playback time: delivered audio while not paused/seeking/buffering
    or known-muted; measures delivery, not attention
  - meaningful exposure: >=30s countable playback in an encounter not yet listened
  - listened: accumulated meaningful exposure >= half duration, 30s min, 4min max
  - coverage claim: every pool track retains one until it becomes listened
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Contract thresholds (ticket 05 + glossary).
MEANINGFUL_EXPOSURE_SECONDS = 30.0
LISTEN_MIN_SECONDS = 30.0
LISTEN_MAX_SECONDS = 240.0
# After a full listen, exclude from positions 1-30 until either pass.
HARD_RECENCY_DAYS = 7
HARD_RECENCY_QUALIFYING_LISTENS = 30
# A meaningful exposure applies half the soft recency penalty.
MEANINGFUL_EXPOSURE_RECENCY_FRACTION = 0.5


@dataclass(frozen=True)
class TrackListeningState:
    """Per-track accumulated listening state, derived from the journal."""

    track_id: str
    last_listen_monotonic: float | None = None  # app-run monotonic clock of last full listen
    last_listen_wall: str | None = None  # ISO wall-clock of last full listen
    listens_ago: int | None = None  # qualifying listens since last full listen
    last_exposure_monotonic: float | None = None
    accumulated_exposure_seconds: float = 0.0  # within current coverage cycle
    coverage_open: bool = True
    is_listened: bool = False

    def to_dict(self) -> dict:
        return {
            "track_id": self.track_id,
            "last_listen_monotonic": self.last_listen_monotonic,
            "last_listen_wall": self.last_listen_wall,
            "listens_ago": self.listens_ago,
            "last_exposure_monotonic": self.last_exposure_monotonic,
            "accumulated_exposure_seconds": self.accumulated_exposure_seconds,
            "coverage_open": self.coverage_open,
            "is_listened": self.is_listened,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "TrackListeningState":
        return cls(
            track_id=d["track_id"],
            last_listen_monotonic=d.get("last_listen_monotonic"),
            last_listen_wall=d.get("last_listen_wall"),
            listens_ago=d.get("listens_ago"),
            last_exposure_monotonic=d.get("last_exposure_monotonic"),
            accumulated_exposure_seconds=d.get("accumulated_exposure_seconds", 0.0),
            coverage_open=d.get("coverage_open", True),
            is_listened=d.get("is_listened", False),
        )


@dataclass
class Encounter:
    """One continuous playback attempt. Live accumulators mutate in place; the
    identity fields (encounter_id, track_id, queue_entry_id, started_*) are set
    once at creation and never reassigned."""

    encounter_id: str
    track_id: str
    queue_entry_id: str
    started_monotonic: float
    started_wall: str
    starting_position_seconds: float
    source: str  # queue | manual | replay | repeat
    # Stable queue identity at the moment the attempt began, so every event of
    # the encounter can name both its shuffle session and queue revision.
    shuffle_session_id: str | None = None
    queue_revision: int | None = None
    # Live accumulators (the only mutable fields):
    countable_seconds: float = 0.0
    last_checkpoint_monotonic: float = 0.0
    last_position_seconds: float = 0.0
    paused: bool = False
    ended: bool = False
    end_reason: str | None = None
    became_meaningful: bool = False
    became_listened: bool = False


@dataclass
class LibraryListening:
    """All per-track listening state, keyed by track_id."""

    by_track: dict[str, TrackListeningState] = field(default_factory=dict)
    total_qualifying_listens: int = 0
    monotonic_origin: float = 0.0  # app-run start, for elapsed-day math

    def get(self, track_id: str) -> TrackListeningState:
        return self.by_track.get(
            track_id,
            TrackListeningState(track_id=track_id),
        )

    def set(self, state: TrackListeningState) -> None:
        self.by_track[state.track_id] = state

    def to_dict(self) -> dict:
        return {
            "by_track": {tid: s.to_dict() for tid, s in self.by_track.items()},
            "total_qualifying_listens": self.total_qualifying_listens,
            "monotonic_origin": self.monotonic_origin,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "LibraryListening":
        ll = cls()
        ll.total_qualifying_listens = d.get("total_qualifying_listens", 0)
        ll.monotonic_origin = d.get("monotonic_origin", 0.0)
        for tid, sd in d.get("by_track", {}).items():
            ll.by_track[tid] = TrackListeningState.from_dict(sd)
        return ll


def listened_threshold(duration_seconds: float) -> float:
    """Seconds of accumulated exposure required to mark a track listened."""
    half = duration_seconds / 2.0
    return max(LISTEN_MIN_SECONDS, min(LISTEN_MAX_SECONDS, half))


# Exposure and countable time are floating-point sums of playback positions,
# so a listener who heard exactly the threshold can land a few ulps below it
# (22.499999999999993 + 25.0 against 47.5). Rounding is about 1e-14 per banked
# interval at exposures up to 240s, and nothing this short is audible, so both
# thresholds are read as reached inside this margin. The player always uses
# this margin. Replay applies the margin of the session's recorded numeric
# policy (study_replay.py), so that evidence the player wrote under the older
# strict comparison is still read as it was written.
EXPOSURE_TOLERANCE_SECONDS = 1e-9


def reaches_threshold(seconds: float, threshold: float,
                      margin_seconds: float = EXPOSURE_TOLERANCE_SECONDS) -> bool:
    """Whether a summed listening time meets a contract threshold."""
    return seconds >= threshold - margin_seconds


def apply_checkpoint(
    encounter: Encounter,
    state: LibraryListening,
    track_duration: float,
    now_monotonic: float,
    position_seconds: float,
    *,
    playing: bool,
    seeked: bool = False,
    margin_seconds: float = EXPOSURE_TOLERANCE_SECONDS,
) -> tuple[Encounter, list[str]]:
    """Accumulate countable time for the interval since the last checkpoint.

    Countable playback time measures delivered audio: it accrues from forward
    playback position while not paused, seeking, buffering, or known-muted. The
    frontend reports a seek via ``seeked=True`` so the position jump is excluded
    from countable time (glossary: "seeking contributes no audible time").

    Returns the updated encounter and a list of transition names that fired
    (``meaningful_exposure`` / ``listened``) so the caller can journal them.
    """
    transitions: list[str] = []
    if encounter.ended:
        return encounter, transitions

    # Countable interval = forward audio delivered since the last checkpoint.
    # The frontend reports a seek explicitly via the `seeked` flag: when set,
    # the position jump was a user seek, not continuous playback, and the
    # glossary rule "seeking contributes no audible time" applies — bank zero
    # for that interval but still advance the position cursor.
    position_delta = max(0.0, position_seconds - encounter.last_position_seconds)
    is_seek = seeked
    countable_interval = 0.0 if is_seek else position_delta
    if countable_interval > 0 and playing and not encounter.paused:
        # Exposure is banked as the change of the cumulative countable time,
        # not as the interval itself. The journal records only the cumulative
        # counter, so replay (study_replay.py) re-derives exposure from
        # differences of those counters; summing intervals and summing
        # counter differences round differently in the last bits, which put
        # the two just on opposite sides of a threshold (22.5 vs
        # 22.499999999999993). The same operation on the same journaled
        # values makes live and replay bit-for-bit equal.
        countable_before = encounter.countable_seconds
        encounter.countable_seconds += countable_interval
        banked = encounter.countable_seconds - countable_before
        track_state = state.get(encounter.track_id)
        state.set(
            TrackListeningState(
                track_id=track_state.track_id,
                last_listen_monotonic=track_state.last_listen_monotonic,
                last_listen_wall=track_state.last_listen_wall,
                listens_ago=track_state.listens_ago,
                last_exposure_monotonic=track_state.last_exposure_monotonic,
                accumulated_exposure_seconds=track_state.accumulated_exposure_seconds + banked,
                coverage_open=track_state.coverage_open,
                is_listened=track_state.is_listened,
            )
        )
    encounter.last_checkpoint_monotonic = now_monotonic
    encounter.last_position_seconds = position_seconds

    # Meaningful exposure: >=30s countable in this encounter, not yet listened.
    track_state = state.get(encounter.track_id)
    if (
        not encounter.became_meaningful
        and reaches_threshold(encounter.countable_seconds, MEANINGFUL_EXPOSURE_SECONDS, margin_seconds)
    ):
        encounter.became_meaningful = True
        transitions.append("meaningful_exposure")
        state.set(
            TrackListeningState(
                track_id=track_state.track_id,
                last_listen_monotonic=track_state.last_listen_monotonic,
                last_listen_wall=track_state.last_listen_wall,
                listens_ago=track_state.listens_ago,
                last_exposure_monotonic=now_monotonic,
                accumulated_exposure_seconds=track_state.accumulated_exposure_seconds,
                coverage_open=track_state.coverage_open,
                is_listened=track_state.is_listened,
            )
        )

    # Listened: accumulated exposure this cycle reaches the threshold.
    # Tracks shorter than 30s qualify at natural end (handled in end_encounter).
    threshold = listened_threshold(track_duration)
    track_state = state.get(encounter.track_id)
    if (
        not encounter.became_listened
        and track_duration >= LISTEN_MIN_SECONDS
        and reaches_threshold(track_state.accumulated_exposure_seconds, threshold, margin_seconds)
    ):
        encounter.became_listened = True
        transitions.append("listened")
        _mark_listened(state, encounter.track_id, now_monotonic)

    return encounter, transitions


def _mark_listened(state: LibraryListening, track_id: str, now_monotonic: float) -> None:
    """Satisfy this track's coverage claim and refresh recency."""
    from datetime import datetime, timezone

    track_state = state.get(track_id)
    state.set(
        TrackListeningState(
            track_id=track_id,
            last_listen_monotonic=now_monotonic,
            last_listen_wall=datetime.now(timezone.utc).isoformat(),
            listens_ago=0,
            last_exposure_monotonic=track_state.last_exposure_monotonic,
            accumulated_exposure_seconds=0.0,  # cycle resets on a full listen
            coverage_open=False,
            is_listened=True,
        )
    )
    # Other tracks' listens_ago advances by one.
    for tid, ts in list(state.by_track.items()):
        if tid == track_id or ts.listens_ago is None:
            continue
        state.set(TrackListeningState(**{**ts.__dict__, "listens_ago": ts.listens_ago + 1}))
    state.total_qualifying_listens += 1


def end_encounter(
    encounter: Encounter,
    state: LibraryListening,
    track_duration: float,
    now_monotonic: float,
    reason: str,
    reached_natural_end: bool,
    final_position_seconds: float | None = None,
    margin_seconds: float = EXPOSURE_TOLERANCE_SECONDS,
) -> tuple[Encounter, list[str]]:
    """Finalize an encounter, banking the final partial interval exactly.

    The final position (where playback actually stopped) is threaded in so the
    interval between the last checkpoint and the real stop point is counted —
    not lost. Without this, a listen that ends before the next 15s checkpoint
    would record zero countable time for its final segment.
    """
    transitions: list[str] = []
    # Bank the final interval up to the real stop position. Thresholds are
    # evaluated only when audio was delivered since the last checkpoint: an
    # end at or behind that checkpoint banks nothing, fires nothing, and the
    # end event records no position for replay to tell otherwise.
    stop_pos = final_position_seconds if final_position_seconds is not None else encounter.last_position_seconds
    if stop_pos > encounter.last_position_seconds:
        encounter, final_transitions = apply_checkpoint(
            encounter, state, track_duration, now_monotonic,
            position_seconds=stop_pos, playing=True, margin_seconds=margin_seconds,
        )
        transitions.extend(final_transitions)

    # Short track heard to its natural end qualifies as listened (glossary).
    if (
        not encounter.became_listened
        and track_duration < LISTEN_MIN_SECONDS
        and reached_natural_end
        and reason == "natural_completion"
    ):
        encounter.became_listened = True
        transitions.append("listened")
        _mark_listened(state, encounter.track_id, now_monotonic)

    encounter.ended = True
    encounter.end_reason = reason
    return encounter, transitions


def is_hard_recent(state: TrackListeningState, now_monotonic: float, library: LibraryListening) -> bool:
    """Exclude from positions 1-30: <7 days OR <30 qualifying listens since last listen."""
    if state.last_listen_monotonic is None or state.listens_ago is None:
        return False
    days_elapsed = (now_monotonic - state.last_listen_monotonic) / 86400.0
    return days_elapsed < HARD_RECENCY_DAYS or state.listens_ago < HARD_RECENCY_QUALIFYING_LISTENS


def soft_recency_penalty(state: TrackListeningState, now_monotonic: float) -> float:
    """Fading penalty for positions 31-70 after a full listen; 0 = no penalty."""
    if state.last_listen_monotonic is None or state.listens_ago is None:
        return 0.0
    days_elapsed = (now_monotonic - state.last_listen_monotonic) / 86400.0
    # Linear fade from full penalty at day 0 to none at day 7.
    return max(0.0, 1.0 - days_elapsed / HARD_RECENCY_DAYS)
