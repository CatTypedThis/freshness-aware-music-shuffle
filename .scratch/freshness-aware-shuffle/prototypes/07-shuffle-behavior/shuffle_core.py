"""PROTOTYPE: pure queue logic for comparing protected-coverage constructions."""

from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
import math
import random
from typing import Iterable


PREFERENCE_MULTIPLIERS = {
    "less": 0.5,
    "neutral": 1.0,
    "liked": 1.5,
    "favorite": 2.0,
}

CANDIDATES = ("adaptive_guard", "random_slots", "even_lane")
CONTROLS = ("fresh_uniform", "weights_only", "oldest_first")


@dataclass(frozen=True)
class Track:
    track_id: str
    title: str
    artist: str
    album: str
    preference: str


@dataclass(frozen=True)
class TrackHistory:
    last_listen_day: int | None
    listens_ago: int | None
    coverage_open: bool


@dataclass(frozen=True)
class ShuffleState:
    day: int
    total_qualifying_listens: int
    history: dict[str, TrackHistory]


@dataclass(frozen=True)
class QueueResult:
    algorithm: str
    seed: int
    track_ids: tuple[str, ...]
    reserved_coverage_positions: tuple[int, ...]
    diversity_relaxations: int
    recent_fallbacks: int


def _stable_seed(*parts: object) -> int:
    payload = "|".join(str(part) for part in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")


def make_fixture(size: int = 120) -> tuple[list[Track], ShuffleState]:
    """Create one deterministic mature-history library with bounded preferences."""
    rng = random.Random(20260802)
    adjectives = (
        "Amber", "Blue", "Quiet", "Silver", "Velvet", "Solar", "Paper",
        "Midnight", "Open", "Little", "Electric", "Falling",
    )
    nouns = (
        "Garden", "Signal", "Harbor", "Orbit", "Window", "River", "Echo",
        "Lantern", "Station", "Weather", "Memory", "Parade",
    )
    preference_slots = (
        ["favorite"] * 6 + ["liked"] * 12 + ["less"] * 12
        + ["neutral"] * (size - 30)
    )
    rng.shuffle(preference_slots)

    tracks: list[Track] = []
    history: dict[str, TrackHistory] = {}
    open_ids = set(rng.sample(range(size), 48))
    for index in range(size):
        artist_index = index % 24
        album_index = (index // 24) % 3
        track_id = f"T{index + 1:03d}"
        tracks.append(
            Track(
                track_id=track_id,
                title=f"{adjectives[index % len(adjectives)]} "
                f"{nouns[(index * 5 + 3) % len(nouns)]}",
                artist=f"Artist {artist_index + 1:02d}",
                album=f"A{artist_index + 1:02d}-{album_index + 1}",
                preference=preference_slots[index],
            )
        )

        never_heard = index in open_ids and rng.random() < 0.28
        if never_heard:
            history[track_id] = TrackHistory(None, None, True)
            continue

        # A skewed mature history: many ordinary ages, a visible old tail, and
        # enough recent tracks to exercise the protected-prefix exclusion.
        age_days = min(900, int(rng.expovariate(1 / 110)))
        listens_ago = min(500, int(age_days * 1.9 + rng.randrange(0, 45)))
        history[track_id] = TrackHistory(
            last_listen_day=1000 - age_days,
            listens_ago=listens_ago,
            coverage_open=index in open_ids,
        )

    return tracks, ShuffleState(day=1000, total_qualifying_listens=860, history=history)


def age_days(state: ShuffleState, track_id: str) -> int | None:
    last_day = state.history[track_id].last_listen_day
    return None if last_day is None else state.day - last_day


def is_recent(state: ShuffleState, track_id: str) -> bool:
    item = state.history[track_id]
    if item.last_listen_day is None or item.listens_ago is None:
        return False
    return (state.day - item.last_listen_day) < 7 or item.listens_ago < 30


def _freshness_weight(track: Track, state: ShuffleState) -> float:
    age = age_days(state, track.track_id)
    effective_age = 1460 if age is None else min(age, 730)
    freshness = 1.0 + 0.55 * math.log1p(effective_age / 7.0)
    coverage = 1.18 if state.history[track.track_id].coverage_open else 1.0
    return freshness * coverage * PREFERENCE_MULTIPLIERS[track.preference]


def _gumbel_score(track: Track, state: ShuffleState, seed: int, lane: str) -> float:
    rng = random.Random(_stable_seed(seed, lane, track.track_id))
    uniform = min(1.0 - 1e-12, max(1e-12, rng.random()))
    gumbel = -math.log(-math.log(uniform))
    return math.log(_freshness_weight(track, state)) + gumbel


def _even_positions() -> set[int]:
    first = {1 + math.floor(index * 30 / 10) for index in range(10)}
    second = {31 + math.floor(index * 40 / 15) for index in range(15)}
    return first | second


def _random_positions(seed: int) -> set[int]:
    rng = random.Random(_stable_seed(seed, "random-slots"))
    return set(rng.sample(range(1, 31), 10)) | set(rng.sample(range(31, 71), 15))


def _reserved_positions(algorithm: str, seed: int) -> set[int]:
    if algorithm == "even_lane":
        return _even_positions()
    if algorithm == "random_slots":
        return _random_positions(seed)
    if algorithm == "adaptive_guard":
        # This candidate begins with no fixed slots. Queue construction adds a
        # protected position only when its actual picks put a floor at risk.
        return set()
    if algorithm == "weights_only":
        return set()
    raise ValueError(f"Unknown candidate: {algorithm}")


def _spaced_pick(
    ranked: list[Track], recent_artists: list[str], recent_albums: list[str]
) -> tuple[Track, bool]:
    for candidate in ranked[:12]:
        if candidate.artist not in recent_artists[-3:] and candidate.album not in recent_albums[-5:]:
            return candidate, False
    return ranked[0], True


def generate_queue(
    tracks: Iterable[Track], state: ShuffleState, algorithm: str, seed: int
) -> QueueResult:
    """Generate a stable, unique queue; no listening state is mutated."""
    track_list = list(tracks)
    by_id = {track.track_id: track for track in track_list}

    if algorithm == "fresh_uniform":
        track_ids = sorted(by_id)
        random.Random(_stable_seed(seed, "fresh-uniform")).shuffle(track_ids)
        return QueueResult(algorithm, seed, tuple(track_ids), (), 0, 0)

    if algorithm == "oldest_first":
        def oldest_key(track: Track) -> tuple[int, float]:
            age = age_days(state, track.track_id)
            effective_age = 99999 if age is None else age
            tie_break = random.Random(
                _stable_seed(seed, "oldest-first", track.track_id)
            ).random()
            return effective_age, tie_break

        ordered = sorted(track_list, key=oldest_key, reverse=True)
        return QueueResult(
            algorithm, seed, tuple(track.track_id for track in ordered), (), 0, 0
        )

    remaining = set(by_id)
    reserved = _reserved_positions(algorithm, seed)
    effective_reserved = set(reserved)
    queue: list[str] = []
    artists: list[str] = []
    albums: list[str] = []
    diversity_relaxations = 0
    recent_fallbacks = 0

    for position in range(1, len(track_list) + 1):
        candidates = [by_id[track_id] for track_id in remaining]
        if position <= 30:
            non_recent = [track for track in candidates if not is_recent(state, track.track_id)]
            if non_recent:
                candidates = non_recent
            else:
                recent_fallbacks += 1

        lane = "coverage" if position in reserved else "flexible"

        def choose(candidate_lane: str) -> tuple[Track, bool]:
            lane_candidates = candidates
            if candidate_lane == "coverage":
                open_candidates = [
                    track
                    for track in lane_candidates
                    if state.history[track.track_id].coverage_open
                ]
                if open_candidates:
                    lane_candidates = open_candidates
            ranked = sorted(
                lane_candidates,
                key=lambda track: _gumbel_score(track, state, seed, candidate_lane),
                reverse=True,
            )
            return _spaced_pick(ranked, artists, albums)

        selected, relaxed = choose(lane)
        if algorithm == "adaptive_guard" and position <= 70:
            horizon, target = (30, 10) if position <= 30 else (70, 25)
            coverage_so_far = sum(
                state.history[track_id].coverage_open for track_id in queue
            )
            coverage_after_pick = coverage_so_far + int(
                state.history[selected.track_id].coverage_open
            )
            remaining_in_horizon = horizon - position
            if coverage_after_pick + remaining_in_horizon < target:
                lane = "coverage"
                effective_reserved.add(position)
                selected, relaxed = choose(lane)
        diversity_relaxations += int(relaxed)
        queue.append(selected.track_id)
        artists.append(selected.artist)
        albums.append(selected.album)
        remaining.remove(selected.track_id)

    return QueueResult(
        algorithm=algorithm,
        seed=seed,
        track_ids=tuple(queue),
        reserved_coverage_positions=tuple(sorted(effective_reserved)),
        diversity_relaxations=diversity_relaxations,
        recent_fallbacks=recent_fallbacks,
    )


def apply_listens(state: ShuffleState, listened_ids: Iterable[str]) -> ShuffleState:
    ids = list(listened_ids)
    if not ids:
        return state
    count = len(ids)
    listened_set = set(ids)
    history: dict[str, TrackHistory] = {}
    for track_id, item in state.history.items():
        if track_id in listened_set:
            # The final item in the prefix is the most recently listened.
            listens_ago = count - 1 - ids.index(track_id)
            history[track_id] = TrackHistory(state.day + 1, listens_ago, False)
        else:
            history[track_id] = replace(
                item,
                listens_ago=None if item.listens_ago is None else item.listens_ago + count,
            )

    if history and not any(item.coverage_open for item in history.values()):
        history = {
            track_id: replace(item, coverage_open=True)
            for track_id, item in history.items()
        }
    return ShuffleState(
        day=state.day + 1,
        total_qualifying_listens=state.total_qualifying_listens + count,
        history=history,
    )


def set_preference(tracks: Iterable[Track], track_id: str, preference: str) -> list[Track]:
    if preference not in PREFERENCE_MULTIPLIERS:
        raise ValueError(preference)
    return [
        replace(track, preference=preference) if track.track_id == track_id else track
        for track in tracks
    ]


def summarize(
    result: QueueResult, tracks: Iterable[Track], state: ShuffleState
) -> dict[str, float | int | bool | str]:
    by_id = {track.track_id: track for track in tracks}
    prefix30 = result.track_ids[:30]
    prefix70 = result.track_ids[:70]
    open_ids = {track_id for track_id, item in state.history.items() if item.coverage_open}
    oldest_open = sorted(
        open_ids,
        key=lambda track_id: 99999 if age_days(state, track_id) is None else age_days(state, track_id),
        reverse=True,
    )[:25]

    def preference_count(ids: tuple[str, ...], value: str) -> int:
        return sum(by_id[track_id].preference == value for track_id in ids)

    adjacent_artist = sum(
        by_id[left].artist == by_id[right].artist
        for left, right in zip(prefix70, prefix70[1:])
    )
    replay = generate_queue(by_id.values(), state, result.algorithm, result.seed)
    digest = hashlib.sha256("|".join(result.track_ids).encode()).hexdigest()[:8]
    return {
        "queue_id": digest,
        "stable_replay": replay.track_ids == result.track_ids,
        "unique": len(set(result.track_ids)) == len(result.track_ids),
        "coverage30": sum(track_id in open_ids for track_id in prefix30),
        "coverage70": sum(track_id in open_ids for track_id in prefix70),
        "oldest30": sum(track_id in oldest_open for track_id in prefix30),
        "oldest70": sum(track_id in oldest_open for track_id in prefix70),
        "recent30": sum(is_recent(state, track_id) for track_id in prefix30),
        "favorite30": preference_count(prefix30, "favorite"),
        "favorite70": preference_count(prefix70, "favorite"),
        "less30": preference_count(prefix30, "less"),
        "adjacent_artist70": adjacent_artist,
        "diversity_relaxations": result.diversity_relaxations,
    }


def overlap_at(
    tracks: Iterable[Track], state: ShuffleState, algorithm: str, seed: int, prefix: int = 30
) -> int:
    first = generate_queue(tracks, state, algorithm, seed)
    second = generate_queue(tracks, state, algorithm, seed + 1)
    return len(set(first.track_ids[:prefix]) & set(second.track_ids[:prefix]))


def _hypergeometric_reference(
    population: int, successes: int, draws: int
) -> tuple[float, int, int]:
    lower = max(0, draws - (population - successes))
    upper = min(draws, successes)
    denominator = math.comb(population, draws)
    values = list(range(lower, upper + 1))
    probabilities = [
        math.comb(successes, value)
        * math.comb(population - successes, draws - value)
        / denominator
        for value in values
    ]
    cumulative = 0.0
    low_90 = values[0]
    high_90 = values[-1]
    found_low = False
    for value, probability in zip(values, probabilities):
        cumulative += probability
        if not found_low and cumulative >= 0.05:
            low_90 = value
            found_low = True
        if cumulative >= 0.95:
            high_90 = value
            break
    return draws * successes / population, low_90, high_90


def uniform_reference(
    tracks: Iterable[Track], state: ShuffleState
) -> dict[str, tuple[float, int, int]]:
    """Analytic fresh-uniform expectations for the current fixture."""
    track_list = list(tracks)
    population = len(track_list)
    open_count = sum(item.coverage_open for item in state.history.values())
    favorite_count = sum(track.preference == "favorite" for track in track_list)
    recent_count = sum(is_recent(state, track.track_id) for track in track_list)
    oldest_cohort = min(25, open_count)
    return {
        "coverage30": _hypergeometric_reference(population, open_count, 30),
        "coverage70": _hypergeometric_reference(population, open_count, 70),
        "oldest30": _hypergeometric_reference(population, oldest_cohort, 30),
        "favorite30": _hypergeometric_reference(population, favorite_count, 30),
        "recent30": _hypergeometric_reference(population, recent_count, 30),
        "overlap30": _hypergeometric_reference(population, 30, 30),
    }
