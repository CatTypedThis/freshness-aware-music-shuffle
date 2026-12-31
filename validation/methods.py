"""shuffle/2: the five methods, fed by recorded portable draws.

Consolidated spec sections 3 and 4. A generation reads an immutable snapshot of
one destination pool, a configuration and the draws for its unit, and returns a
stable order plus per-position evidence. It mutates nothing. The draws arrive
as race keys and integers, so a native port consumes the same numbers instead
of reproducing Python's logarithm or PRNG.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .listener import digest

ALGORITHM_VERSION = "shuffle/2"
METHODS = ("candidate_a", "candidate_b", "fresh_uniform", "weights_only", "oldest_first")
RECENCY_MODELS = ("hybrid", "time_only", "count_only")
DEFAULT_FLOORS = ((30, 10), (70, 25))
HARD_POSITIONS = 30
ARTIST_WINDOW = 3
ALBUM_WINDOW = 5
PREFERENCE_MULTIPLIERS = {"less": 0.5, "neutral": 1.0, "liked": 1.5, "favorite": 2.0}
SOFT_FLOOR = 0.05
NEVER_LISTENED_AGE_DAYS = 1460.0
AGE_CAP_DAYS = 730.0
DAY_MS = 86_400_000.0


def snapshot(world, pool_id: str, now_ms: int | None = None) -> dict:
    """Freeze a destination pool: member views, metadata, clock and preferences."""
    pool = world.pools[pool_id]
    now = world.clock_ms if now_ms is None else now_ms
    tracks = {}
    for t in sorted(pool.members):
        meta, dt = world.tracks[t], pool.tracks[t]
        tracks[t] = {
            "artist": meta.artist, "album": meta.album, "preference": meta.preference,
            "last_listen_ms": dt.last_listen_ms,
            "listens_ago": dt.listens_ago(pool.counter),
            "exposure_ms": dt.exposure_ms,
            "exposure_listens_ago": (None if dt.q_at_exposure is None
                                     else pool.counter - dt.q_at_exposure),
            "claim_open": pool.claims[t].status == "open",
        }
    return {"pool_id": pool_id, "now_ms": now, "cycle": pool.cycle, "tracks": tracks}


# --- recency and weights ---------------------------------------------------

def _days(now: int, then: int) -> float:
    return max(0.0, (now - then) / DAY_MS)


def _soft_recency(model: str, days: float | None, listens: int | None) -> float | None:
    """Soft recency in 0..1, or None without that anchor.

    Hybrid releases at 7 days OR 30 listens; time-only and count-only each
    release at their own anchor.
    """
    if model == "time_only":
        return None if days is None else max(0.0, 1.0 - days / 7.0)
    if model == "count_only":
        return None if listens is None else max(0.0, 1.0 - listens / 30.0)
    if days is None or listens is None:
        return None
    return min(max(0.0, 1.0 - days / 7.0), max(0.0, 1.0 - listens / 30.0))


def recency(model: str, view: dict, now: int) -> dict:
    """Full-listen and exposure recency of one track; each may be absent."""
    full = exposure = None
    if view["last_listen_ms"] is not None:
        full = _soft_recency(model, _days(now, view["last_listen_ms"]), view["listens_ago"])
    if view["exposure_ms"] is not None:
        exposure = _soft_recency(model, _days(now, view["exposure_ms"]),
                                 view["exposure_listens_ago"])
    return {"full": full, "exposure": exposure}


def hard_recent(model: str, view: dict, now: int) -> bool:
    """Excluded from positions 1-30 while every anchor of the model is unreleased."""
    if view["last_listen_ms"] is None:
        return False
    days, listens = _days(now, view["last_listen_ms"]), view["listens_ago"]
    if model == "time_only":
        return days < 7.0
    if model == "count_only":
        return listens < 30
    return days < 7.0 and listens < 30


def weights(model: str, view: dict, now: int) -> dict:
    """Base, coverage-lane and flexible weights of one track.

    The freshness base carries the open-claim factor. Both lanes multiply it by
    the soft recency multiplier (the smaller of the full-listen and exposure
    effects, never their product); flexible also takes the preference.
    """
    if view["last_listen_ms"] is None:
        age = NEVER_LISTENED_AGE_DAYS
    else:
        days, span = _days(now, view["last_listen_ms"]), 7.0 * view["listens_ago"] / 30.0
        age = min({"hybrid": max(days, span), "time_only": days, "count_only": span}[model],
                   AGE_CAP_DAYS)
    base = 1.0 + 0.55 * math.log1p(age / 7.0)
    if view["claim_open"]:
        base *= 1.18
    r = recency(model, view, now)
    soft = 1.0
    if r["full"] is not None:
        soft = min(soft, max(SOFT_FLOOR, 1.0 - 0.95 * r["full"]))
    if r["exposure"] is not None:
        soft = min(soft, max(SOFT_FLOOR, 1.0 - 0.475 * r["exposure"]))
    coverage = base * soft
    return {"age_days": age, "base": base, "soft": soft, "coverage": coverage,
            "flexible": coverage * PREFERENCE_MULTIPLIERS[view["preference"]],
            "r_full": r["full"], "r_exposure": r["exposure"]}


# --- feasibility -----------------------------------------------------------

def max_open_prefix(opens_eligible: int, eligible: int, opens_recent_by_r: list[bool],
                    guarded: int, total: int) -> int:
    """Most open claims placeable in a prefix of ``total`` positions.

    The ``guarded`` leading positions take hard-eligible tracks or, once those
    run out, recent tracks in least-recent order (``opens_recent_by_r`` lists the
    recent tracks' open flags in that order). Diversity never lowers this.
    """
    if total <= 0:
        return 0
    guarded = min(max(guarded, 0), total)
    if eligible >= guarded:
        inside = min(guarded, opens_eligible)
    else:
        # Every hard-eligible track is used, then fallback slots in r order.
        inside = opens_eligible + sum(opens_recent_by_r[:guarded - eligible])
    rest = min(total - guarded, opens_eligible + sum(opens_recent_by_r) - inside)
    return inside + max(0, rest)


def fallback_r(model: str, view: dict, now: int) -> float:
    """Soft recency that orders the least-recent hard-guard fallback."""
    if model == "time_only":
        return max(0.0, 1.0 - _days(now, view["last_listen_ms"]) / 7.0)
    if model == "count_only":
        return max(0.0, 1.0 - view["listens_ago"] / 30.0)
    return min(max(0.0, 1.0 - _days(now, view["last_listen_ms"]) / 7.0),
               max(0.0, 1.0 - view["listens_ago"] / 30.0))


def feasible_targets(snap: dict, floors, model: str, recent_order: list[str] | None = None) -> dict:
    """Requested, feasible and jointly consistent prefix targets.

    ``recent_order`` lists the hard-recent tracks in the fallback order the
    generation will use; without it, id order breaks recency ties.
    """
    tracks = snap["tracks"]
    n = len(tracks)
    now = snap["now_ms"]
    guard = min(HARD_POSITIONS, n)
    recent_ids = [t for t in sorted(tracks) if hard_recent(model, tracks[t], now)]
    if recent_order is None:
        recent_ids.sort(key=lambda t: (fallback_r(model, tracks[t], now), t))
    else:
        recent_ids = list(recent_order)
    eligible = n - len(recent_ids)
    opens_eligible = sum(1 for t in tracks if not hard_recent(model, tracks[t], now)
                         and tracks[t]["claim_open"])
    opens_recent = [tracks[t]["claim_open"] for t in recent_ids]
    out = []
    for horizon, count in floors:
        h = min(horizon, n)
        available = max_open_prefix(opens_eligible, eligible, opens_recent, min(guard, h), h)
        out.append({"horizon": horizon, "count": count, "effective_horizon": h,
                    "available_open": available, "feasible": min(count, h, n, available)})
    return {"targets": out, "n": n, "eligible": eligible}


# --- generation ------------------------------------------------------------

@dataclass(frozen=True)
class Generation:
    method: str
    unit_id: str
    order: tuple[str, ...]
    evidence: tuple[dict, ...]
    floors: dict
    weights: dict
    digest: str

    def to_dict(self) -> dict:
        return {"method": self.method, "algorithm_version": ALGORITHM_VERSION,
                "unit_id": self.unit_id, "order": list(self.order),
                "evidence": [dict(e) for e in self.evidence], "floors": self.floors,
                "weights": self.weights, "digest": self.digest}


def generate(snap: dict, method: str, unit_id: str, tape: dict, floors=DEFAULT_FLOORS,
             model: str = "hybrid") -> Generation:
    """One stable queue from a snapshot and its recorded draws. No state mutation."""
    if method not in METHODS:
        raise ValueError(f"unknown method {method}")
    if model not in RECENCY_MODELS:
        raise ValueError(f"unknown recency model {model}")
    floors = tuple((int(h), int(c)) for h, c in floors)
    if len(floors) != 2 or floors[0][0] >= floors[1][0] or floors[0][1] > floors[1][1]:
        raise ValueError("two nested horizons with nondecreasing counts are required")
    ids = sorted(snap["tracks"])
    n = len(ids)
    if n == 0:
        raise ValueError("cannot generate from an empty pool")

    if method == "fresh_uniform":
        order = _fisher_yates(ids, tape["fisher_yates"])
        return Generation(method, unit_id, tuple(order), _plain_evidence(order),
                          _unpromised_floors(), {}, _order_digest(method, unit_id, order))
    if method == "oldest_first":
        order = _oldest_first(snap, tape["tie_keys"])
        return Generation(method, unit_id, tuple(order), _plain_evidence(order),
                          _unpromised_floors(), {}, _order_digest(method, unit_id, order))
    return _weighted(snap, method, unit_id, tape, floors, model, ids, n)


def _unpromised_floors() -> dict:
    """Uniform and oldest-first owe no coverage floor."""
    return {"targets": [], "satisfied": None, "applicable": False}


def _order_digest(method: str, unit_id: str, order: list[str]) -> str:
    return digest({"method": method, "algorithm_version": ALGORITHM_VERSION,
                   "unit_id": unit_id, "order": order})


def _plain_evidence(order: list[str]) -> tuple[dict, ...]:
    """Uniform and oldest-first promise no hard guard, floor or spacing."""
    return tuple({"position": i + 1, "track_id": t, "lane": "flexible",
                  "diversity_relaxation": "none", "protection_triggered": False,
                  "hard_fallback": None, "alternatives": [], "claim_open": None,
                  "race_key": None, "r_full": None, "r_exposure": None}
                 for i, t in enumerate(order))


def _fisher_yates(ids: list[str], choices: list[int]) -> list[str]:
    """Uniform Fisher-Yates over sorted ids, driven by recorded integer choices."""
    out = list(ids)
    if len(choices) != max(0, len(out) - 1):
        raise ValueError("fisher-yates needs one recorded choice per swap")
    for i in range(len(out) - 1, 0, -1):
        j = int(choices[len(out) - 1 - i])
        if not 0 <= j <= i:
            raise ValueError("fisher-yates choice out of range")
        out[i], out[j] = out[j], out[i]
    return out


def _oldest_first(snap: dict, tie_keys: dict) -> list[str]:
    """Never-listened first, then ascending destination-effective last listen."""
    def key(track_id: str):
        last = snap["tracks"][track_id]["last_listen_ms"]
        if last is None:
            return (0, 0, tie_keys[track_id], track_id)
        return (1, last, tie_keys[track_id], track_id)
    return sorted(snap["tracks"], key=key)


def _weighted(snap, method, unit_id, tape, floors, model, ids, n) -> Generation:
    tracks = snap["tracks"]
    now = snap["now_ms"]
    w = {t: weights(model, tracks[t], now) for t in ids}
    race = tape["race_keys"]
    lanes = ("flexible", "coverage") if method in ("candidate_a", "candidate_b") else ("flexible",)
    # An exponential race with one draw per track is a fixed rank order per
    # lane; an exact tie goes to the lower id.
    ranked = {lane: sorted(ids, key=lambda t: (race[t][lane], t)) for lane in lanes}
    hard = {t: hard_recent(model, tracks[t], now) for t in ids}
    opens = {t: tracks[t]["claim_open"] for t in ids}
    guard = min(HARD_POSITIONS, n)

    # Recent tracks in least-recent order: the fallback when nonrecent tracks
    # are exhausted, ties by race key then id.
    least_recent = sorted((t for t in ids if hard[t]),
                          key=lambda t: (fallback_r(model, tracks[t], now), race[t]["flexible"], t))
    targets = feasible_targets(snap, floors, model, least_recent)["targets"]
    if method == "candidate_b":
        t1, t2 = targets[0]["feasible"], targets[1]["feasible"]
        h1, h2 = targets[0]["effective_horizon"], targets[1]["effective_horizon"]
        b1 = max(t1, t2 - (h2 - h1))
        reserved = set(tape["reserved"]["first"][:b1]) | set(tape["reserved"]["second"][:t2 - b1])
    else:
        reserved = set()

    remaining = set(ids)
    eligible_left = n - len(least_recent)
    open_eligible_left = sum(1 for t in ids if not hard[t] and opens[t])
    queue: list[str] = []
    artists: list[str] = []
    albums: list[str] = []
    evidence: list[dict] = []
    cursor = {lane: 0 for lane in lanes}

    def take(lane: str):
        """Best remaining hard-eligible track in a lane, as (track, relaxation, skipped).

        An artist in the last 3 positions and an album in the last 5 are avoided
        when possible; the album window relaxes first, then the artist window.
        Empty metadata is missing, never one shared performer or release.
        """
        source = ranked[lane]
        skipped: list[str] = []
        for relax in ("none", "album", "artist"):
            i = cursor[lane]
            while i < len(source):
                t = source[i]
                if t not in remaining:
                    if i == cursor[lane]:
                        cursor[lane] += 1
                    i += 1
                    continue
                if len(queue) < guard and hard[t]:
                    i += 1  # protected for now; still reachable once the guard ends
                    continue
                if lane == "coverage" and not opens[t]:
                    i += 1
                    continue
                artist, album = tracks[t]["artist"], tracks[t]["album"]
                artist_clash = bool(artist) and artist in artists[-ARTIST_WINDOW:]
                album_clash = bool(album) and album in albums[-ALBUM_WINDOW:]
                if (relax == "none" and (artist_clash or album_clash)) or \
                        (relax == "album" and artist_clash):
                    if relax == "none" and len(skipped) < 3:
                        skipped.append(t)
                    i += 1
                    continue
                return t, relax, skipped
        return None, "none", skipped

    def floor_at_risk(position: int, opens_so_far: int, taken: str) -> bool:
        """Would taking this non-open track make a feasible target unattainable?"""
        left = remaining - {taken}
        eligible = [t for t in left if not hard[t]]
        opens_eligible = sum(1 for t in eligible if opens[t])
        opens_recent = [opens[t] for t in least_recent if t in left]
        for target in targets:
            end = target["effective_horizon"]
            if position > end:
                continue
            achievable = opens_so_far + max_open_prefix(
                opens_eligible, len(eligible), opens_recent,
                max(0, min(guard, end) - position), end - position)
            if achievable < target["feasible"]:
                return True
        return False

    for position in range(1, n + 1):
        opens_so_far = sum(1 for t in queue if opens[t])
        if eligible_left == 0 and position <= guard:
            # Hard eligibility cannot fill a protected position: nonrecent
            # tracks are exhausted, so take the least recent, ties by race key
            # then id. Beyond the guard every remaining track competes again.
            pick = next(t for t in least_recent if t in remaining)
            lane, relax, protected, skipped = "flexible", "none", False, []
            fallback = {"remaining": len(remaining),
                        "r": fallback_r(model, tracks[pick], now)}
        else:
            fallback = None
            # Candidate B's reserved slots take the coverage lane; every other
            # position runs flexible unless a floor is at risk.
            lane = "coverage" if position in reserved else "flexible"
            pick, relax, skipped = take(lane)
            if pick is None:  # no eligible open claim for a reserved slot
                lane, (pick, relax, skipped) = "flexible", take("flexible")
            protected = False
            if method != "weights_only" and lane == "flexible" and not opens[pick] \
                    and floor_at_risk(position, opens_so_far, pick):
                cover = take("coverage")
                if cover[0] is not None:
                    lane, pick, relax, skipped = "coverage", *cover
                    protected = True

        queue.append(pick)
        artists.append(tracks[pick]["artist"])
        albums.append(tracks[pick]["album"])
        evidence.append({
            "position": position, "track_id": pick, "lane": lane,
            "diversity_relaxation": relax, "protection_triggered": protected,
            "hard_fallback": fallback, "alternatives": skipped,
            "claim_open": opens[pick], "race_key": race[pick][lane],
            "r_full": w[pick]["r_full"], "r_exposure": w[pick]["r_exposure"],
        })
        remaining.discard(pick)
        if not hard[pick]:
            eligible_left -= 1
            open_eligible_left -= int(opens[pick])

    achieved = [sum(1 for t in queue[:tg["effective_horizon"]] if opens[t]) for tg in targets]
    for tg, got in zip(targets, achieved):
        tg["achieved"] = got
        tg["relaxed"] = tg["feasible"] < tg["count"]
        tg["binding"] = ("request" if tg["feasible"] == tg["count"] else
                         "horizon" if tg["feasible"] == tg["effective_horizon"] else "available_open")
    floors_out = {"targets": targets, "applicable": method in ("candidate_a", "candidate_b"),
                  "satisfied": all(tg["achieved"] >= tg["feasible"] for tg in targets)}
    return Generation(method, unit_id, tuple(queue), tuple(evidence), floors_out,
                      {t: w[t] for t in ids}, _order_digest(method, unit_id, queue))
