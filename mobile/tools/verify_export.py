"""Independent verifier for a mobile-evidence/1 package (ticket 19).

Standard library only. Nothing here is imported from validation/ or from the
phone: queue order is re-derived from the archived draws and inputs, and
listening, routing and progress from the original observations, with this
file's own reading of the shared semantics. Agreement with the phone is
evidence; disagreement is a failed check. Parity with the committed fixtures is
a test of this file (mobile/tools/tests/test_verify_export.py), never an import.

    python mobile/tools/verify_export.py --package mobile/build/evidence/tracer.zip \
        --require-full --out mobile/build/reports/tracer-replay.json

Exit codes: 0 every requested available check passed; 2 corrupt or invalid
package; 3 unsupported required version; 4 requested full replay unavailable.
A valid history_only package passes the default verification, but the report
says full_queue_replay unavailable and names the ranges. algorithm_quality is
always not_established.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import zipfile
from pathlib import Path

EXIT_OK, EXIT_ERROR, EXIT_INVALID, EXIT_UNSUPPORTED, EXIT_UNAVAILABLE = 0, 1, 2, 3, 4

SUPPORTED = {
    "format_version": "mobile-evidence/1",
    "event_version": "event/1",
    "listening_version": "listening/3",
    "algorithm_version": "shuffle/2",
    "numeric_policy": "binary64-exposure-1e-9/2",
    "draws_version": "recorded-integers-and-binary64-keys/1",
}
KNOWN_EVENT_TYPES = {"observation", "epoch_started", "run_started", "queue_activated", "catalog_scanned",
                     "playback_failure", "health_gap"}
# A tracer package is small. These bounds stop a hostile archive before anything is held in memory.
MAX_MEMBERS = 2000
MAX_MEMBER_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024
MANIFEST = "manifest.json"

TIME_TOL = 1e-9      # seconds: delivered time and exposure
WEIGHT_TOL = 1e-12  # absolute: weights
DAY_MS = 86_400_000.0
MULT = {"less": 0.5, "neutral": 1.0, "liked": 1.5, "favorite": 2.0}
NO_DELIVERY = ("paused", "seeked", "buffering", "muted")
# The producer's own serialization digests are not part of the contract.
UNCOMPARED = ("sha256", "shadow_sha256")


class Unsupported(Exception):
    """A required version this verifier does not know. Never skip it."""


# ===========================================================================
# Structural comparison
# ===========================================================================

def compare(expected, actual, tol, path, problems):
    """Numbers within tol, booleans and null exactly, objects by the same keys, lists in order."""
    if isinstance(expected, bool) or isinstance(actual, bool) or expected is None or actual is None:
        if expected != actual:
            problems.append({"path": path, "expected": expected, "actual": actual})
    elif isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if abs(expected - actual) > tol:
            problems.append({"path": path, "expected": expected, "actual": actual})
    elif isinstance(expected, dict) and isinstance(actual, dict):
        if set(expected) != set(actual):
            problems.append({"path": path, "keys_expected": sorted(expected), "keys_actual": sorted(actual)})
        for key in sorted(set(expected) & set(actual)):
            compare(expected[key], actual[key], tol, f"{path}.{key}", problems)
    elif isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            problems.append({"path": path, "len_expected": len(expected), "len_actual": len(actual)})
        for i, (x, y) in enumerate(zip(expected, actual)):
            compare(x, y, tol, f"{path}[{i}]", problems)
    elif expected != actual:
        problems.append({"path": path, "expected": expected, "actual": actual})


# ===========================================================================
# Generation, re-derived from archived draws and inputs
# ===========================================================================

def hex_to_float(text: str) -> float:
    return float.fromhex(text)


def elapsed_days(now, then):
    return None if then is None else max(0.0, (now - then) / DAY_MS)


def soft_recency(model, days, listens):
    by_time = None if days is None else max(0.0, 1.0 - days / 7.0)
    by_count = None if listens is None else max(0.0, 1.0 - listens / 30.0)
    if model == "time_only":
        return by_time
    if model == "count_only":
        return by_count
    return None if by_time is None or by_count is None else min(by_time, by_count)


def is_hard_recent(model, view, now):
    """Excluded from the protected first positions until 7 days OR 30 listens release it."""
    if view["last_listen_ms"] is None:
        return False
    days = elapsed_days(now, view["last_listen_ms"])
    listens = view["listens_ago"]
    if model == "time_only":
        return days < 7.0
    if model == "count_only":
        return listens < 30
    return days < 7.0 and listens < 30


def track_weights(model, view, now):
    days = elapsed_days(now, view["last_listen_ms"])
    span = None if view["listens_ago"] is None else 7.0 * view["listens_ago"] / 30.0
    if days is None:
        age = 1460.0  # never listened: a special age with no recency penalty
    else:
        age = min({"hybrid": max(days, span), "time_only": days, "count_only": span}[model], 730.0)
    base = (1.0 + 0.55 * math.log1p(age / 7.0)) * (1.18 if view["claim_open"] else 1.0)
    r_full = soft_recency(model, days, view["listens_ago"])
    r_exposure = soft_recency(model, elapsed_days(now, view["exposure_ms"]), view["exposure_listens_ago"])
    soft = 1.0
    if r_full is not None:
        soft = min(soft, max(0.05, 1.0 - 0.95 * r_full))
    if r_exposure is not None:
        soft = min(soft, max(0.05, 1.0 - 0.475 * r_exposure))
    return {"age_days": age, "base": base, "soft": soft, "coverage": base * soft,
            "flexible": base * soft * MULT[view["preference"]], "r_full": r_full, "r_exposure": r_exposure}


def least_recent_r(model, view, now):
    r = soft_recency(model, elapsed_days(now, view["last_listen_ms"]), view["listens_ago"])
    return 0.0 if r is None else r


def max_open_in_prefix(remaining, opens, hard, recent_order, guarded, total):
    """A constructive bound: lay out the prefix that shows the most open claims.

    The first `guarded` positions may only take non-recent tracks or, once those
    run out, recent tracks in least-recent order. Everything else competes.
    """
    if total <= 0:
        return 0
    g = min(max(guarded, 0), total)
    eligible = sorted((t for t in remaining if not hard[t]), key=lambda t: not opens[t])
    recent = [t for t in recent_order if t in remaining]
    prefix = []
    while len(prefix) < g and (eligible or recent):
        prefix.append(eligible.pop(0) if eligible else recent.pop(0))
    placed = set(prefix)
    rest = sorted((t for t in remaining if t not in placed), key=lambda t: not opens[t])
    prefix.extend(rest[: total - len(prefix)])
    return sum(1 for t in prefix if opens[t])


def _plain_evidence(order):
    return [{"position": i + 1, "track_id": t, "lane": "flexible", "diversity_relaxation": "none",
             "protection_triggered": False, "hard_fallback": None, "alternatives": [], "claim_open": None,
             "race_key": None, "r_full": None, "r_exposure": None} for i, t in enumerate(order)]


def regenerate(snap, method, tape, config):
    """One queue from a pool snapshot and its recorded draws. Reads keys and integers only."""
    if tape.get("draws_version") != SUPPORTED["draws_version"]:
        raise Unsupported(f"draws_version {tape.get('draws_version')!r}")
    model = config["recency"]
    floors = [tuple(f) for f in config["floors"]]
    tracks, now = snap["tracks"], snap["now_ms"]
    ids = sorted(tracks)
    n = len(ids)
    keys = {t: {lane: hex_to_float(v) for lane, v in lanes.items()} for t, lanes in tape["race_keys"].items()}

    if method == "fresh_uniform":
        order = list(ids)
        choices = tape["fisher_yates"]
        if len(choices) != max(0, n - 1):
            raise ValueError("fisher-yates needs one recorded choice per swap")
        for i in range(n - 1, 0, -1):
            j = choices[n - 1 - i]
            if not 0 <= j <= i:
                raise ValueError("fisher-yates choice out of range")
            order[i], order[j] = order[j], order[i]
        return {"order": order, "evidence": _plain_evidence(order), "weights": {}}
    if method == "oldest_first":
        tie = {t: hex_to_float(v) for t, v in tape["tie_keys"].items()}

        def age_key(t):
            last = tracks[t]["last_listen_ms"]
            return (0, 0, tie[t], t) if last is None else (1, last, tie[t], t)

        order = sorted(ids, key=age_key)
        return {"order": order, "evidence": _plain_evidence(order), "weights": {}}

    opens = {t: tracks[t]["claim_open"] for t in ids}
    hard = {t: is_hard_recent(model, tracks[t], now) for t in ids}
    weights = {t: track_weights(model, tracks[t], now) for t in ids}
    lanes = ("flexible", "coverage") if method in ("candidate_a", "candidate_b") else ("flexible",)
    rank = {lane: sorted(ids, key=lambda t: (keys[t][lane], t)) for lane in lanes}
    recent_order = sorted((t for t in ids if hard[t]),
                          key=lambda t: (least_recent_r(model, tracks[t], now), keys[t]["flexible"], t))

    targets = []
    for horizon, count in floors:
        h = min(horizon, n)
        bound = max_open_in_prefix(set(ids), opens, hard, recent_order, min(30, h), h)
        targets.append({"horizon": horizon, "count": count, "effective_horizon": h, "available_open": bound,
                        "feasible": min(count, h, n, bound)})

    reserved = set()
    if method == "candidate_b":
        (h1, _, t1), (h2, _, t2) = [(x["effective_horizon"], x["count"], x["feasible"]) for x in targets]
        first_block = max(t1, t2 - (h2 - h1))
        reserved = set(tape["reserved"]["first"][:first_block]) | set(tape["reserved"]["second"][:t2 - first_block])

    def clashes(t, artists, albums, use_artist=True, use_album=True):
        artist, album = tracks[t]["artist"], tracks[t]["album"]
        artist_clash = use_artist and bool(artist) and artist in artists[-3:]
        album_clash = use_album and bool(album) and album in albums[-5:]
        return artist_clash, album_clash

    def candidates(lane, position, remaining):
        for t in rank[lane]:
            if t not in remaining or (position <= 30 and hard[t]):
                continue
            if lane == "coverage" and not opens[t]:
                continue
            yield t

    def pick(lane, position, remaining, artists, albums):
        pool = list(candidates(lane, position, remaining))
        passed = []
        for t in pool:
            artist_clash, album_clash = clashes(t, artists, albums)
            if not artist_clash and not album_clash:
                break
            if len(passed) < 3:
                passed.append(t)
        clean = [t for t in pool if not any(clashes(t, artists, albums))]
        album_first = [t for t in pool if not clashes(t, artists, albums, use_album=False)[0]]
        for relaxation, tier in (("none", clean), ("album", album_first), ("artist", pool)):
            if tier:
                return tier[0], relaxation, passed
        return None, "none", passed

    def floor_at_risk(position, opens_so_far, remaining, taken):
        left = remaining - {taken}
        for target in targets:
            end = target["effective_horizon"]
            if position > end:
                continue
            bound = opens_so_far + max_open_in_prefix(left, opens, hard, recent_order,
                                                      max(0, min(30, end) - position), end - position)
            if bound < target["feasible"]:
                return True
        return False

    remaining = set(ids)
    order, artists, albums, evidence = [], [], [], []
    for position in range(1, n + 1):
        opens_so_far = sum(1 for t in order if opens[t])
        fallback = None
        if position <= 30 and all(hard[t] for t in remaining):
            chosen = next(t for t in recent_order if t in remaining)
            lane, relaxation, protection, passed = "flexible", "none", False, []
            fallback = {"remaining": len(remaining), "r": least_recent_r(model, tracks[chosen], now)}
        else:
            lane = "coverage" if position in reserved else "flexible"
            chosen, relaxation, passed = pick(lane, position, remaining, artists, albums)
            if chosen is None:
                lane, (chosen, relaxation, passed) = "flexible", pick("flexible", position, remaining, artists, albums)
            protection = False
            if method != "weights_only" and lane == "flexible" and not opens[chosen] \
                    and floor_at_risk(position, opens_so_far, remaining, chosen):
                cover, cover_relaxation, cover_passed = pick("coverage", position, remaining, artists, albums)
                if cover is not None:
                    lane, chosen, relaxation, protection, passed = "coverage", cover, cover_relaxation, True, cover_passed
        order.append(chosen)
        artists.append(tracks[chosen]["artist"])
        albums.append(tracks[chosen]["album"])
        remaining.discard(chosen)
        evidence.append({"position": position, "track_id": chosen, "lane": lane,
                         "diversity_relaxation": relaxation, "protection_triggered": protection,
                         "hard_fallback": fallback, "alternatives": passed, "claim_open": opens[chosen],
                         "race_key": keys[chosen][lane], "r_full": weights[chosen]["r_full"],
                         "r_exposure": weights[chosen]["r_exposure"]})

    if method in ("candidate_a", "candidate_b"):
        for target in targets:
            got = sum(1 for t in order[: target["effective_horizon"]] if opens[t])
            target["achieved"] = got
            target["relaxed"] = target["feasible"] < target["count"]
            target["binding"] = ("request" if target["feasible"] == target["count"]
                                 else "horizon" if target["feasible"] == target["effective_horizon"]
                                 else "available_open")
    return {"order": order, "evidence": evidence, "weights": weights, "targets": targets}


def order_digest(method, unit_id, order):
    body = json.dumps({"method": method, "algorithm_version": SUPPORTED["algorithm_version"], "unit_id": unit_id,
                       "order": order}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


# ===========================================================================
# Listening, routing and progress, derived from the observations
# ===========================================================================

class Listening:
    """Pools, claims, the open encounter and queues, rebuilt from the observations alone.

    Every meaningful exposure, qualification and direct-credit increment is kept
    as an immutable fact so a later routing change can be applied to saved
    listening without recomputing a qualification.
    """

    def __init__(self, tracks, pools, policy, claim_policy):
        if claim_policy not in ("full_authorized_only", "source_only"):
            raise ValueError("unknown claim policy")
        self.claim_policy = claim_policy
        self.meta = {t: dict(m) for t, m in tracks.items()}
        for m in self.meta.values():
            if m["preference"] not in MULT or not m["duration_seconds"] > 0:
                raise ValueError("a track needs a known preference and a positive duration")
        self.declared = [(p["pool_id"], p["kind"], list(p["members"])) for p in pools]
        self.policy = self._policy(policy)
        self.epoch = 0
        self.clock = 0
        self.ordinal = 0
        self.seq = 0
        self.enc = None
        self.queues = {}
        self.facts = [("policy", 0, self.policy, 0)]
        self.pools = {}
        for pool_id, kind, members in self.declared:
            self.pools[pool_id] = {"kind": kind, "members": [], "cycle": 1, "counter": 0, "dormant": False,
                                   "last": {}, "qlast": {}, "exp": {}, "qexp": {}, "credit": {},
                                   "claim": {}, "opened": {}, "stone": {}}
            self._add(pool_id, members, [])

    @staticmethod
    def _policy(raw):
        if not isinstance(raw, dict) or set(raw) != {"general", "overrides"}:
            raise ValueError("a policy needs general and overrides")
        general = raw["general"]
        if set(general) != {"all_songs", "playlists"} or any(v not in ("none", "partial", "full") for v in general.values()):
            raise ValueError("unknown general route")
        kept = []
        for o in raw["overrides"]:
            if set(o) != {"source", "destination", "mode"}:
                raise ValueError("an override needs source, destination and mode")
            if o["mode"] == "inherit":
                continue
            if o["mode"] not in ("none", "partial", "full"):
                raise ValueError("unknown override mode")
            if o["source"] == o["destination"]:
                raise ValueError("a pool's own listening is direct, not a route")
            kept.append({"source": o["source"], "destination": o["destination"], "mode": o["mode"]})
        return {"general": {"all_songs": general["all_songs"], "playlists": general["playlists"]}, "overrides": kept}

    def route(self, policy, source, dest):
        if source == dest:
            return "full"
        for o in policy["overrides"]:
            if o["source"] == source and o["destination"] == dest:
                return o["mode"]
        return policy["general"]["all_songs" if self.pools[dest]["kind"] == "all_songs" else "playlists"]

    # -- membership and claims ---------------------------------------------

    def _add(self, pid, ids, events):
        P = self.pools[pid]
        for t in ids:
            if t in P["members"]:
                continue
            if not P["members"] and P["dormant"]:
                P["cycle"] += 1
                P["dormant"] = False
            stone = P["stone"].pop(t, None)
            if stone and stone[0] == P["cycle"]:
                P["claim"][t], P["opened"][t] = stone[1], stone[2]
                events.append({"type": "claim_restored", "dest": pid, "track_id": t, "status": stone[1]})
            else:
                P["claim"][t], P["opened"][t] = "open", self.seq
                if t not in P["last"]:
                    P["last"][t] = P["qlast"][t] = P["exp"][t] = P["qexp"][t] = None
                P["credit"][t] = 0.0
                events.append({"type": "claim_opened", "dest": pid, "track_id": t})
            P["members"].append(t)

    def _remove(self, pid, ids, events):
        P = self.pools[pid]
        for t in ids:
            if t not in P["members"]:
                continue
            P["members"].remove(t)
            status, opened = P["claim"].pop(t), P["opened"].pop(t)
            P["stone"][t] = (P["cycle"], status, opened)
            events.append({"type": "claim_cancelled", "dest": pid, "track_id": t, "was": status})
        if not P["members"]:
            P["dormant"] = True
        else:
            self._rollover(pid, events)

    def _rollover(self, pid, events):
        P = self.pools[pid]
        if not P["members"] or any(P["claim"][t] == "open" for t in P["members"]):
            return
        P["cycle"] += 1
        P["stone"].clear()
        for t in P["members"]:
            P["claim"][t], P["opened"][t] = "open", self.seq
            P["credit"][t] = 0.0
        events.append({"type": "cycle_rollover", "dest": pid, "cycle": P["cycle"]})

    # -- listening effects ----------------------------------------------------

    def _partial(self, pid, t, now):
        P = self.pools[pid]
        P["exp"][t], P["qexp"][t] = now, P["counter"]

    def _full(self, pid, t, now, events, imported=False):
        P = self.pools[pid]
        P["last"][t] = now
        P["qlast"][t] = P["counter"] + 1
        P["counter"] += 1
        if imported and self.claim_policy == "source_only":
            return
        P["credit"][t] = 0.0
        if P["claim"][t] == "open":
            P["claim"][t] = "closed"
            events.append({"type": "claim_closed", "dest": pid, "track_id": t})
        self._rollover(pid, events)

    def _fan_out(self, source, t, now, route, events, partial_only, seen):
        for dest in sorted(self.pools):
            if dest == source or t not in self.pools[dest]["members"]:
                continue
            mode = route(source, dest)
            if partial_only:
                mode = "partial" if mode in ("partial", "full") else "none"
            if mode == "none" or (mode == "partial" and dest in seen):
                continue
            events.append({"type": "dest_effect", "dest": dest, "track_id": t, "effect": mode,
                           "replaces": "partial" if dest in seen else None})
            if dest not in seen:
                seen.add(dest)
            if mode == "full":
                self._full(dest, t, now, events, imported=True)
            else:
                self._partial(dest, t, now)

    def _meaningful(self, t, pid, now, route, events, seen):
        self._partial(pid, t, now)
        events.append({"type": "meaningful_exposure", "track_id": t, "source": pid})
        self._fan_out(pid, t, now, route, events, True, seen)

    def _qualified(self, t, pid, now, route, events, how, seen):
        self._full(pid, t, now, events)
        self.ordinal += 1
        events.append({"type": "qualified", "track_id": t, "source": pid, "how": how})
        self._fan_out(pid, t, now, route, events, False, seen)

    def _deliver(self, seconds, now, events):
        e = self.enc
        e["countable"] += seconds
        t, pid = e["track_id"], e["source_pool"]
        P = self.pools[pid]
        duration = self.meta[t]["duration_seconds"]
        if duration < 30.0 or e["qualified"]:
            return
        if e["countable"] >= 30.0 - TIME_TOL:
            e["reached"] = True
        if e["reached"]:
            step = e["countable"] - e["given"]
            P["credit"][t] += step
            self.facts.append(("credit", self.seq, pid, t, step))
            e["given"] = e["countable"]
        if e["reached"] and not e["fired"] and P["claim"][t] == "open":
            e["fired"], e["meaningful_ms"] = True, now
            self.facts.append(("meaningful", self.seq, e["id"], t, pid, now, e["policy"]))
            self._meaningful(t, pid, now, lambda s, d: self.route(e["policy"], s, d), events, e["seen"])
        threshold = max(30.0, min(240.0, duration / 2.0))
        if P["credit"][t] >= threshold - TIME_TOL:
            e["qualified"], e["qualified_ms"] = True, now
            self.facts.append(("qualified", self.seq, e["id"], t, pid, now, "threshold", e["policy"]))
            self._qualified(t, pid, now, lambda s, d: self.route(e["policy"], s, d), events, "threshold", e["seen"])

    def _advance(self, position, now, events, playing, flags):
        e = self.enc
        moved = max(0.0, position - e["position"])
        if moved > 0 and playing and not any(flags):
            self._deliver(moved, now, events)
        e["position"] = position

    # -- saved-history application --------------------------------------------

    def _scope(self, supplied, replacement):
        if supplied is None:
            routes = [[s, d] for s in sorted(self.pools) for d in sorted(self.pools)
                      if s != d and self.route(self.policy, s, d) != self.route(replacement, s, d)]
            supplied = {"routes": routes, "start_seq": 0, "end_seq": self.seq}
        if not isinstance(supplied, dict) or set(supplied) != {"routes", "start_seq", "end_seq"}:
            raise ValueError("a history scope needs routes and a half-open action range")
        lo, hi = supplied["start_seq"], supplied["end_seq"]
        if type(lo) is not int or type(hi) is not int or not 0 <= lo <= hi <= self.seq:
            raise ValueError("the history range must be saved action ordinals")
        for r in supplied["routes"]:
            if not isinstance(r, list) or len(r) != 2 or r[0] == r[1] or any(p not in self.pools for p in r):
                raise ValueError("history routes must name distinct existing pools")
        return {"routes": [list(r) for r in sorted({tuple(r) for r in supplied["routes"]})], "start_seq": lo, "end_seq": hi}

    def reproject(self, scope, policy):
        """Replays the immutable facts in order; each fact takes the latest saved application that covers it."""
        shadow = Listening({t: dict(m) for t, m in self.meta.items()},
                           [{"pool_id": p, "kind": k, "members": m} for p, k, m in self.declared], self.policy, self.claim_policy)
        applications = [(f[2], f[3]) for f in self.facts if f[0] == "history"] + [(scope, policy)]
        touched = {}
        for fact in self.facts:
            if fact[1] >= self.seq or fact[0] not in ("member", "credit", "meaningful", "qualified"):
                continue
            shadow.seq = fact[1]
            if fact[0] == "member":
                shadow._remove(fact[2], fact[4], [])
                shadow._add(fact[2], fact[3], [])
            elif fact[0] == "credit":
                shadow.pools[fact[2]]["credit"][fact[3]] += fact[4]
            else:
                # ("meaningful"|"qualified", seq, encounter, track, pool, at, [how,] the encounter's own policy)
                ordinal, encounter, t, pid, at, own = (fact[1:6] + fact[-1:])
                seen = touched.setdefault(encounter, set())

                def route(s, d, own=own, ordinal=ordinal):
                    # The saved range is over action ordinals, never over times.
                    chosen = own
                    for selection, replacement in applications:
                        if selection["start_seq"] <= ordinal < selection["end_seq"] and [s, d] in selection["routes"]:
                            chosen = replacement
                    return shadow.route(chosen, s, d)

                if fact[0] == "meaningful":
                    shadow._meaningful(t, pid, at, route, [], seen)
                else:
                    shadow._qualified(t, pid, at, route, [], "threshold", seen)
        chosen_destinations = {r[1] for r in scope["routes"]}
        return {pid: (pool if pid in chosen_destinations else json.loads(json.dumps(self.pools[pid])))
                for pid, pool in shadow.pools.items()}

    # -- one observation ------------------------------------------------------

    def step(self, action, order=None, digest=None):
        self.clock = action["at_ms"] if action.get("at_ms") is not None else self.clock
        op = action["op"]
        events = []
        if op == "start":
            if self.enc is not None and not self.enc["ended"]:
                raise ValueError("an encounter is already open")
            source, t = action["source_pool"], action["track_id"]
            if source not in self.pools or t not in self.pools[source]["members"]:
                raise ValueError("an encounter needs its track in its explicit source pool")
            provenance = action.get("provenance", "queue")
            if provenance not in ("queue", "manual", "replay", "repeat"):
                raise ValueError("unknown provenance")
            self.enc = {"id": action["encounter_id"], "track_id": t, "source_pool": source, "provenance": provenance,
                        "entry": action.get("queue_entry_id"), "policy_epoch": self.epoch, "policy": self.policy,
                        "started_ms": self.clock, "countable": 0.0, "position": 0.0, "given": 0.0, "reached": False,
                        "fired": False, "qualified": False, "meaningful_ms": None, "qualified_ms": None,
                        "seen": set(), "ended": False}
            events.append({"type": "encounter_started", "encounter_id": self.enc["id"], "track_id": t, "source": source})
        elif op == "checkpoint":
            self._open(action["encounter_id"])
            self._advance(float(action["position_seconds"]), self.clock, events, action.get("playing", True),
                          [k for k in NO_DELIVERY if action.get(k, False)])
        elif op == "end":
            e = self._open(action["encounter_id"])
            stop = e["position"] if action.get("final_position_seconds") is None else float(action["final_position_seconds"])
            if stop > e["position"]:
                self._advance(stop, self.clock, events, True, [])
            duration = self.meta[e["track_id"]]["duration_seconds"]
            if (duration < 30.0 and not e["qualified"] and action.get("reason") == "natural_completion"
                    and action.get("natural_end", False) and not action.get("seek_to_end", False)
                    and e["countable"] >= duration - TIME_TOL):
                e["qualified"], e["qualified_ms"] = True, self.clock
                self.facts.append(("qualified", self.seq, e["id"], e["track_id"], e["source_pool"], self.clock,
                                   "natural_end", e["policy"]))
                self._qualified(e["track_id"], e["source_pool"], self.clock,
                                lambda s, d: self.route(e["policy"], s, d), events, "natural_end", e["seen"])
            e["ended"] = True
            events.append({"type": "encounter_ended", "encounter_id": e["id"], "countable_seconds": e["countable"],
                           "reason": action.get("reason")})
        elif op == "shuffle":
            if order is None or action["pool"] not in self.pools:
                raise ValueError("a shuffle needs a generated order and an existing pool")
            qid = f"q{self.seq}"
            self.queues[action["pool"]] = {
                "queue_id": qid, "pool_id": action["pool"], "method": action["method"], "unit_id": action["unit_id"],
                "generation_digest": digest,
                "entries": [{"entry_id": f"{action['unit_id']}:{k + 1}", "track_id": t, "explicit": False}
                            for k, t in enumerate(order)]}
            self.facts.append(("shuffle", self.seq, action["unit_id"], digest))
            events.append({"type": "queue_generated", "queue_id": qid, "pool": action["pool"], "digest": digest})
        elif op == "queue_edit":
            if action["pool"] not in self.queues:
                raise ValueError("no active queue for that pool")
            queue = self.queues[action["pool"]]
            entries = queue["entries"]
            kind = action["action"]
            if kind == "remove" and self.enc is not None and not self.enc["ended"] and self.enc["entry"] == action["entry_id"]:
                raise ValueError("the entry being played cannot be removed")
            if kind == "add":
                index = len(entries)
                if action.get("after_entry_id") is not None:
                    index = next(i for i, x in enumerate(entries) if x["entry_id"] == action["after_entry_id"]) + 1
                entries.insert(index, {"entry_id": action["entry_id"], "track_id": action["track_id"], "explicit": True})
            elif kind == "remove":
                entries.remove(next(x for x in entries if x["entry_id"] == action["entry_id"]))
            elif kind == "move":
                index = action["to_index"]
                if type(index) is not int or not 0 <= index < len(entries):
                    raise ValueError("move index out of range")
                entries.insert(index, entries.pop(next(i for i, x in enumerate(entries) if x["entry_id"] == action["entry_id"])))
            else:
                raise ValueError(f"unknown queue edit {kind!r}")
            events.append({"type": "queue_edited", "queue_id": queue["queue_id"], "action": kind, "entry_id": action["entry_id"]})
        elif op == "membership":
            removing = action.get("remove", [])
            if self.enc is not None and not self.enc["ended"] and action["pool"] == self.enc["source_pool"] \
                    and self.enc["track_id"] in removing:
                raise ValueError("the playing track cannot leave its source pool mid-encounter")
            self._remove(action["pool"], removing, events)
            self._add(action["pool"], action.get("add", []), events)
            self.facts.append(("member", self.seq, action["pool"], list(action.get("add", [])), list(removing)))
        elif op == "preference":
            if action["preference"] not in MULT:
                raise ValueError("unknown preference")
            self.meta[action["track_id"]]["preference"] = action["preference"]
            events.append({"type": "preference_set", "track_id": action["track_id"], "preference": action["preference"]})
        elif op == "policy":
            replacement = self._policy(action["policy"])
            for o in replacement["overrides"]:
                if o["source"] not in self.pools or o["destination"] not in self.pools:
                    raise ValueError("an override names two existing pools")
            shadow = None
            if action.get("apply_history", False):
                if self.enc is not None and not self.enc["ended"]:
                    raise ValueError("saved history cannot be applied during an open encounter")
                scope = self._scope(action.get("history_scope"), replacement)
                shadow = self.reproject(scope, replacement)
            elif "history_scope" in action:
                raise ValueError("history_scope requires apply_history")
            self.policy = replacement
            self.epoch += 1
            self.facts.append(("policy", self.seq, self.policy, self.epoch))
            events.append({"type": "policy_set", "epoch": self.epoch})
            if shadow is not None:
                self.pools = shadow
                self.facts.append(("history", self.seq, scope, replacement))
                checksum = hashlib.sha256(json.dumps(shadow, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                events.append({"type": "history_applied", "cutoff": self.seq, "scope": scope, "shadow_sha256": checksum})
        elif op == "reload":
            # A round trip of the derived state changes nothing; this derivation holds no separate copy to lose.
            events.append({"type": "state_reloaded", "sha256": "0" * 64, "unchanged": True})
        elif op == "tracks_upserted":
            # Catalog metadata: new tracks appear with the neutral preference; an existing track's history never moves.
            for t in action["tracks"]:
                if t["preference"] not in MULT or not t["duration_seconds"] > 0:
                    raise ValueError("a track needs a known preference and a positive duration")
                if t["track_id"] not in self.meta:
                    self.meta[t["track_id"]] = {"artist": t["artist"], "album": t["album"],
                                                "duration_seconds": float(t["duration_seconds"]), "preference": t["preference"]}
        else:
            raise Unsupported(f"observation {op!r}")
        self.seq += 1
        return events

    def _open(self, encounter_id):
        e = self.enc
        if e is None or e["id"] != encounter_id or e["ended"]:
            raise ValueError("no open encounter with that id")
        return e

    # -- views ---------------------------------------------------------------

    def snapshot(self, pool_id):
        P = self.pools[pool_id]
        tracks = {}
        for t in sorted(P["members"]):
            m = self.meta[t]
            tracks[t] = {"artist": m["artist"], "album": m["album"], "preference": m["preference"],
                         "last_listen_ms": P["last"][t],
                         "listens_ago": None if P["qlast"][t] is None else P["counter"] - P["qlast"][t],
                         "exposure_ms": P["exp"][t],
                         "exposure_listens_ago": None if P["qexp"][t] is None else P["counter"] - P["qexp"][t],
                         "claim_open": P["claim"][t] == "open"}
        return {"pool_id": pool_id, "now_ms": self.clock, "cycle": P["cycle"], "tracks": tracks}

    def view(self):
        pools = {}
        for pid, P in self.pools.items():
            pools[pid] = {"pool_id": pid, "kind": P["kind"], "members": list(P["members"]), "cycle": P["cycle"],
                          "counter": P["counter"], "dormant": P["dormant"],
                          "tracks": {t: {"last_listen_ms": P["last"][t], "q_at_listen": P["qlast"][t],
                                         "exposure_ms": P["exp"][t], "q_at_exposure": P["qexp"][t],
                                         "credit": P["credit"][t]} for t in sorted(P["last"])},
                          "claims": {t: {"status": P["claim"][t], "opened_seq": P["opened"][t]} for t in sorted(P["claim"])},
                          "tombstones": {t: {"cycle": s[0], "status": s[1], "opened_seq": s[2]}
                                         for t, s in sorted(P["stone"].items())}}
        enc = None
        e = self.enc
        if e is not None:
            enc = {"encounter_id": e["id"], "track_id": e["track_id"], "source_pool": e["source_pool"],
                   "provenance": e["provenance"], "queue_entry_id": e["entry"], "policy_epoch": e["policy_epoch"],
                   "policy": e["policy"], "started_ms": e["started_ms"], "countable_seconds": e["countable"],
                   "last_position_seconds": e["position"], "credit_given": e["given"],
                   "reached_exposure": e["reached"], "meaningful_fired": e["fired"], "qualified": e["qualified"],
                   "meaningful_ms": e["meaningful_ms"], "qualified_ms": e["qualified_ms"],
                   "partial_dests": sorted(e["seen"]), "ended": e["ended"]}
        return {"policy": self.policy, "policy_epoch": self.epoch, "clock_ms": self.clock,
                "source_ordinal": self.ordinal, "queues": self.queues, "encounter": enc, "pools": pools}


# ===========================================================================
# Package verification
# ===========================================================================

def read_package(path: Path):
    """Safe member bytes of the ZIP. Rejects escapes, duplicates and excessive expansion."""
    problems = []
    members = {}
    if not zipfile.is_zipfile(path):
        return None, [f"{path} is not a ZIP package"]
    total = 0
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        if len(infos) > MAX_MEMBERS:
            problems.append(f"{len(infos)} members exceed the limit of {MAX_MEMBERS}")
        for info in infos:
            name = info.filename
            if info.is_dir():
                continue
            unsafe = (name.startswith("/") or "\\" in name or re.match(r"^[A-Za-z]:", name)
                      or any(part in ("..", "") for part in name.split("/")))
            if unsafe:
                problems.append(f"unsafe member path {name!r}")
                continue
            if name in members:
                problems.append(f"duplicate member path {name!r}")
                continue
            if info.file_size > MAX_MEMBER_BYTES:
                problems.append(f"member {name!r} expands to {info.file_size} bytes, above the limit")
                continue
            if info.compress_size > 0 and info.file_size / info.compress_size > 1000:
                problems.append(f"member {name!r} expands more than 1000 times")
                continue
            total += info.file_size
            if total > MAX_TOTAL_BYTES:
                problems.append("the package expands beyond the total size limit")
                break
            members[name] = archive.read(info)
    return members, problems


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def verify(path: Path, require_full: bool) -> dict:
    report = {"schema": "verify-export/1", "package": str(path), "ok": False, "exit_code": EXIT_ERROR,
              "integrity": {"status": "failed", "problems": []}, "queue": {"status": "not_checked", "queues": []},
              "history": {"status": "not_checked", "problems": [], "encounters": [], "transition_counts": {}},
              "progress": {}, "full_queue_replay": "available", "unavailable_ranges": [], "gaps": [],
              "algorithm_quality": "not_established"}

    members, problems = read_package(path)
    if members is None or problems or MANIFEST not in members:
        report["integrity"]["problems"] = problems + ([] if MANIFEST in members else [f"{MANIFEST} is missing"])
        report["exit_code"] = EXIT_INVALID
        return report

    try:
        manifest = json.loads(members[MANIFEST].decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        report["integrity"]["problems"] = [f"{MANIFEST} is not UTF-8 JSON: {exc}"]
        report["exit_code"] = EXIT_INVALID
        return report

    # Required versions: an unknown one is unsupported, never skipped.
    unsupported = [f"{key} {manifest.get(key)!r} (this verifier reads {want!r})"
                   for key, want in SUPPORTED.items() if manifest.get(key) != want]
    if unsupported:
        report["integrity"]["problems"] = unsupported
        report["integrity"]["status"] = "unsupported"
        report["exit_code"] = EXIT_UNSUPPORTED
        return report

    listed = {c["path"]: c for c in manifest.get("components", [])}
    if len(listed) != len(manifest.get("components", [])):
        problems.append("a component path is listed twice")
    for name, data in members.items():
        if name == MANIFEST:
            continue
        component = listed.get(name)
        if component is None:
            problems.append(f"member {name!r} is not a manifest component")
        elif component["sha256"] != sha256(data) or component["bytes"] != len(data):
            problems.append(f"member {name!r} does not match its declared checksum or length")
    for name in listed:
        if name not in members:
            problems.append(f"declared component {name!r} is missing")
    for required in ("events.jsonl", "catalog.json"):
        if required not in members:
            problems.append(f"{required} is missing")
    if manifest.get("algorithm_quality") != "not_established":
        problems.append("a package cannot claim algorithm quality")
    report["integrity"] = {"status": "passed" if not problems else "failed", "problems": problems}
    if problems:
        report["exit_code"] = EXIT_INVALID
        return report

    try:
        # Queues first: the observations bind queue units by their derived order and digest.
        verify_queues(members, report)
        history_ok = verify_events_and_history(members, manifest, report)
    except Unsupported as exc:
        report["exit_code"] = EXIT_UNSUPPORTED
        report["history"]["problems"].append(f"unsupported: {exc}")
        report["history"]["status"] = "unsupported"
        return report
    except (KeyError, ValueError, TypeError, StopIteration) as exc:
        report["exit_code"] = EXIT_INVALID
        report["history"]["problems"].append(f"the observations cannot be derived: {exc.__class__.__name__}: {exc}")
        report["history"]["status"] = "failed"
        return report

    unavailable = [r for r in manifest.get("sequence_ranges", []) if r["replay_capability"] != "full_queue"]
    report["unavailable_ranges"] = unavailable
    report["full_queue_replay"] = "unavailable" if unavailable else "available"
    report["gaps"] = manifest.get("known_gaps", [])
    history_only = any(r["replay_capability"] == "history_only" for r in unavailable)

    if report["queue"]["status"] == "failed":
        report["exit_code"] = EXIT_INVALID
        return report
    if not history_ok:
        report["exit_code"] = EXIT_INVALID
        return report
    report["ok"] = True
    if require_full and history_only:
        report["ok"] = False
        report["exit_code"] = EXIT_UNAVAILABLE
    else:
        report["exit_code"] = EXIT_OK
    return report


def verify_events_and_history(members, manifest, report) -> bool:
    """Sequence integrity, then listening, routing and progress from the observations."""
    integrity = report["integrity"]["problems"]
    history = report["history"]
    catalog = json.loads(members["catalog.json"].decode("utf-8"))
    tracks = {t["track_id"]: {"artist": t.get("artist") or "", "album": t.get("album") or "",
                              "duration_seconds": float(t["duration_seconds"]),
                              "preference": t.get("preference", "neutral")} for t in catalog["tracks"]}
    if catalog.get("listening_version") not in (None, SUPPORTED["listening_version"]):
        raise Unsupported(f"catalog listening_version {catalog.get('listening_version')!r}")

    events = []
    seen_ids = set()
    for number, line in enumerate(members["events.jsonl"].decode("utf-8").splitlines(), 1):
        if not line.strip():
            integrity.append(f"events.jsonl line {number} is blank")
            continue
        event = json.loads(line)
        problems_before = len(integrity)
        for key in ("event_id", "sequence", "type", "type_version", "observed_utc_ms", "logical_ms", "run_id",
                    "epoch_id", "installation_id", "payload"):
            if key not in event:
                integrity.append(f"events.jsonl line {number} lacks {key}")
        if len(integrity) != problems_before:
            continue
        if event["type_version"] != SUPPORTED["event_version"]:
            raise Unsupported(f"event type_version {event['type_version']!r} at sequence {event['sequence']}")
        if event["type"] not in KNOWN_EVENT_TYPES:
            raise Unsupported(f"event type {event['type']!r} at sequence {event['sequence']}")
        if event["epoch_id"] != manifest["epoch_id"] or event["installation_id"] != manifest["installation_id"]:
            integrity.append(f"sequence {event['sequence']} names another epoch or installation")
        if event["event_id"] in seen_ids:
            integrity.append(f"event id {event['event_id']!r} is used twice")
        seen_ids.add(event["event_id"])
        events.append(event)

    ranges = manifest.get("sequence_ranges", [])
    covered = []
    for span in ranges:
        covered.extend(range(int(span["first_sequence"]), int(span["last_sequence"]) + 1))
    if [e["sequence"] for e in events] != covered:
        integrity.append("the events do not tile the declared sequence ranges in order without gaps")
    gaps = {(int(g["after_sequence"]), int(g["before_sequence"])) for g in manifest.get("known_gaps", [])}
    sequences = [e["sequence"] for e in events]
    for before, after in zip(sequences, sequences[1:]):
        if after - before > 1 and (before, after) not in gaps:
            integrity.append(f"sequence jumps from {before} to {after} without a recorded gap")
    if integrity:
        return False

    starts = [e for e in events if e["type"] == "epoch_started"]
    if len(starts) != 1 or starts[0] is not events[0]:
        integrity.append("the first event must be the single epoch_started event")
        return False
    begin = starts[0]["payload"]
    for key in ("pools", "policy", "claim_policy"):
        if key not in begin:
            integrity.append(f"epoch_started lacks {key}")
    if integrity:
        return False

    world = Listening(tracks, begin["pools"], begin["policy"], begin["claim_policy"])
    transitions = []
    counts = {}
    encounters = []
    for event in events:
        if event["type"] != "observation":
            continue
        action = event["payload"]
        order = digest = None
        if action["op"] == "shuffle":
            queue = report["queue"]["by_unit"].get(action["unit_id"])
            if queue is None:
                raise ValueError(f"observation binds queue unit {action['unit_id']!r} that the package does not retain")
            order, digest = queue["derived_order"], queue["derived_digest"]
            # The archived input must be exactly the pool this derivation sees at that moment.
            world.clock = action["at_ms"] if action.get("at_ms") is not None else world.clock
            problems = []
            compare(queue["input"], world.snapshot(action["pool"]), TIME_TOL, f"{action['unit_id']}.input", problems)
            compare(action.get("order"), order, 0, f"{action['unit_id']}.bound_order", problems)
            if action.get("digest") != digest:
                problems.append({"path": f"{action['unit_id']}.bound_digest", "expected": action.get("digest"), "actual": digest})
            if problems:
                report["queue"]["status"] = "failed"
                report["queue"]["queues"].append({"unit_id": action["unit_id"], "ok": False, "differences": problems[:6]})
        for transition in world.step(action, order, digest):
            transitions.append({"sequence": event["sequence"], **transition})
            counts[transition["type"]] = counts.get(transition["type"], 0) + 1
            if transition["type"] == "encounter_ended":
                encounters.append({"sequence": event["sequence"], "encounter_id": transition["encounter_id"],
                                   "countable_seconds": transition["countable_seconds"], "reason": transition["reason"]})
    history["transition_counts"] = counts
    history["encounters"] = encounters

    if "history.json" in members:
        # The phone's own derived state must agree with this derivation.
        phone = json.loads(members["history.json"].decode("utf-8"))
        if phone.get("listening_version") != SUPPORTED["listening_version"]:
            raise Unsupported(f"history listening_version {phone.get('listening_version')!r}")
        problems = []
        compare(world.view(), phone.get("view"), TIME_TOL, "view", problems)
        history["problems"].extend(problems[:40])
        history["status"] = "passed" if not problems else "failed"
    else:
        history["status"] = "derived_only"
    for pid, pool in world.pools.items():
        report["progress"][pid] = {
            "cycle": pool["cycle"], "counter": pool["counter"], "members": len(pool["members"]),
            "open_claims": sum(1 for s in pool["claim"].values() if s == "open"),
            "closed_claims": sum(1 for s in pool["claim"].values() if s == "closed"),
            "meaningful_exposures": counts.get("meaningful_exposure", 0),
            "qualifications": counts.get("qualified", 0),
        }
    return history["status"] != "failed"


def verify_queues(members, report) -> None:
    """Every retained queue: the archived input, the draws and the order must agree with this derivation."""
    queue_report = report["queue"]
    queue_report["by_unit"] = {}
    problems_all = []
    for name in sorted(members):
        if not name.startswith("queues/") or not name.endswith(".json"):
            continue
        bundle = json.loads(members[name].decode("utf-8"))
        unit_id = bundle["unit_id"]
        try:
            derived = regenerate(bundle["input"], bundle["method"], bundle["tape"], bundle["config"])
        except Unsupported as exc:
            raise Unsupported(f"queue unit {unit_id}: {exc}") from exc
        digest = order_digest(bundle["method"], unit_id, derived["order"])
        problems = []
        compare(bundle["result"]["order"], derived["order"], 0, f"{unit_id}.order", problems)
        compare(bundle["result"]["evidence"], derived["evidence"], TIME_TOL, f"{unit_id}.evidence", problems)
        compare(bundle["result"]["weights"], derived["weights"], WEIGHT_TOL, f"{unit_id}.weights", problems)
        if bundle["result"]["digest"] != digest:
            problems.append({"path": f"{unit_id}.digest", "expected": bundle["result"]["digest"], "actual": digest})
        floors = derived.get("targets")
        if floors is not None:
            want = bundle["result"]["floors"]
            if [t["achieved"] for t in floors] != [t["achieved"] for t in want["targets"]]:
                problems.append({"path": f"{unit_id}.floors", "expected": want, "actual": floors})
            satisfied = all(t["achieved"] >= t["feasible"] for t in floors)
            if bundle["method"] in ("candidate_a", "candidate_b") and want.get("satisfied") is not satisfied:
                problems.append({"path": f"{unit_id}.floors.satisfied", "expected": want.get("satisfied"), "actual": satisfied})
        queue_report["by_unit"][unit_id] = {"derived_order": derived["order"], "derived_digest": digest, "ok": not problems,
                                            "method": bundle["method"], "size": len(derived["order"]),
                                            "input": bundle["input"]}
        queue_report["queues"].append({"unit_id": unit_id, "ok": not problems, "method": bundle["method"],
                                       "digest": digest, "size": len(derived["order"]),
                                       "differences": problems[:6]})
        problems_all.extend(problems)
    queue_report["status"] = "passed" if not problems_all else "failed"
    if problems_all:
        report["integrity"]["problems"].append(f"{len(problems_all)} queue difference(s); see queue.queues")
        report["integrity"]["status"] = "failed"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Independent verification of a mobile-evidence/1 package")
    parser.add_argument("--package", required=True, help="the exported ZIP")
    parser.add_argument("--require-full", action="store_true",
                        help="exit 4 when any range cannot replay its queues in full")
    parser.add_argument("--out", default="", help="optional path for the JSON report")
    args = parser.parse_args(argv)
    path = Path(args.package)
    if not path.is_file():
        print(json.dumps({"schema": "verify-export/1", "package": str(path), "ok": False, "exit_code": EXIT_INVALID,
                          "integrity": {"status": "failed", "problems": [f"{path} does not exist"]},
                          "algorithm_quality": "not_established"}, indent=1, sort_keys=True))
        return EXIT_INVALID
    report = verify(path, args.require_full)
    text = json.dumps(report, indent=1, sort_keys=True)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return report["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
