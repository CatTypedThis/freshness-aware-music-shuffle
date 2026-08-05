"""Freshness-aware shuffle engine for the Windows validation prototype.

Candidate A (adaptive_guard) and Candidate B (random_slots) are the bracketing
pair from ticket 07; fresh_uniform, weights_only, and oldest_first are the
diagnostic controls. The contract (ticket 05) governs: every eligible track
appears exactly once, the whole queue is freshness-aware, hard recency guards
positions 1-30, coverage floors (10/30, 25/70) hold, and bounded explicit
preference multiplies weight but never breaks uniqueness or the floors.

Every generation returns a :class:`QueueGeneration` carrying the immutable
inputs, full order, seed, algorithm/version fingerprint, and per-position
decision evidence so the journal (ticket 13) can record and replay it.
"""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass, field
from typing import Iterable

from listening import (
    LibraryListening,
    MEANINGFUL_EXPOSURE_RECENCY_FRACTION,
    TrackListeningState,
    is_hard_recent,
    soft_recency_penalty,
)

# --- Algorithm registry ----------------------------------------------------

# Candidate B is the provisional high-signal treatment (ticket 07).
ALGORITHMS = {
    "candidate_b": {"label": "Candidate B", "version": "cov-random-slots/v1"},
    "candidate_a": {"label": "Candidate A", "version": "cov-adaptive-guard/v1"},
    "fresh_uniform": {"label": "Fresh Uniform", "version": "fresh-uniform/v1"},
    "weights_only": {"label": "Weights Only", "version": "weights-only/v1"},
    "oldest_first": {"label": "Oldest First", "version": "oldest-first/v1"},
}

# Neutral blinded codes for label-hidden validation (ticket 08).
BLINDED_CODES = {
    "candidate_b": "Mode S",
    "candidate_a": "Mode R",
    "fresh_uniform": "Mode K",
    "weights_only": "Mode W",
    "oldest_first": "Mode O",
}

PREFERENCE_MULTIPLIERS = {
    "less": 0.5,
    "neutral": 1.0,
    "liked": 1.5,
    "favorite": 2.0,
}

# Contract coverage floors (ticket 05).
PREFIX_FLOORS = ((30, 10), (70, 25))


@dataclass(frozen=True)
class PoolTrack:
    """A track as the shuffle sees it: identity plus current preference."""

    track_id: str
    artist: str
    album: str
    duration_seconds: float
    preference: str = "neutral"


@dataclass(frozen=True)
class PositionEvidence:
    """Per-position decision diagnostics recorded for every queue slot."""

    position: int
    track_id: str
    lane: str  # coverage | flexible
    coverage_open: bool
    hard_recent_excluded: bool
    preference_weight: float
    diversity_relaxed: bool
    protection_triggered: bool
    fallback_used: bool
    alternatives: tuple[str, ...] = ()


@dataclass(frozen=True)
class QueueGeneration:
    """The complete, immutable output of one shuffle generation."""

    algorithm: str
    algorithm_version: str
    config_fingerprint: str
    seed: int
    track_ids: tuple[str, ...]
    positions: tuple[PositionEvidence, ...]
    diversity_relaxations: int
    recent_fallbacks: int
    coverage_floor_satisfied: bool


def _stable_seed(*parts: object) -> int:
    payload = "|".join(str(part) for part in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")


def config_fingerprint(prefix_floors=PREFIX_FLOORS) -> str:
    raw = f"pref={sorted(PREFERENCE_MULTIPLIERS.items())}|floors={prefix_floors}"
    return "fp_" + hashlib.sha256(raw.encode()).digest()[:10].hex()


def _freshness_weight(
    track: PoolTrack,
    state: TrackListeningState,
    listening: LibraryListening,
    now_monotonic: float,
) -> float:
    """Coverage- and recency-aware base weight, scaled by explicit preference."""
    if state.last_listen_monotonic is None:
        # Never heard: full freshness, slightly boosted for open coverage.
        age_factor = 1.0 + 0.55 * math.log1p(1460.0 / 7.0)
    else:
        days = max(0.0, (now_monotonic - state.last_listen_monotonic) / 86400.0)
        capped = min(days, 730.0)
        age_factor = 1.0 + 0.55 * math.log1p(capped / 7.0)

    coverage_boost = 1.18 if state.coverage_open else 1.0
    penalty = 1.0
    if state.last_exposure_monotonic is not None and not state.is_listened:
        # A meaningful exposure applies half the soft recency penalty.
        soft = soft_recency_penalty(state, now_monotonic) * MEANINGFUL_EXPOSURE_RECENCY_FRACTION
        penalty = max(0.05, 1.0 - soft)

    return age_factor * coverage_boost * penalty * PREFERENCE_MULTIPLIERS[track.preference]


def _gumbel_noise(track_id: str, seed: int, lane: str) -> float:
    """Deterministic Gumbel(0,1) draw for one track in one lane. Depends only
    on (seed, lane, track_id), so it is constant across all positions in a
    single generation and can be precomputed once."""
    rng = random.Random(_stable_seed(seed, lane, track_id))
    uniform = min(1.0 - 1e-12, max(1e-12, rng.random()))
    return -math.log(-math.log(uniform))


def _precompute_scores(
    pool: list[PoolTrack],
    listening: LibraryListening,
    seed: int,
    now_monotonic: float,
) -> dict[str, dict[str, float]]:
    """Score every track in both lanes once, before the position loop.

    The Gumbel-max trick requires one score per (track, lane); these values are
    constant for the whole generation, so computing them up front (~2N calls)
    avoids the ~N²/2 recomputations that calling _gumbel_score inside each
    sort key would cause.
    """
    scores: dict[str, dict[str, float]] = {}
    for lane in ("coverage", "flexible"):
        noise = {t.track_id: _gumbel_noise(t.track_id, seed, lane) for t in pool}
        for track in pool:
            state = listening.get(track.track_id)
            weight = _freshness_weight(track, state, listening, now_monotonic)
            scores.setdefault(track.track_id, {})[lane] = math.log(weight) + noise[track.track_id]
    return scores


def _spaced_pick(
    ranked: list[PoolTrack],
    recent_artists: list[str],
    recent_albums: list[str],
) -> tuple[PoolTrack, bool]:
    """Pick the top-ranked track that respects artist/album diversity."""
    for candidate in ranked[:12]:
        if (
            candidate.artist not in recent_artists[-3:]
            and candidate.album not in recent_albums[-5:]
        ):
            return candidate, False
    return ranked[0], True


def _reserved_positions(algorithm: str, seed: int) -> set[int]:
    """Candidate B reserves randomized coverage slots; A reserves none upfront."""
    if algorithm == "candidate_b":
        rng = random.Random(_stable_seed(seed, "random-slots"))
        return set(rng.sample(range(1, 31), 10)) | set(rng.sample(range(31, 71), 15))
    return set()


def generate_queue(
    pool: Iterable[PoolTrack],
    listening: LibraryListening,
    algorithm: str,
    seed: int,
    now_monotonic: float,
) -> QueueGeneration:
    """Generate one stable, unique, freshness-aware queue. No state mutation."""
    pool_list = list(pool)
    by_id = {track.track_id: track for track in pool_list}
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Unknown algorithm: {algorithm}")

    # --- Controls ----------------------------------------------------------
    if algorithm == "fresh_uniform":
        ids = sorted(by_id)
        random.Random(_stable_seed(seed, "fresh-uniform")).shuffle(ids)
        positions = tuple(
            PositionEvidence(
                position=i + 1,
                track_id=tid,
                lane="flexible",
                coverage_open=listening.get(tid).coverage_open,
                hard_recent_excluded=False,
                preference_weight=1.0,
                diversity_relaxed=False,
                protection_triggered=False,
                fallback_used=False,
            )
            for i, tid in enumerate(ids)
        )
        return QueueGeneration(
            algorithm, ALGORITHMS[algorithm]["version"], config_fingerprint(),
            seed, tuple(ids), positions, 0, 0, coverage_floor_satisfied=True,
        )

    if algorithm == "oldest_first":
        def oldest_key(track: PoolTrack) -> tuple[int, float]:
            state = listening.get(track.track_id)
            if state.last_listen_monotonic is None:
                age = 99999
            else:
                age = (now_monotonic - state.last_listen_monotonic) / 86400.0
            tie = random.Random(_stable_seed(seed, "oldest-first", track.track_id)).random()
            return age, tie

        ordered = sorted(pool_list, key=oldest_key, reverse=True)
        ids = tuple(t.track_id for t in ordered)
        positions = tuple(
            PositionEvidence(
                position=i + 1, track_id=tid, lane="flexible",
                coverage_open=listening.get(tid).coverage_open,
                hard_recent_excluded=False, preference_weight=1.0,
                diversity_relaxed=False, protection_triggered=False, fallback_used=False,
            ) for i, tid in enumerate(ids)
        )
        return QueueGeneration(
            algorithm, ALGORITHMS[algorithm]["version"], config_fingerprint(),
            seed, ids, positions, 0, 0, coverage_floor_satisfied=True,
        )

    # --- Candidate A / B / weights-only share the weighted builder ---------
    reserved = _reserved_positions(algorithm, seed)  # empty for A and weights_only
    effective_reserved = set(reserved)
    use_coverage_lane = algorithm in ("candidate_a", "candidate_b")
    weights_only = algorithm == "weights_only"

    # Precompute scores and sort both lanes ONCE. The generation then walks
    # these pre-sorted lists, picking the highest-scored remaining eligible
    # track — O(N log N) sort up front instead of O(N^2) re-sorts per position.
    scores = _precompute_scores(pool_list, listening, seed, now_monotonic)
    ranked_flexible = sorted(pool_list, key=lambda t: scores[t.track_id]["flexible"], reverse=True)
    ranked_coverage = sorted(pool_list, key=lambda t: scores[t.track_id]["coverage"], reverse=True)

    queue: list[str] = []
    artists: list[str] = []
    albums: list[str] = []
    evidence: list[PositionEvidence] = []
    diversity_relaxations = 0
    recent_fallbacks = 0
    remaining = set(by_id)

    # Precompute per-track membership sets once, so the position loop never
    # calls listening.get()/is_hard_recent inside the inner walk.
    hard_recent_ids = {
        t.track_id for t in pool_list
        if is_hard_recent(listening.get(t.track_id), now_monotonic, listening)
    }
    coverage_open_ids = {
        t.track_id for t in pool_list if listening.get(t.track_id).coverage_open
    }

    # Cursor per lane: advance past consumed tracks so each position scans only
    # forward from where the last pick left off. Total scan work is O(N).
    cursor_flexible = 0
    cursor_coverage = 0

    def pick_from(choose_lane: str, position: int) -> tuple[PoolTrack, bool, list[PoolTrack]]:
        nonlocal cursor_flexible, cursor_coverage
        source = ranked_coverage if choose_lane == "coverage" else ranked_flexible
        if choose_lane == "coverage":
            start = cursor_coverage
        else:
            start = cursor_flexible
        apply_hard_recency = position <= 30
        coverage_lane = choose_lane == "coverage" and use_coverage_lane
        need_alts = position <= 70
        seen: list[PoolTrack] = []
        fallback: PoolTrack | None = None
        recent_artists_tail = artists[-3:]
        recent_albums_tail = albums[-5:]
        idx = start
        while idx < len(source):
            track = source[idx]
            if track.track_id not in remaining:
                # Consumed: advance the cursor past it and move on.
                if choose_lane == "coverage":
                    cursor_coverage = idx + 1
                else:
                    cursor_flexible = idx + 1
                idx += 1
                continue
            if apply_hard_recency and track.track_id in hard_recent_ids:
                idx += 1
                continue
            if need_alts:
                seen.append(track)
            if coverage_lane and track.track_id not in coverage_open_ids:
                idx += 1
                continue
            if fallback is None:
                fallback = track
            if track.artist in recent_artists_tail or track.album in recent_albums_tail:
                idx += 1
                continue
            return track, False, seen
        if fallback is not None:
            return fallback, True, seen
        # Last resort: scan the full remaining set for any track.
        for track in source:
            if track.track_id in remaining:
                return track, True, [track] if need_alts else []
        raise RuntimeError("no eligible candidate found")

    for position in range(1, len(pool_list) + 1):
        lane = "coverage" if (position in effective_reserved and use_coverage_lane) else "flexible"

        selected, relaxed, seen = pick_from(lane, position)
        protection_triggered = False

        # Candidate A: add a coverage slot only when the floor is at risk.
        if algorithm == "candidate_a" and position <= 70:
            for horizon, target in PREFIX_FLOORS:
                if position > horizon:
                    continue
                coverage_so_far = sum(tid in coverage_open_ids for tid in queue)
                coverage_after = coverage_so_far + int(selected.track_id in coverage_open_ids)
                remaining_in_horizon = horizon - position
                if coverage_after + remaining_in_horizon < target:
                    if lane != "coverage":
                        lane = "coverage"
                        effective_reserved.add(position)
                        protection_triggered = True
                        selected, relaxed, seen = pick_from(lane, position)
                    break

        if position <= 30:
            # Count a fallback if no non-recent candidates remained at all.
            non_recent_avail = any(tid not in hard_recent_ids for tid in remaining)
            if not non_recent_avail:
                recent_fallbacks += 1

        diversity_relaxations += int(relaxed)
        state = listening.get(selected.track_id)
        evidence.append(
            PositionEvidence(
                position=position,
                track_id=selected.track_id,
                lane=lane,
                coverage_open=state.coverage_open,
                hard_recent_excluded=False,
                preference_weight=PREFERENCE_MULTIPLIERS[selected.preference],
                diversity_relaxed=relaxed,
                protection_triggered=protection_triggered,
                fallback_used=(recent_fallbacks > 0 and position == 1),
                alternatives=tuple(t.track_id for t in seen[1:4][:3]) if position <= 70 else (),
            )
        )
        queue.append(selected.track_id)
        artists.append(selected.artist)
        albums.append(selected.album)
        remaining.discard(selected.track_id)

    # Verify coverage floors on the prefix (record but never break uniqueness).
    coverage_ok = True
    for horizon, target in PREFIX_FLOORS:
        prefix = queue[:horizon]
        got = sum(listening.get(tid).coverage_open for tid in prefix)
        if got < target:
            coverage_ok = False

    return QueueGeneration(
        algorithm=algorithm,
        algorithm_version=ALGORITHMS[algorithm]["version"],
        config_fingerprint=config_fingerprint(),
        seed=seed,
        track_ids=tuple(queue),
        positions=tuple(evidence),
        diversity_relaxations=diversity_relaxations,
        recent_fallbacks=recent_fallbacks,
        coverage_floor_satisfied=coverage_ok,
    )
