"""Independent replay of a scored session's raw playback evidence (tickets 13, 16).

The live listening state machine (``listening.py``) records which threshold
transitions it fired. This module re-derives those transitions from nothing but
the exported events: each encounter's journaled cumulative countable time, the
track's exposure baseline at its first encounter in the session, and the track
duration. It is a second implementation of the same contract rules, written
from the event stream rather than shared with the state machine, so agreement
between the two is real evidence and disagreement is a bookkeeping failure.

Everything here is pure: no state, no clock, no files.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from journal import row_hash
from listening import (
    EXPOSURE_TOLERANCE_SECONDS, LISTEN_MIN_SECONDS, MEANINGFUL_EXPOSURE_SECONDS,
    listened_threshold, reaches_threshold,
)

PLAYBACK_EVENT_TYPES = (
    "playback_started", "playback_checkpoint", "playback_state",
    "playback_transition", "playback_ended",
)
# Events that carry listening time, after which a track's baseline is due.
HEARD_EVENT_TYPES = ("playback_checkpoint", "playback_ended", "playback_transition")
# --- Numeric policy ---------------------------------------------------------
# How a session's threshold transitions are compared when replayed. The
# comparison changed once: the first build compared strictly, the present one
# reads a summed time within EXPOSURE_TOLERANCE_SECONDS of a threshold as
# reached. Each session names the policy its player wrote under in its
# hash-chained session_started record, so the evidence is read by the rule it
# was written under and never reinterpreted by a later build. A session that
# predates the marker was written by the strict player, so the absence of the
# marker means the strict policy. A marker this build does not know is
# unsupported, never guessed.


@dataclass(frozen=True)
class NumericPolicy:
    name: str
    margin_seconds: float


STRICT_NUMERIC_POLICY = NumericPolicy("strict-thresholds/1", 0.0)
TOLERANT_NUMERIC_POLICY = NumericPolicy("tolerant-thresholds/1", EXPOSURE_TOLERANCE_SECONDS)
NUMERIC_POLICIES = {p.name: p for p in (STRICT_NUMERIC_POLICY, TOLERANT_NUMERIC_POLICY)}
# The policy the player writes new sessions under.
CURRENT_NUMERIC_POLICY = TOLERANT_NUMERIC_POLICY.name
NUMERIC_POLICY_KEY = "numeric_policy"


def session_numeric_policy(started_payload: dict[str, Any] | None) -> NumericPolicy | None:
    """The policy a session's ``session_started`` payload names, or ``None``
    when it names one this build does not know."""
    if not isinstance(started_payload, dict):
        return None
    name = started_payload.get(NUMERIC_POLICY_KEY)
    if name is None:
        return STRICT_NUMERIC_POLICY
    return NUMERIC_POLICIES.get(name) if isinstance(name, str) else None


# Usage-journal payloads that name the assigned algorithm or carry the seed and
# per-position diagnostics from which it could be reconstructed.
WITHHELD_USAGE_TYPES = ("shuffle_requested", "queue_generated", "algorithm_armed")


def _payload(event: dict[str, Any]) -> dict[str, Any]:
    payload = event.get("payload")
    return payload if isinstance(payload, dict) else {}


def summarize(usage_events: list[dict[str, Any]]) -> dict[str, Any]:
    """Behavioral counts for one session, from its linked usage-journal events."""
    starts = [e for e in usage_events if e["event_type"] == "playback_started"]
    ends = {
        e["playback_encounter_id"]: _payload(e)
        for e in usage_events if e["event_type"] == "playback_ended"
    }
    last_checkpoint: dict[str, float] = {}
    for event in usage_events:
        if event["event_type"] == "playback_checkpoint":
            last_checkpoint[event["playback_encounter_id"]] = float(
                _payload(event).get("countable_seconds", 0.0))

    brief_skips = 0
    end_reasons: dict[str, int] = {}
    countable = 0.0
    for payload in ends.values():
        seconds = float(payload.get("countable_seconds", 0.0))
        countable += seconds
        if seconds < MEANINGFUL_EXPOSURE_SECONDS and not payload.get("natural_end"):
            brief_skips += 1
        reason = str(payload.get("reason"))
        end_reasons[reason] = end_reasons.get(reason, 0) + 1
    unterminated = 0
    for event in starts:
        encounter_id = event["playback_encounter_id"]
        if encounter_id not in ends:
            unterminated += 1
            countable += last_checkpoint.get(encounter_id, 0.0)

    meaningful = 0
    listened: list[str] = []
    for event in usage_events:
        if event["event_type"] != "playback_transition":
            continue
        transition = _payload(event).get("transition")
        if transition == "meaningful_exposure":
            meaningful += 1
        elif transition == "listened" and event.get("track_id") not in listened:
            listened.append(event.get("track_id"))

    return {
        "encounters": len(starts),
        "ended_encounters": len(ends),
        "unterminated_encounters": unterminated,
        "brief_skips": brief_skips,
        "meaningful_exposures": meaningful,
        "qualifying_track_ids": listened,
        "qualifying_listened": len(listened),
        "countable_seconds": round(countable, 3),
        "reshuffles": max(0, sum(
            1 for e in usage_events if e["event_type"] == "shuffle_requested") - 1),
        "queue_edits": sum(1 for e in usage_events if e["event_type"] == "queue_edit"),
        "manual_selections": sum(
            1 for e in usage_events
            if e["event_type"] == "queue_position_changed"
            and _payload(e).get("cause") == "manual"),
        "end_reasons": end_reasons,
        "usage_events": len(usage_events),
    }


def replay_transitions(
    usage_events: list[dict[str, Any]], baselines: dict[str, dict[str, Any]],
    policy: NumericPolicy,
) -> dict[str, Any]:
    """Re-derive every threshold transition from raw events and compare.

    ``baselines`` maps track_id to the track's listening state at its first
    encounter in the session (``accumulated_exposure_seconds``,
    ``duration_seconds``). ``policy`` is the session's numeric policy: the
    thresholds are compared with its margin, so every caller names the policy
    the session was recorded under. Returns the expected and recorded
    transition sets, the differences between them, and the exposure
    reconstructed per track.
    """
    exposure: dict[str, float] = {}
    encounters: dict[str, dict[str, Any]] = {}
    expected: set[tuple[str, str, str]] = set()
    unverifiable_tracks: set[str] = set()

    def fire(encounter: dict[str, Any], transition: str) -> None:
        """Fire a transition once per encounter, as the live machine does: it
        guards ``became_meaningful`` / ``became_listened`` on the encounter."""
        if transition in encounter["fired"]:
            return
        encounter["fired"].add(transition)
        expected.add((encounter["id"], encounter["track_id"], transition))

    def advance(encounter: dict[str, Any], cumulative: float) -> None:
        track_id = encounter["track_id"]
        if track_id in unverifiable_tracks:
            encounter["cumulative"] = cumulative
            return
        # The live machine banks the same difference of the same journaled
        # cumulative counters (listening.apply_checkpoint), so the two sums
        # are bit-for-bit equal.
        exposure[track_id] += max(0.0, cumulative - encounter["cumulative"])
        encounter["cumulative"] = cumulative
        # Meaningful exposure: at least 30s of countable playback in this encounter.
        # Both thresholds are compared under the session's recorded policy: the
        # player's rounding margin for sessions written under it, strictly for
        # sessions the strict player wrote.
        if reaches_threshold(cumulative, MEANINGFUL_EXPOSURE_SECONDS, policy.margin_seconds):
            fire(encounter, "meaningful_exposure")
        # Listened: accumulated exposure reaches half the duration (30s min, 4min max).
        duration = encounter["duration_seconds"]
        if (duration is not None and duration >= LISTEN_MIN_SECONDS
                and reaches_threshold(exposure[track_id], listened_threshold(duration),
                                      policy.margin_seconds)):
            # Only a qualifying listen resets the cycle's exposure. Time heard
            # after it stays accumulated and can qualify a later encounter.
            if "listened" not in encounter["fired"]:
                fire(encounter, "listened")
                exposure[track_id] = 0.0

    for event in usage_events:
        kind = event["event_type"]
        encounter_id = event.get("playback_encounter_id")
        if kind == "playback_started":
            track_id = event.get("track_id")
            baseline = baselines.get(track_id)
            if baseline is None or baseline.get("duration_seconds") is None:
                unverifiable_tracks.add(track_id)
            elif track_id not in exposure:
                exposure[track_id] = float(baseline.get("accumulated_exposure_seconds", 0.0))
            encounters[encounter_id] = {
                "id": encounter_id, "track_id": track_id, "cumulative": 0.0,
                "fired": set(), "ended": False,
                "duration_seconds": baseline.get("duration_seconds") if baseline else None,
            }
        elif kind == "playback_checkpoint" and encounter_id in encounters:
            advance(encounters[encounter_id],
                    float(_payload(event).get("countable_seconds", 0.0)))
        elif kind == "playback_ended" and encounter_id in encounters:
            payload = _payload(event)
            cumulative = float(payload.get("countable_seconds", 0.0))
            # The live machine judges thresholds when an encounter ends only
            # if audio was delivered since its last checkpoint, which is exactly
            # when the cumulative countable time moved.
            if cumulative != encounters[encounter_id]["cumulative"]:
                advance(encounters[encounter_id], cumulative)
            encounters[encounter_id]["ended"] = True
            # A track shorter than 30s qualifies when heard to its natural end.
            duration = encounters[encounter_id]["duration_seconds"]
            if (duration is not None and duration < LISTEN_MIN_SECONDS
                    and payload.get("natural_end")
                    and payload.get("reason") == "natural_completion"):
                fire(encounters[encounter_id], "listened")
                # The live machine's qualifying listen resets the cycle.
                exposure[encounters[encounter_id]["track_id"]] = 0.0

    recorded: set[tuple[str, str, str]] = set()
    orphan_recorded: set[tuple[str, str, str]] = set()
    for event in usage_events:
        if event["event_type"] != "playback_transition":
            continue
        item = (event.get("playback_encounter_id"), event.get("track_id"),
                str(_payload(event).get("transition")))
        if item[0] in encounters:
            recorded.add(item)
        else:
            orphan_recorded.add(item)

    return {
        "expected": expected,
        "recorded": recorded,
        "missing": sorted(expected - recorded),
        "extra": sorted(recorded - expected),
        "orphan_recorded": sorted(orphan_recorded),
        "agrees": expected == recorded and not orphan_recorded,
        "unverifiable_tracks": sorted(unverifiable_tracks),
        "unterminated": sorted(e["id"] for e in encounters.values() if not e["ended"]),
        # Exposure reconstructed per track, for comparison with the live state.
        "exposure": dict(exposure),
    }


def evidence_problems(
    usage_events: list[dict[str, Any]], anchors: dict[int, dict[str, Any]],
    baselines: dict[str, dict[str, Any]],
) -> list[str]:
    """Required study evidence a session's journal events must have (ticket 13).

    Every journal event needs exactly one anchor whose recorded hash equals the
    event as stored now. Every track that was heard (a checkpoint, an end or a
    transition) needs its baseline recorded before the first such event: the
    baseline is the listening state when the session first reached the track,
    so a missing baseline cannot be repaired by a later write, and one written
    afterwards describes a different state.

    ``anchors`` maps a usage sequence number to the stored anchor payload plus
    the anchor's own ``anchor_sequence_number`` in the study chain.
    ``baselines`` maps a track id to its baseline payload plus
    ``study_sequence_number``.
    Returns stable category names; a contiguous journal sequence alone never
    satisfies them.
    """
    problems: list[str] = []

    def add(problem: str) -> None:
        if problem not in problems:
            problems.append(problem)

    sequences: set[int] = set()
    first_heard: dict[str, int] = {}  # track -> anchor of its first timed event
    for event in usage_events:
        sequence = event["sequence_number"]
        sequences.add(sequence)
        anchor = anchors.get(sequence)
        if anchor is None:
            add("usage_event_unanchored")
        elif anchor.get("usage_event_sha256") != row_hash(event):
            add("anchor_hash_mismatch")
        if event["event_type"] in HEARD_EVENT_TYPES and anchor is not None:
            first_heard.setdefault(event.get("track_id"), int(anchor["anchor_sequence_number"]))
    for sequence in anchors:
        if sequence not in sequences:
            add("anchor_without_usage_event")
    for track_id, heard_at in first_heard.items():
        baseline = baselines.get(track_id)
        if baseline is None or baseline.get("duration_seconds") is None:
            add("track_baseline_missing")
        elif int(baseline["study_sequence_number"]) > heard_at:
            add("track_baseline_late")
    return problems
