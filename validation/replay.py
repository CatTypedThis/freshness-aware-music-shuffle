"""Independent replay of portable fixtures (consolidated spec section 9).

This module shares no code with ``listener``, ``methods`` or ``draws``. It
re-derives queues, listening state and transitions from a fixture's exact
inputs alone: the snapshot, the ordered actions and the recorded draws. The
listening side is written event-sourced (plain dicts rebuilt from its own
record of source facts); the generation side rescans the whole remaining set at
every position and judges coverage floors with a constructive oracle rather
than the generator's closed form. Agreement is evidence; disagreement is a
contract failure in one of the two.

Usage, in a fresh process:

    python -m validation.replay --fixture validation/fixtures/portable-v3/<id>
    python -m validation.replay --all

Only the standard library is used and nothing outside the fixture directory is
read. Exit status 0 means every check agreed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

TOL = 1e-9          # seconds: times and exposure
WEIGHT_TOL = 1e-12  # absolute: weights
DAY = 86_400_000.0
MULT = {"less": 0.5, "neutral": 1.0, "liked": 1.5, "favorite": 2.0}
FLAGS = ("paused", "seeked", "buffering", "muted")
# Digests of the producer's own serialization are not part of the contract.
UNCOMPARED_KEYS = ("sha256", "shadow_sha256")

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "portable-v3"


class ReplayError(Exception):
    pass


def _canon(o) -> str:
    return json.dumps(o, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":"))


def _load(path: Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def compare(expected, actual, tol, path, diffs) -> None:
    """Structural comparison: floats within tol, everything else exact."""
    if isinstance(expected, bool) or isinstance(actual, bool) or expected is None or actual is None:
        if expected != actual:
            diffs.append({"path": path, "expected": expected, "actual": actual})
    elif isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if abs(expected - actual) > tol:
            diffs.append({"path": path, "expected": expected, "actual": actual,
                          "delta": expected - actual})
    elif isinstance(expected, dict) and isinstance(actual, dict):
        if set(expected) != set(actual):
            diffs.append({"path": path, "keys_expected": sorted(expected),
                          "keys_actual": sorted(actual)})
        for k in sorted(set(expected) & set(actual)):
            compare(expected[k], actual[k], tol, f"{path}.{k}", diffs)
    elif isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            diffs.append({"path": path, "len_expected": len(expected), "len_actual": len(actual)})
        for i, (x, y) in enumerate(zip(expected, actual)):
            compare(x, y, tol, f"{path}[{i}]", diffs)
    elif expected != actual:
        diffs.append({"path": path, "expected": expected, "actual": actual})


def _strip(event: dict) -> dict:
    return {k: v for k, v in event.items() if k not in UNCOMPARED_KEYS}


# ===========================================================================
# Listening: event-sourced reducer over the recorded actions
# ===========================================================================

def _threshold(duration: float) -> float:
    return max(30.0, min(240.0, duration / 2.0))


def _route(policy: dict, src_id: str, dst_id: str, pools: dict) -> str:
    if src_id == dst_id:
        return "full"
    for o in policy["overrides"]:
        if o["source"] == src_id and o["destination"] == dst_id:
            return o["mode"]
    kind = pools[dst_id]["kind"]
    return policy["general"]["all_songs" if kind == "all_songs" else "playlists"]


class Reducer:
    """Rebuilds a world from a fixture, keeping its own record of source facts."""

    def __init__(self, fx_input: dict):
        version = fx_input.get("fixture_version")
        if version not in ("portable-v2/1", "portable-v3/1"):
            raise ReplayError("unsupported fixture version")
        self.legacy_history = version == "portable-v2/1"
        required = {"listening_version": "listening/2" if self.legacy_history else "listening/3",
                    "algorithm_version": "shuffle/2", "numeric_policy": "binary64-exposure-1e-9/2",
                    "draws_version": "recorded-integers-and-binary64-keys/1"}
        if any(fx_input.get(k) != v for k, v in required.items()):
            raise ReplayError("unsupported fixture contract versions")
        self.claim_policy = fx_input.get("claim_policy", "full_authorized_only")
        self.meta = {t: dict(m) for t, m in fx_input["tracks"].items()}
        self.decl = fx_input["pools"]
        self.policy = self._normalize(fx_input["policy"])
        self.epoch = 0
        self.clock = 0
        self.ordinal = 0
        self.seq = 0
        self.enc: dict | None = None
        self.queues: dict[str, dict] = {}
        self.record: list[tuple] = []
        self.pools = self._fresh_pools()
        for p in self.decl:
            self._add(p["pool_id"], p["members"], [])

    @staticmethod
    def _normalize(policy: dict) -> dict:
        out = json.loads(_canon(policy))
        out["overrides"] = [o for o in out["overrides"] if o["mode"] != "inherit"]
        return out

    def _fresh_pools(self) -> dict:
        return {p["pool_id"]: {"pool_id": p["pool_id"], "kind": p["kind"], "members": [],
                               "cycle": 1, "counter": 0, "dormant": False,
                               "last": {}, "qlast": {}, "exp": {}, "qexp": {}, "credit": {},
                               "claims": {}, "opened": {}, "stones": {}}
                for p in self.decl}

    def _route_for(self, policy: dict):
        return lambda s, d: _route(policy, s, d, self.pools)

    # -- pool and claim plumbing ------------------------------------------

    def _add(self, pid: str, ids: list, out: list) -> None:
        P = self.pools[pid]
        for t in ids:
            if t in P["members"]:
                continue
            if not P["members"] and P["dormant"]:
                P["cycle"] += 1
                P["dormant"] = False
            stone = P["stones"].pop(t, None)
            if stone and stone[0] == P["cycle"]:
                P["claims"][t], P["opened"][t] = stone[1], stone[2]
                out.append({"type": "claim_restored", "dest": pid, "track_id": t,
                            "status": stone[1]})
            else:
                P["claims"][t], P["opened"][t] = "open", self.seq
                if t not in P["last"]:  # a new id starts without history
                    P["last"][t] = P["qlast"][t] = P["exp"][t] = P["qexp"][t] = None
                P["credit"][t] = 0.0
                out.append({"type": "claim_opened", "dest": pid, "track_id": t})
            P["members"].append(t)

    def _remove(self, pid: str, ids: list, out: list) -> None:
        P = self.pools[pid]
        for t in ids:
            if t not in P["members"]:
                continue
            P["members"].remove(t)
            status = P["claims"].pop(t)
            P["stones"][t] = (P["cycle"], status, P["opened"].pop(t))
            out.append({"type": "claim_cancelled", "dest": pid, "track_id": t, "was": status})
        if not P["members"]:
            P["dormant"] = True
        else:
            self._rollover(P, out)

    def _rollover(self, P: dict, out: list) -> None:
        if not P["members"] or "open" in (P["claims"][t] for t in P["members"]):
            return
        P["cycle"] += 1
        P["stones"].clear()
        for t in P["members"]:
            P["claims"][t], P["opened"][t] = "open", self.seq
            P["credit"][t] = 0.0
        out.append({"type": "cycle_rollover", "dest": P["pool_id"], "cycle": P["cycle"]})

    def _full(self, P: dict, t: str, now: int, out: list, imported: bool = False) -> None:
        P["last"][t] = now
        P["qlast"][t] = P["counter"] + 1
        P["counter"] += 1
        if imported and self.claim_policy == "source_only":
            return  # recency and counter only: the destination claim stays open
        P["credit"][t] = 0.0
        if P["claims"][t] == "open":
            P["claims"][t] = "closed"
            out.append({"type": "claim_closed", "dest": P["pool_id"], "track_id": t})
        self._rollover(P, out)

    def _partial(self, P: dict, t: str, now: int) -> None:
        P["exp"][t] = now
        P["qexp"][t] = P["counter"]

    def _fan_out(self, src_pid: str, t: str, now: int, resolve, out: list,
                 partial_only: bool, seen: list) -> None:
        """One effect per destination per encounter: the stronger one, once."""
        for pid in sorted(self.pools):
            if pid == src_pid:
                continue
            D = self.pools[pid]
            if t not in D["members"]:
                continue
            mode = resolve(src_pid, pid)
            if partial_only:
                mode = "partial" if mode in ("partial", "full") else "none"
            if mode == "none" or (mode == "partial" and pid in seen):
                continue
            out.append({"type": "dest_effect", "dest": pid, "track_id": t, "effect": mode,
                        "replaces": "partial" if pid in seen else None})
            if pid not in seen:
                seen.append(pid)
            if mode == "full":
                self._full(D, t, now, out, imported=True)
            else:
                self._partial(D, t, now)

    def _meaningful(self, t: str, pid: str, now: int, resolve, out: list, seen: list) -> None:
        self._partial(self.pools[pid], t, now)
        out.append({"type": "meaningful_exposure", "track_id": t, "source": pid})
        self._fan_out(pid, t, now, resolve, out, True, seen)

    def _qualified(self, t: str, pid: str, now: int, resolve, out: list, how: str,
                   seen: list) -> None:
        self._full(self.pools[pid], t, now, out)
        self.ordinal += 1
        out.append({"type": "qualified", "track_id": t, "source": pid, "how": how})
        self._fan_out(pid, t, now, resolve, out, False, seen)

    # -- playback ---------------------------------------------------------

    def _deliver(self, e: dict, seconds: float, now: int, out: list) -> None:
        e["countable_seconds"] += seconds
        t, pid = e["track_id"], e["source_pool"]
        P = self.pools[pid]
        duration = self.meta[t]["duration_seconds"]
        if duration < 30.0 or e["qualified"]:
            return
        if e["countable_seconds"] >= 30.0 - TOL:
            e["reached_exposure"] = True
        if e["reached_exposure"]:
            increment = e["countable_seconds"] - e["credit_given"]
            P["credit"][t] += increment
            self.record.append(("credit", self.seq, pid, t, increment))
            e["credit_given"] = e["countable_seconds"]
        if e["reached_exposure"] and not e["meaningful_fired"] and P["claims"][t] == "open":
            e["meaningful_fired"] = True
            e["meaningful_ms"] = now
            self.record.append(("meaningful", self.seq, e["encounter_id"], t, pid, now, e["policy"]))
            self._meaningful(t, pid, now, self._route_for(e["policy"]), out, e["partial_dests"])
        if P["credit"][t] >= _threshold(duration) - TOL:
            e["qualified"] = True
            e["qualified_ms"] = now
            self.record.append(("qualified", self.seq, e["encounter_id"], t, pid, now, "threshold", e["policy"]))
            self._qualified(t, pid, now, self._route_for(e["policy"]), out, "threshold",
                            e["partial_dests"])

    def _advance(self, e: dict, position: float, now: int, out: list, playing: bool,
                 flags: dict) -> None:
        delta = max(0.0, position - e["last_position_seconds"])
        if delta > 0 and playing and not any(flags.get(k) for k in FLAGS):
            self._deliver(e, delta, now, out)
        e["last_position_seconds"] = position

    # -- one action -------------------------------------------------------

    def step(self, a: dict, generation: dict | None = None) -> list:
        if "at_ms" in a:
            self.clock = a["at_ms"]
        op = a["op"]
        out: list = []
        if op == "start":
            self.enc = {"encounter_id": a["encounter_id"], "track_id": a["track_id"],
                        "source_pool": a["source_pool"], "provenance": a.get("provenance", "queue"),
                        "queue_entry_id": a.get("queue_entry_id"),
                        "policy_epoch": self.epoch, "policy": json.loads(_canon(self.policy)),
                        "started_ms": self.clock, "countable_seconds": 0.0,
                        "last_position_seconds": 0.0, "credit_given": 0.0,
                        "reached_exposure": False, "meaningful_fired": False,
                        "qualified": False, "meaningful_ms": None, "qualified_ms": None,
                        "partial_dests": [], "ended": False}
            out.append({"type": "encounter_started", "encounter_id": a["encounter_id"],
                        "track_id": a["track_id"], "source": a["source_pool"]})
        elif op == "checkpoint":
            self._advance(self.enc, float(a["position_seconds"]), self.clock, out,
                          a.get("playing", True), {k: bool(a.get(k, False)) for k in FLAGS})
        elif op == "end":
            e = self.enc
            stop = e["last_position_seconds"] if a.get("final_position_seconds") is None \
                else float(a["final_position_seconds"])
            if stop > e["last_position_seconds"]:
                self._advance(e, stop, self.clock, out, True, {})
            duration = self.meta[e["track_id"]]["duration_seconds"]
            if (duration < 30.0 and not e["qualified"]
                    and a.get("reason") == "natural_completion" and a.get("natural_end", False)
                    and not a.get("seek_to_end", False)
                    and e["countable_seconds"] >= duration - TOL):
                e["qualified"] = True
                e["qualified_ms"] = self.clock
                self.record.append(("qualified", self.seq, e["encounter_id"], e["track_id"],
                                    e["source_pool"], self.clock, "natural_end", e["policy"]))
                self._qualified(e["track_id"], e["source_pool"], self.clock,
                                self._route_for(e["policy"]), out, "natural_end",
                                e["partial_dests"])
            e["ended"] = True
            out.append({"type": "encounter_ended", "encounter_id": e["encounter_id"],
                        "countable_seconds": e["countable_seconds"], "reason": a.get("reason")})
        elif op == "shuffle":
            if generation is None:
                raise ReplayError("shuffle without a replayed generation")
            qid = f"q{self.seq}"
            self.queues[a["pool"]] = {
                "queue_id": qid, "pool_id": a["pool"], "method": generation["method"],
                "unit_id": a["unit_id"], "generation_digest": generation["digest"],
                "entries": [{"entry_id": f"{a['unit_id']}:{k + 1}", "track_id": t, "explicit": False}
                            for k, t in enumerate(generation["order"])]}
            self.record.append(("shuffle", self.seq, a["unit_id"], generation["digest"]))
            out.append({"type": "queue_generated", "queue_id": qid, "pool": a["pool"],
                        "digest": generation["digest"]})
        elif op == "queue_edit":
            if a["pool"] not in self.queues:
                raise ReplayError("no active queue for that pool")
            if a["action"] == "remove" and self.enc is not None and not self.enc["ended"]                     and self.enc["queue_entry_id"] == a["entry_id"]:
                raise ReplayError("the entry being played cannot be removed")
            q = self.queues[a["pool"]]
            entries = q["entries"]
            if a["action"] == "add":
                index = len(entries)
                if a.get("after_entry_id") is not None:
                    index = next(k for k, x in enumerate(entries)
                                 if x["entry_id"] == a["after_entry_id"]) + 1
                entries.insert(index, {"entry_id": a["entry_id"], "track_id": a["track_id"],
                                       "explicit": True})
            elif a["action"] == "remove":
                entries.remove(next(x for x in entries if x["entry_id"] == a["entry_id"]))
            elif a["action"] == "move":
                x = entries.pop(next(k for k, y in enumerate(entries)
                                     if y["entry_id"] == a["entry_id"]))
                entries.insert(a["to_index"], x)
            else:
                raise ReplayError(f"unknown queue edit {a['action']!r}")
            out.append({"type": "queue_edited", "queue_id": q["queue_id"], "action": a["action"],
                        "entry_id": a["entry_id"]})
        elif op == "membership":
            if self.enc is not None and not self.enc["ended"] \
                    and a["pool"] == self.enc["source_pool"] \
                    and self.enc["track_id"] in a.get("remove", []):
                raise ReplayError("the playing track left its source pool mid-encounter")
            self._remove(a["pool"], a.get("remove", []), out)
            self._add(a["pool"], a.get("add", []), out)
            self.record.append(("member", self.seq, a["pool"], list(a.get("add", [])),
                                list(a.get("remove", []))))
        elif op == "preference":
            self.meta[a["track_id"]] = {**self.meta[a["track_id"]], "preference": a["preference"]}
            out.append({"type": "preference_set", "track_id": a["track_id"],
                        "preference": a["preference"]})
        elif op == "policy":
            shadow = None
            replacement = self._normalize(a["policy"])
            if a.get("apply_history", False):
                if self.enc is not None and not self.enc["ended"]:
                    raise ReplayError("saved history applied during an open encounter")
                scope = self._selection(a.get("history_scope"), replacement)
                shadow = self._reproject(self.seq, replacement, scope)
            self.policy = self._normalize(a["policy"])
            self.epoch += 1
            out.append({"type": "policy_set", "epoch": self.epoch})
            if shadow is not None:
                self.pools = shadow
                self.record.append(("history", self.seq, scope, replacement))
                out.append({"type": "history_applied", "cutoff": self.seq,
                            "scope": "all_routes" if self.legacy_history else scope})
        elif op == "reload":
            # a JSON round trip of the derived state, not a rebuild from the record
            before = _canon(self.pools) + _canon(self.queues)
            self.pools = json.loads(_canon(self.pools))
            self.queues = json.loads(_canon(self.queues))
            out.append({"type": "state_reloaded",
                        "unchanged": before == _canon(self.pools) + _canon(self.queues)})
        else:
            raise ReplayError(f"unknown op {op}")
        self.seq += 1
        return out

    def _selection(self, supplied, replacement):
        pairs = [[s, d] for s in sorted(self.pools) for d in sorted(self.pools) if s != d
                 and (self.legacy_history or _route(self.policy, s, d, self.pools)
                      != _route(replacement, s, d, self.pools))]
        scope = supplied if supplied is not None else {
            "routes": pairs, "start_seq": 0, "end_seq": self.seq}
        if not isinstance(scope, dict) or set(scope) != {"routes", "start_seq", "end_seq"}:
            raise ReplayError("invalid history scope")
        lo, hi = scope["start_seq"], scope["end_seq"]
        if type(lo) is not int or type(hi) is not int or not 0 <= lo <= hi <= self.seq:
            raise ReplayError("invalid saved range")
        if not isinstance(scope["routes"], list) or any(
                not isinstance(r, list) or len(r) != 2 or r[0] == r[1] or
                any(not isinstance(p, str) or p not in self.pools for p in r)
                for r in scope["routes"]):
            raise ReplayError("invalid history route")
        return {"routes": [list(r) for r in sorted(set(map(tuple, scope["routes"])))],
                "start_seq": lo, "end_seq": hi}

    def _reproject(self, cutoff: int, policy: dict, scope: dict) -> dict:
        """Replay facts in order, selecting the latest matching route/range edit.

        The v2 fixture reader retains its historical all-routes interpretation.
        """
        applications = [(r[2], r[3]) for r in self.record if r[0] == "history"]
        applications.append((scope, policy))
        live_pools, live_seq, live_ordinal = self.pools, self.seq, self.ordinal
        self.pools, self.seq, self.ordinal = self._fresh_pools(), 0, 0
        touched: dict = {}  # per encounter: destinations already given a partial effect
        for p in self.decl:
            self._add(p["pool_id"], p["members"], [])
        for fact in self.record:
            if fact[1] >= cutoff:
                break
            self.seq = fact[1]
            if fact[0] == "member":
                self._remove(fact[2], fact[4], [])
                self._add(fact[2], fact[3], [])
            elif fact[0] == "credit" and not self.legacy_history:
                self.pools[fact[2]]["credit"][fact[3]] += fact[4]
            elif fact[0] in ("meaningful", "qualified"):
                _, _, encounter, t, pid, at, *how = fact
                seen = touched.setdefault(encounter, [])
                def route(s, d):
                    selected = policy if self.legacy_history else fact[-1]
                    if not self.legacy_history:
                        for selection, replacement in applications:
                            if [s, d] in selection["routes"] and \
                                    selection["start_seq"] <= fact[1] < selection["end_seq"]:
                                selected = replacement
                    return _route(selected, s, d, self.pools)
                if fact[0] == "meaningful":
                    self._meaningful(t, pid, at, route, [], seen)
                else:
                    self._qualified(t, pid, at, route, [], how[0], seen)
        pools = self.pools
        for pid, P in pools.items():
            if not self.legacy_history:
                if pid not in {r[1] for r in scope["routes"]}:
                    pools[pid] = json.loads(_canon(live_pools[pid]))
                continue
            # a pool's own delivered credit is direct listening, kept only on a
            # claim open now that the reprojection left open in the same cycle
            live = live_pools[pid]
            for t, credit in live["credit"].items():
                if t in P["claims"] and t in live["claims"] and P["cycle"] == live["cycle"] \
                        and P["claims"][t] == "open" and live["claims"][t] == "open":
                    P["credit"][t] = credit
        self.pools, self.seq, self.ordinal = live_pools, live_seq, live_ordinal
        return pools

    # -- views -------------------------------------------------------------

    def snapshot(self, pool_id: str) -> dict:
        P = self.pools[pool_id]
        tracks = {}
        for t in sorted(P["members"]):
            m = self.meta[t]
            tracks[t] = {"artist": m["artist"], "album": m["album"], "preference": m["preference"],
                         "last_listen_ms": P["last"][t],
                         "listens_ago": None if P["qlast"][t] is None else P["counter"] - P["qlast"][t],
                         "exposure_ms": P["exp"][t],
                         "exposure_listens_ago": (None if P["qexp"][t] is None
                                                  else P["counter"] - P["qexp"][t]),
                         "claim_open": P["claims"][t] == "open"}
        return {"pool_id": pool_id, "now_ms": self.clock, "cycle": P["cycle"], "tracks": tracks}

    def view(self) -> dict:
        pools = {}
        for pid in sorted(self.pools):
            P = self.pools[pid]
            pools[pid] = {
                "pool_id": pid, "kind": P["kind"], "members": list(P["members"]),
                "cycle": P["cycle"], "counter": P["counter"], "dormant": P["dormant"],
                "tracks": {t: {"last_listen_ms": P["last"][t], "q_at_listen": P["qlast"][t],
                               "exposure_ms": P["exp"][t], "q_at_exposure": P["qexp"][t],
                               "credit": P["credit"][t]} for t in sorted(P["last"])},
                "claims": {t: {"status": P["claims"][t], "opened_seq": P["opened"][t]}
                           for t in sorted(P["claims"])},
                "tombstones": {t: {"cycle": s[0], "status": s[1], "opened_seq": s[2]}
                               for t, s in sorted(P["stones"].items())},
            }
        return {"policy": self.policy, "policy_epoch": self.epoch, "clock_ms": self.clock,
                "source_ordinal": self.ordinal, "queues": self.queues,
                # sorted, like the listener's set of destinations
                "encounter": {**self.enc, "partial_dests": sorted(self.enc["partial_dests"])}
                if self.enc else None,
                "pools": pools}


# ===========================================================================
# Generation: whole-set scans and a constructive coverage oracle
# ===========================================================================

def _soft(model: str, days, listens):
    by_time = None if days is None else max(0.0, 1.0 - days / 7.0)
    by_count = None if listens is None else max(0.0, 1.0 - listens / 30.0)
    if model == "time_only":
        return by_time
    if model == "count_only":
        return by_count
    return None if by_time is None or by_count is None else min(by_time, by_count)


def _elapsed_days(now: int, then) -> float | None:
    return None if then is None else max(0.0, (now - then) / DAY)


def is_hard(model: str, v: dict, now: int) -> bool:
    days, listens = _elapsed_days(now, v["last_listen_ms"]), v["listens_ago"]
    if days is None:
        return False
    if model == "time_only":
        return days < 7.0
    if model == "count_only":
        return listens < 30
    return days < 7.0 and listens < 30


def weights(model: str, v: dict, now: int) -> dict:
    """Weights recomputed from the snapshot, to be checked against the fixture."""
    days, span = _elapsed_days(now, v["last_listen_ms"]), None
    if v["listens_ago"] is not None:
        span = 7.0 * v["listens_ago"] / 30.0
    age = 1460.0 if days is None else min(
        {"hybrid": max(days, span), "time_only": days, "count_only": span}[model], 730.0)
    base = (1.0 + 0.55 * math.log1p(age / 7.0)) * (1.18 if v["claim_open"] else 1.0)
    r_full = _soft(model, days, v["listens_ago"])
    r_exp = _soft(model, _elapsed_days(now, v["exposure_ms"]), v["exposure_listens_ago"])
    soft = 1.0
    if r_full is not None:
        soft = min(soft, max(0.05, 1.0 - 0.95 * r_full))
    if r_exp is not None:
        soft = min(soft, max(0.05, 1.0 - 0.475 * r_exp))
    return {"age_days": age, "base": base, "soft": soft, "coverage": base * soft,
            "flexible": base * soft * MULT[v["preference"]],
            "r_full": r_full, "r_exposure": r_exp}


def oracle_max_open(remaining, opens, hard, recent_order, guarded: int, total: int) -> int:
    """Constructive: lay out the prefix that shows the most open claims.

    Guarded positions take hard-eligible tracks (open ones first) or, once
    those run out, recent tracks in least-recent order; the rest take open
    tracks first.
    """
    if total <= 0:
        return 0
    g = min(max(guarded, 0), total)
    eligible = sorted((t for t in remaining if not hard[t]), key=lambda t: not opens[t])
    recent = [t for t in recent_order if t in remaining]
    layout = []
    while len(layout) < g and (eligible or recent):
        layout.append(eligible.pop(0) if eligible else recent.pop(0))
    used = set(layout)
    rest = sorted((t for t in remaining if t not in used), key=lambda t: not opens[t])
    layout += rest[:total - len(layout)]
    return sum(1 for t in layout if opens[t])


def _least_recent_r(model: str, v: dict, now: int) -> float:
    return _soft(model, _elapsed_days(now, v["last_listen_ms"]), v["listens_ago"]) or 0.0


def _clashes(t: str, artists: list, albums: list, tracks: dict, use_artist=True,
             use_album=True) -> bool:
    a, b = tracks[t]["artist"], tracks[t]["album"]
    return (use_artist and bool(a) and a in artists[-3:]) or \
           (use_album and bool(b) and b in albums[-5:])


def _plain_evidence(order: list) -> list:
    return [{"position": i + 1, "track_id": t, "lane": "flexible",
             "diversity_relaxation": "none", "protection_triggered": False,
             "hard_fallback": None, "alternatives": [], "claim_open": None,
             "race_key": None, "r_full": None, "r_exposure": None}
            for i, t in enumerate(order)]


def regenerate(snap: dict, method: str, tape: dict, config: dict) -> dict:
    """Rebuild one queue from the snapshot and the recorded draws only."""
    model = config["recency"]
    tracks, now = snap["tracks"], snap["now_ms"]
    ids = sorted(tracks)
    n = len(ids)
    keys = {t: {lane: float.fromhex(v) for lane, v in lanes.items()}
            for t, lanes in tape["race_keys"].items()}
    if method == "fresh_uniform":
        order = list(ids)
        for i in range(n - 1, 0, -1):
            j = tape["fisher_yates"][n - 1 - i]
            order[i], order[j] = order[j], order[i]
        return {"order": order, "evidence": _plain_evidence(order), "weights": {}}
    if method == "oldest_first":
        tie = {t: float.fromhex(v) for t, v in tape["tie_keys"].items()}

        def key(t):
            last = tracks[t]["last_listen_ms"]
            return (0, 0, tie[t], t) if last is None else (1, last, tie[t], t)
        order = sorted(ids, key=key)
        return {"order": order, "evidence": _plain_evidence(order), "weights": {}}

    opens = {t: tracks[t]["claim_open"] for t in ids}
    hard = {t: is_hard(model, tracks[t], now) for t in ids}
    w = {t: weights(model, tracks[t], now) for t in ids}
    lanes = ("flexible", "coverage") if method in ("candidate_a", "candidate_b") else ("flexible",)
    rank = {lane: sorted(ids, key=lambda t: (keys[t][lane], t)) for lane in lanes}
    recent_order = sorted((t for t in ids if hard[t]),
                          key=lambda t: (_least_recent_r(model, tracks[t], now), keys[t]["flexible"], t))
    all_ids = set(ids)
    targets = []
    for horizon, count in config["floors"]:
        h = min(horizon, n)
        available = oracle_max_open(all_ids, opens, hard, recent_order, min(30, h), h)
        targets.append((h, min(count, h, n, available)))
    reserved: set[int] = set()
    if method == "candidate_b":
        b1 = max(targets[0][1], targets[1][1] - (targets[1][0] - targets[0][0]))
        reserved = set(tape["reserved"]["first"][:b1]) | \
            set(tape["reserved"]["second"][:targets[1][1] - b1])

    def pick(lane: str, position: int, remaining, artists, albums):
        cands = [t for t in rank[lane] if t in remaining and not (position <= 30 and hard[t])
                 and (lane != "coverage" or opens[t])]
        skipped = []
        for t in cands:  # only the clashes passed over before the first clean pick
            if not _clashes(t, artists, albums, tracks):
                break
            if len(skipped) < 3:
                skipped.append(t)
        tiers = ([t for t in cands if not _clashes(t, artists, albums, tracks)],
                 [t for t in cands if not _clashes(t, artists, albums, tracks, use_album=False)],
                 cands)
        for relaxation, tier in zip(("none", "album", "artist"), tiers):
            if tier:
                return tier[0], relaxation, skipped
        return None, "none", skipped

    def at_risk(position: int, opens_so_far: int, remaining) -> bool:
        for h, feasible in targets:
            if position <= h and opens_so_far + oracle_max_open(
                    remaining, opens, hard, recent_order,
                    max(0, min(30, h) - position), h - position) < feasible:
                return True
        return False

    remaining = set(ids)
    order, artists, albums, evidence = [], [], [], []
    for position in range(1, n + 1):
        opens_so_far = sum(1 for t in order if opens[t])
        # Beyond position 30 the hard guard ends: every remaining track competes
        # again, and only a protected position takes the forced least-recent pick.
        if position <= 30 and all(hard[t] for t in remaining):
            pick_id = next(t for t in recent_order if t in remaining)
            lane, relaxation, protected, skipped = "flexible", "none", False, []
            fallback = {"remaining": len(remaining), "r": _least_recent_r(model, tracks[pick_id], now)}
        else:
            fallback = None
            lane = "coverage" if position in reserved else "flexible"
            pick_id, relaxation, skipped = pick(lane, position, remaining, artists, albums)
            if pick_id is None:
                lane = "flexible"
                pick_id, relaxation, skipped = pick(lane, position, remaining, artists, albums)
            protected = False
            if method != "weights_only" and lane == "flexible" and not opens[pick_id] \
                    and at_risk(position, opens_so_far, remaining - {pick_id}):
                cover_id, cover_relaxation, cover_skipped = pick(
                    "coverage", position, remaining, artists, albums)
                if cover_id is not None:
                    lane, pick_id = "coverage", cover_id
                    relaxation, skipped = cover_relaxation, cover_skipped
                    protected = True
        order.append(pick_id)
        artists.append(tracks[pick_id]["artist"])
        albums.append(tracks[pick_id]["album"])
        remaining.discard(pick_id)
        evidence.append({"position": position, "track_id": pick_id, "lane": lane,
                         "diversity_relaxation": relaxation, "protection_triggered": protected,
                         "hard_fallback": fallback, "alternatives": skipped,
                         "claim_open": opens[pick_id], "race_key": keys[pick_id][lane],
                         "r_full": w[pick_id]["r_full"], "r_exposure": w[pick_id]["r_exposure"]})
    return {"order": order, "evidence": evidence, "weights": w}


# ===========================================================================
# Fixture driver
# ===========================================================================

def replay_fixture(fixture_dir: Path) -> dict:
    fixture_dir = Path(fixture_dir)
    fx_input = _load(fixture_dir / "input.json")
    actions = _load(fixture_dir / "actions.json")
    tape = _load(fixture_dir / "tape.json")
    expected = _load(fixture_dir / "expected.json")
    index = _load(fixture_dir / "manifest.json")
    diffs: list[dict] = []
    checks = {"hash_index": 0, "states": 0, "transitions": 0, "generations": 0, "weights": 0}

    for name, want in index["files"].items():
        got = hashlib.sha256((fixture_dir / name).read_bytes()).hexdigest()
        checks["hash_index"] += 1
        if got != want:
            diffs.append({"check": "hash_index", "file": name, "expected": want, "actual": got})

    red = Reducer(fx_input)
    for i, action in enumerate(actions):
        generation = None
        if action["op"] == "shuffle":
            if "at_ms" in action:  # the snapshot is taken as of this action's clock
                red.clock = action["at_ms"]
            unit = action["unit_id"]
            snap = red.snapshot(action["pool"])
            replayed = regenerate(snap, action["method"], tape["units"][unit], fx_input["config"])
            want = expected["generations"][unit]
            compare(want["order"], replayed["order"], 0, f"{unit}.order", diffs)
            compare(want["evidence"], replayed["evidence"], TOL, f"{unit}.evidence", diffs)
            compare(want["weights"], replayed["weights"], WEIGHT_TOL, f"{unit}.weights", diffs)
            checks["generations"] += 1
            checks["weights"] += 1
            generation = {"method": action["method"], "unit_id": unit,
                          "order": replayed["order"],
                          "digest": hashlib.sha256(_canon({
                              "method": action["method"], "algorithm_version": "shuffle/2",
                              "unit_id": unit, "order": replayed["order"]}).encode()).hexdigest()}
            if generation["digest"] != want["digest"]:
                diffs.append({"check": "generation_digest", "unit": unit})
        previous_clock = red.clock
        try:
            out = red.step(action, generation)
        except ReplayError as exc:  # a refused action: clock untouched, failure recorded
            red.clock = previous_clock
            diffs.append({"check": "refused_action", "index": i, "reason": str(exc)})
            break
        if i >= len(expected["transitions"]):
            diffs.append({"check": "unexpected_action", "index": i, "op": action["op"]})
            continue
        compare([_strip(e) for e in expected["transitions"][i]], [_strip(e) for e in out],
                TOL, f"transitions[{i}]", diffs)
        checks["transitions"] += 1
        compare(expected["states"][i], red.view(), TOL, f"states[{i}]", diffs)
        checks["states"] += 1
    return {"fixture": fixture_dir.name, "ok": not diffs, "actions": len(actions), "checks": checks,
            "difference_count": len(diffs), "differences": diffs[:25]}


def replay_all(root: Path = FIXTURE_ROOT) -> dict:
    results = [replay_fixture(d) for d in sorted(p for p in Path(root).iterdir() if p.is_dir())]
    return {"ok": bool(results) and all(r["ok"] for r in results), "fixtures": results}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Independent replay of portable fixtures")
    ap.add_argument("--fixture", type=Path)
    ap.add_argument("--all", dest="all", action="store_true", help="replay the whole fixture root")
    args = ap.parse_args(argv)
    if args.all:
        result = replay_all()
    elif args.fixture:
        result = replay_fixture(args.fixture)
    else:
        ap.error("pass --fixture or --all")
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
