"""The preregistered listening protocol (ticket 06) as constants and pure functions.

Nothing here touches state, files, or the clock. The harness, the export, and
the independent verifier all read the protocol from this one module, and
``protocol_fingerprint`` is pinned into every study at preregistration so a
later change to any rule below can never silently reinterpret older evidence.
"""

from __future__ import annotations

import hashlib
import json
import random

PROTOCOL_ID = "scored-crossover"
PROTOCOL_VERSION = 1

# The three queue behaviors compared (ticket 16). The baseline is the strongest
# practical baseline available in the prototype: oldest-first is a diagnostic
# extreme rather than a baseline, and Candidate A is a candidate, not a baseline.
CANDIDATE_ARM = "candidate_b"
BASELINE_ARM = "weights_only"
UNIFORM_ARM = "fresh_uniform"
ARMS = (CANDIDATE_ARM, BASELINE_ARM, UNIFORM_ARM)
_ARM_ROLES = (
    (CANDIDATE_ARM, "candidate"), (BASELINE_ARM, "baseline"), (UNIFORM_ARM, "uniform"),
)

MAIN_BLOCKS = 6
SESSIONS_PER_BLOCK = len(ARMS)
# Preregistered extension: six more sessions, two per arm, in two balanced blocks.
EXTENSION_BLOCKS = 2

# Validity rule: a session must last at least 45 minutes OR reach 10 qualifying
# listened tracks.
MIN_MINUTES = 45
MIN_QUALIFYING_LISTENED = 10

RATING_SCALE = {"min": 1, "max": 7}
FAVORITE_BALANCE_SCALE = {"min": -3, "max": 3, "neutral": 0}
# (key, low anchor, high anchor). Anchors are protocol content: they fix what a
# number means for later analysis.
RATINGS = (
    ("felt_fresh", "not at all fresh", "extremely fresh"),
    ("pleasantly_surprising", "not at all surprising", "extremely surprising"),
    ("too_predictable", "not at all predictable", "entirely predictable"),
    ("overall_enjoyment", "did not enjoy at all", "enjoyed extremely"),
    ("would_keep_listening", "would stop immediately", "would keep listening indefinitely"),
)
FAVORITE_BALANCE_ANCHORS = ("far too few favorites", "far too many favorites")

INTERRUPTION_KINDS = ("unavoidable_interruption", "technical_failure", "other")
# Kinds that can invalidate a session, so the listener must explicitly exclude
# the session or keep it before it can be rated.
INVALIDATING_INTERRUPTIONS = ("unavoidable_interruption", "technical_failure")
EXCLUSION_REASONS = ("technical_failure", "unavoidable_interruption", "other")
OUTPUT_CATEGORIES = ("headphones", "speakers", "bluetooth", "other")

MAX_NOTE_CHARS = 2000
MAX_CONTEXT_CHARS = 200


def definition() -> dict:
    """The public, participant-safe meaning of the protocol."""
    return {
        "protocol_id": PROTOCOL_ID,
        "protocol_version": PROTOCOL_VERSION,
        "arms": [{"id": arm, "role": role} for arm, role in _ARM_ROLES],
        "main_blocks": MAIN_BLOCKS,
        "sessions_per_block": SESSIONS_PER_BLOCK,
        "extension_blocks": EXTENSION_BLOCKS,
        "design": "randomized balanced blocks; each block contains each arm exactly once in random order",
        "validity": {
            "min_minutes": MIN_MINUTES,
            "min_qualifying_listened": MIN_QUALIFYING_LISTENED,
            "rule": "duration_minutes >= min_minutes OR qualifying_listened >= min_qualifying_listened",
        },
        "ratings": [
            {"key": key, "min": RATING_SCALE["min"], "max": RATING_SCALE["max"],
             "low_anchor": low, "high_anchor": high}
            for key, low, high in RATINGS
        ],
        "favorite_balance": {
            "min": FAVORITE_BALANCE_SCALE["min"], "max": FAVORITE_BALANCE_SCALE["max"],
            "neutral": FAVORITE_BALANCE_SCALE["neutral"],
            "low_anchor": FAVORITE_BALANCE_ANCHORS[0], "high_anchor": FAVORITE_BALANCE_ANCHORS[1],
        },
        "repeated_too_soon": "yes/no with an optional implicated track heard in the session",
        "note": "optional free text",
        "block_choice": "label-hidden choice of the session whose queue behavior is preferred for everyday use",
        "reveal": "per block, only after every slot has a rated valid session and the block choice is submitted",
        "exclusion": "declared before reveal; an excluded or invalid session is replaced in the same slot",
        "interruption_kinds": list(INTERRUPTION_KINDS),
        "invalidating_interruptions": list(INVALIDATING_INTERRUPTIONS),
        "exclusion_reasons": list(EXCLUSION_REASONS),
        "output_categories": list(OUTPUT_CATEGORIES),
    }


def public_definition() -> dict:
    """The protocol as a participant may see it during a blinded study.

    Identical to :func:`definition` except that it names no arm and lists the
    arm roles unordered, so no participant-facing response has to be filtered
    afterwards to stay label-hidden.
    """
    public = definition()
    public.pop("arms")
    public["arm_count"] = len(ARMS)
    public["arm_roles"] = sorted({role for _, role in _ARM_ROLES})
    return public


def protocol_fingerprint() -> str:
    raw = json.dumps(definition(), sort_keys=True, separators=(",", ":"))
    return "pf_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def generate_schedule(seed: int, first_block: int = 1, blocks: int = MAIN_BLOCKS) -> list[dict]:
    """Balanced randomized blocks: each block is a random permutation of the arms.

    Pure in (seed, first_block, blocks), so the authoritative schedule can be
    regenerated for audit from the recorded seed alone.
    """
    rng = random.Random(seed)
    schedule: list[dict] = []
    for block in range(first_block, first_block + blocks):
        order = list(ARMS)
        rng.shuffle(order)
        for position, algorithm in enumerate(order, start=1):
            schedule.append({
                "slot_id": f"b{block:02d}s{position}",
                "block": block,
                "position": position,
                "algorithm": algorithm,
            })
    return schedule


def assess_validity(duration_seconds: float, qualifying_listened: int) -> dict:
    """The validity rule exactly as specified: 45 minutes OR 10 qualifying listens."""
    meets_duration = duration_seconds >= MIN_MINUTES * 60
    meets_listens = qualifying_listened >= MIN_QUALIFYING_LISTENED
    if meets_duration and meets_listens:
        basis = "both"
    elif meets_duration:
        basis = "duration"
    elif meets_listens:
        basis = "qualifying_listens"
    else:
        basis = None
    return {
        "duration_seconds": round(float(duration_seconds), 3),
        "qualifying_listened": int(qualifying_listened),
        "min_minutes": MIN_MINUTES,
        "min_qualifying_listened": MIN_QUALIFYING_LISTENED,
        "meets_duration": meets_duration,
        "meets_listens": meets_listens,
        "meets_rule": basis is not None,
        "basis": basis,
    }


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_answers(answers: dict) -> list[str]:
    """Return the problems with a questionnaire submission (empty when valid).

    Every rating is required; the implicated track and the note are optional.
    """
    if not isinstance(answers, dict):
        return ["answers must be an object"]
    problems: list[str] = []
    for key, _low, _high in RATINGS:
        value = answers.get(key)
        if not _is_int(value) or not RATING_SCALE["min"] <= value <= RATING_SCALE["max"]:
            problems.append(f"{key} must be a whole number from {RATING_SCALE['min']} to {RATING_SCALE['max']}")
    balance = answers.get("favorite_balance")
    if not _is_int(balance) or not FAVORITE_BALANCE_SCALE["min"] <= balance <= FAVORITE_BALANCE_SCALE["max"]:
        problems.append(
            f"favorite_balance must be a whole number from {FAVORITE_BALANCE_SCALE['min']} "
            f"to {FAVORITE_BALANCE_SCALE['max']}")
    if not isinstance(answers.get("repeated_too_soon"), bool):
        problems.append("repeated_too_soon must be true or false")
    track = answers.get("implicated_track_id")
    if track is not None and not isinstance(track, str):
        problems.append("implicated_track_id must be a track id or null")
    note = answers.get("note")
    if note is not None and (not isinstance(note, str) or len(note) > MAX_NOTE_CHARS):
        problems.append(f"note must be text of at most {MAX_NOTE_CHARS} characters")
    return problems
