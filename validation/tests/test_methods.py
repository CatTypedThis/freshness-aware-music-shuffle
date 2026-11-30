"""shuffle/2 generators against independent oracles and the recorded fixtures.

The feasibility oracle in ``methods`` is a closed form. Here it is checked by
exhaustive enumeration on small pools: every permutation that respects the hard
guard and the least-recent fallback is laid out, and the most open claims any of
them shows in a prefix must equal the closed form's answer.
"""

from __future__ import annotations

import itertools
import json
import math
import random
import unittest
from pathlib import Path

from validation import draws, listener, methods, scenarios

FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "fixtures" / "portable-v2"
DAY = 86_400_000
NOW = 1_700_000_000_000


def snap(n, seed):
    """A random snapshot: open/closed claims and mixed recency anchors."""
    rng = random.Random(seed)
    tracks = {}
    for i in range(n):
        listened = rng.random() < 0.6
        listens_ago = rng.randrange(0, 40) if listened else None
        tracks[f"t{i:03d}"] = {
            "artist": f"a{rng.randrange(max(1, n // 3))}", "album": f"b{rng.randrange(max(1, n // 2))}",
            "preference": rng.choice(["neutral", "neutral", "liked", "favorite", "less"]),
            "last_listen_ms": NOW - rng.randrange(0, 12 * DAY) if listened else None,
            "listens_ago": listens_ago, "exposure_ms": None, "exposure_listens_ago": None,
            "claim_open": (not listened) or rng.random() < 0.3,
        }
        if not listened and rng.random() < 0.5:
            tracks[f"t{i:03d}"]["exposure_ms"] = NOW - rng.randrange(0, 12 * DAY)
            tracks[f"t{i:03d}"]["exposure_listens_ago"] = rng.randrange(0, 40)
    return {"pool_id": "all", "now_ms": NOW, "cycle": 1, "tracks": tracks}


def tape_for(s, method, unit_id="u", seed=0):
    n = len(s["tracks"])
    w = {t: methods.weights("hybrid", v, NOW) for t, v in s["tracks"].items()}
    unit = {"allocation_version": "av-snapshot-seeds/1", "root": "av3-m1-fixtures",
            "fixture_id": f"probe{seed}", "method": method, "unit_id": unit_id}
    reserve = (min(30, n), min(70, n)) if method == "candidate_b" else None
    lanes = ["flexible", "coverage"] if method in ("candidate_a", "candidate_b") else ["flexible"]
    raw = draws.build_tape(unit, {t: {"flexible": w[t]["flexible"], "coverage": w[t]["coverage"]}
                                  for t in sorted(w)}, lanes, n, reserve)
    return raw, draws.load_tape(raw)


def brute_force_max_open(s, keys, horizon, model="hybrid"):
    """Most open claims in the first ``horizon`` positions over every admissible order."""
    tracks = s["tracks"]
    ids = sorted(tracks)
    hard = {t: methods.hard_recent(model, tracks[t], NOW) for t in ids}
    opens = {t: tracks[t]["claim_open"] for t in ids}

    def r(t):
        return methods.fallback_r(model, tracks[t], NOW)
    order_key = lambda t: (r(t), keys[t]["flexible"], t)
    best = 0
    for perm in itertools.permutations(ids):
        remaining = set(ids)
        ok = True
        for position, t in enumerate(perm, start=1):
            if hard[t]:
                # allowed only once nonrecent tracks are exhausted, and then
                # only as the least recent remaining track
                if any(not hard[x] for x in remaining) or t != min(remaining, key=order_key):
                    ok = False
                    break
            remaining.discard(t)
        if ok:
            best = max(best, sum(1 for t in perm[:horizon] if opens[t]))
    return best


class FeasibilityOracleTests(unittest.TestCase):
    def test_closed_form_equals_exhaustive_enumeration_on_small_pools(self):
        for seed in range(120):
            n = 2 + seed % 6
            s = snap(n, seed)
            _, tape = tape_for(s, "candidate_b", seed=seed)
            keys = tape["race_keys"]
            targets = methods.feasible_targets(s, ((30, 10), (70, 25)), "hybrid", None)
            # the closed form orders recents by id when no order is given
            for horizon in (1, 2, 3, n):
                with self.subTest(seed=seed, horizon=horizon):
                    eligible = [t for t in s["tracks"] if not methods.hard_recent(
                        "hybrid", s["tracks"][t], NOW)]
                    recent = sorted((t for t in s["tracks"] if methods.hard_recent(
                        "hybrid", s["tracks"][t], NOW)), key=lambda t: (methods.fallback_r(
                            "hybrid", s["tracks"][t], NOW), keys[t]["flexible"], t))
                    got = methods.max_open_prefix(
                        sum(1 for t in eligible if s["tracks"][t]["claim_open"]), len(eligible),
                        [s["tracks"][t]["claim_open"] for t in recent], min(30, horizon), horizon)
                    self.assertEqual(got, brute_force_max_open(s, keys, horizon))
            self.assertEqual(targets["targets"][0]["available_open"],
                             brute_force_max_open(s, keys, min(30, n)))

    def test_targets_are_capped_by_request_horizon_pool_size_and_availability(self):
        s = {"pool_id": "all", "now_ms": NOW, "cycle": 1, "tracks": {
            f"t{i}": {"artist": "a", "album": "b", "preference": "neutral",
                      "last_listen_ms": None, "listens_ago": None, "exposure_ms": None,
                      "exposure_listens_ago": None, "claim_open": i < 10} for i in range(40)}}
        # the other 30 are closed and were listened long ago: all eligible
        for t in list(s["tracks"])[10:]:
            s["tracks"][t].update(last_listen_ms=NOW - 30 * DAY, listens_ago=200)
        out = methods.feasible_targets(s, ((30, 10), (70, 25)), "hybrid", None)["targets"]
        self.assertEqual([(t["count"], t["feasible"], t["available_open"]) for t in out],
                         [(10, 10, 10), (25, 10, 10)])

    def test_small_pool_clips_both_horizons_to_the_pool(self):
        s = snap(5, 1)
        out = methods.feasible_targets(s, ((30, 10), (70, 25)), "hybrid", None)["targets"]
        self.assertEqual([t["effective_horizon"] for t in out], [5, 5])
        self.assertTrue(all(t["feasible"] <= 5 for t in out))

    def test_feasible_never_exceeds_requested_and_never_dips_below_zero(self):
        for seed in range(60):
            s = snap(12 + seed % 30, seed)
            for (h1, c1), (h2, c2) in (((30, 10), (70, 25)), ((8, 30), (20, 70)), ((12, 30), (30, 70))):
                out = methods.feasible_targets(s, ((h1, c1), (h2, c2)), "hybrid", None)["targets"]
                for t, (h, c) in zip(out, ((h1, c1), (h2, c2))):
                    self.assertLessEqual(t["feasible"], min(c, h))
                    self.assertGreaterEqual(t["feasible"], 0)


class GenerationInvariantTests(unittest.TestCase):
    def check(self, method, seeds=25, floors=((30, 10), (70, 25)), model="hybrid"):
        for seed in range(seeds):
            s = snap(2 + (seed * 7) % 60, seed)
            n = len(s["tracks"])
            frozen = listener.canonical(s)
            raw, tape = tape_for(s, method, seed=seed)
            g = methods.generate(s, method, "u", tape, floors, model)
            self.assertEqual(listener.canonical(s), frozen, "generation mutated its snapshot")
            order = list(g.order)
            self.assertEqual(sorted(order), sorted(s["tracks"]), "not a permutation")
            self.assertEqual(len(set(order)), n, "a track appears twice")
            tracks = s["tracks"]
            hard = {t: methods.hard_recent(model, tracks[t], NOW) for t in tracks}
            guard = min(30, n)
            remaining = set(order)
            for position, t in enumerate(order, start=1):
                e = g.evidence[position - 1]
                self.assertEqual(e["track_id"], t)
                if position <= guard and hard[t]:
                    # only permitted when nothing nonrecent is left
                    self.assertTrue(e["hard_fallback"], f"{method}: hard-recent at {position}")
                    self.assertFalse(any(not hard[x] for x in remaining))
                    self.assertIsNotNone(e["hard_fallback"]["r"])
                remaining.discard(t)
            if method in ("candidate_a", "candidate_b"):
                opens = {t: tracks[t]["claim_open"] for t in tracks}
                for target in g.floors["targets"]:
                    got = sum(1 for t in order[:target["effective_horizon"]] if opens[t])
                    self.assertGreaterEqual(got, target["feasible"], f"floor missed: {target}")
                    self.assertEqual(target["achieved"], got)
                self.assertTrue(g.floors["satisfied"])
            if n <= 7 and method in ("candidate_a", "candidate_b"):
                for target, (h, _) in zip(g.floors["targets"], floors):
                    self.assertEqual(target["available_open"],
                                     brute_force_max_open(s, tape["race_keys"], min(h, n), model))
        return g

    def test_candidate_a_holds_every_invariant(self):
        self.check("candidate_a")

    def test_candidate_b_holds_every_invariant(self):
        self.check("candidate_b")

    def test_weights_only_keeps_the_hard_guard_and_promises_no_floor(self):
        g = self.check("weights_only")
        self.assertFalse(g.floors["applicable"])

    def test_variant_floors_hold_too(self):
        for floors in (((8, 30), (20, 70)), ((12, 30), (30, 70)), ((10, 25), (25, 60)), ((10, 40), (25, 80))):
            for method in ("candidate_a", "candidate_b"):
                g = self.check(method, seeds=12, floors=floors)
                self.assertTrue(g.floors["satisfied"], (method, floors))

    def test_variant_recency_models_hold_their_own_guards(self):
        for model in ("time_only", "count_only"):
            for method in ("candidate_a", "candidate_b", "weights_only"):
                self.check(method, seeds=10, model=model)

    def test_candidate_a_reserves_no_predetermined_slots(self):
        for seed in range(15):
            s = snap(20 + seed * 3, seed)
            _, tape = tape_for(s, "candidate_a", seed=seed)
            g = methods.generate(s, "candidate_a", "u", tape)
            for e in g.evidence:
                if e["lane"] == "coverage":
                    self.assertTrue(e["protection_triggered"], "A took coverage without a risk")

    def test_uniform_follows_the_recorded_fisher_yates_choices_and_promises_nothing(self):
        s = snap(9, 3)
        raw, tape = tape_for(s, "fresh_uniform", seed=3)
        g = methods.generate(s, "fresh_uniform", "u", tape)
        ids = sorted(s["tracks"])
        out = list(ids)
        for i in range(len(out) - 1, 0, -1):
            j = raw["fisher_yates"][len(out) - 1 - i]
            out[i], out[j] = out[j], out[i]
        self.assertEqual(list(g.order), out)
        self.assertEqual(g.floors["satisfied"], None)
        self.assertFalse(g.floors["applicable"])

    def test_oldest_first_puts_never_listened_first_then_oldest_last_listen(self):
        s = snap(12, 4)
        _, tape = tape_for(s, "oldest_first", seed=4)
        g = methods.generate(s, "oldest_first", "u", tape)
        keys_kind = [(0 if s["tracks"][t]["last_listen_ms"] is None else 1,
                      s["tracks"][t]["last_listen_ms"] or 0) for t in g.order]
        self.assertEqual(keys_kind, sorted(keys_kind))
        self.assertEqual(g.floors["applicable"], False)

    def test_an_exact_tie_goes_to_the_lower_id_and_adjacent_keys_stay_apart(self):
        base = 0.5
        adjacent = math.nextafter(base, 1.0)
        self.assertNotEqual(base.hex(), adjacent.hex())
        keys = {"t0000": {"flexible": base.hex()}, "t0001": {"flexible": base.hex()},
                "t0002": {"flexible": adjacent.hex()}, "t0003": {"flexible": (0.25).hex()},
                "t0004": {"flexible": (0.75).hex()}, "t0005": {"flexible": (0.75).hex()}}
        s = {"pool_id": "all", "now_ms": NOW, "cycle": 1, "tracks": {
            t: {"artist": "", "album": "", "preference": "neutral", "last_listen_ms": None,
                "listens_ago": None, "exposure_ms": None, "exposure_listens_ago": None,
                "claim_open": True} for t in keys}}
        tape = {"race_keys": {t: {l: float.fromhex(v) for l, v in k.items()} for t, k in keys.items()},
                "fisher_yates": [], "tie_keys": {}, "reserved": {"first": [], "second": []}}
        g = methods.generate(s, "weights_only", "u", tape)
        # smallest key first: 0.25, then the 0.5 pair (lower id first), the
        # adjacent value just above 0.5, then the 0.75 pair
        self.assertEqual(list(g.order), ["t0003", "t0000", "t0001", "t0002", "t0004", "t0005"])
        for t in ("t0000", "t0001"):
            self.assertEqual(g.evidence[[e["track_id"] for e in g.evidence].index(t)]["race_key"], base)

    def test_unknown_metadata_never_clashes(self):
        s = {"pool_id": "all", "now_ms": NOW, "cycle": 1, "tracks": {
            f"t{i}": {"artist": "", "album": "", "preference": "neutral", "last_listen_ms": None,
                      "listens_ago": None, "exposure_ms": None, "exposure_listens_ago": None,
                      "claim_open": True} for i in range(12)}}
        _, tape = tape_for(s, "weights_only", seed=5)
        g = methods.generate(s, "weights_only", "u", tape)
        self.assertTrue(all(e["diversity_relaxation"] == "none" for e in g.evidence))

    def ranked_pool(self, artists, albums):
        """Keys in ascending id order, so each lane's rank order is t0, t1, ..."""
        n = len(artists)
        s = {"pool_id": "all", "now_ms": NOW, "cycle": 1, "tracks": {
            f"t{i}": {"artist": artists[i], "album": albums[i], "preference": "neutral",
                      "last_listen_ms": None, "listens_ago": None, "exposure_ms": None,
                      "exposure_listens_ago": None, "claim_open": True} for i in range(n)}}
        tape = {"race_keys": {f"t{i}": {"flexible": float(i)} for i in range(n)},
                "fisher_yates": [], "tie_keys": {}, "reserved": {"first": [], "second": []}}
        return methods.generate(s, "weights_only", "u", tape)

    def test_a_clean_candidate_is_preferred_over_relaxing_anything(self):
        g = self.ranked_pool(["solo"] * 5 + ["other"], ["one"] * 5 + ["two"])
        self.assertEqual([(e["track_id"], e["diversity_relaxation"]) for e in g.evidence][:3],
                         [("t0", "none"), ("t5", "none"), ("t1", "artist")])

    def test_diversity_relaxes_the_album_window_before_the_artist_window(self):
        # t1's album was just played but its artist was not: album relaxes
        # every later candidate shares the album, none shares an artist
        g = self.ranked_pool([f"a{i}" for i in range(6)], ["x"] * 6)
        self.assertEqual([(e["track_id"], e["diversity_relaxation"]) for e in g.evidence][:3],
                         [("t0", "none"), ("t1", "album"), ("t2", "album")])
        # with a clean candidate further down the ranking, nothing is relaxed
        g = self.ranked_pool([f"a{i}" for i in range(6)], ["x", "x", "c", "d", "e", "f"])
        self.assertEqual([(e["track_id"], e["diversity_relaxation"]) for e in g.evidence][:3],
                         [("t0", "none"), ("t2", "none"), ("t3", "none")])
        # t1's artist was just played and its album too: album first is not enough
        g = self.ranked_pool(["solo"] * 6, ["a", "b", "c", "d", "e", "f"])
        self.assertEqual([(e["track_id"], e["diversity_relaxation"]) for e in g.evidence][:3],
                         [("t0", "none"), ("t1", "artist"), ("t2", "artist")])

    def test_artist_window_is_three_and_album_window_is_five(self):
        # Only a pool with nothing clean left forces a relaxation, so each pool
        # here makes every remaining candidate clash.
        albums = [str(i) for i in range(9)]
        # position 3: artists so far [a, b]; a third 'a' is inside the 3-window
        g = self.ranked_pool(["a", "b", "a", "a", "a", "a", "a", "a", "a"], albums)
        self.assertEqual([e["diversity_relaxation"] for e in g.evidence][:5],
                         ["none", "none", "artist", "artist", "artist"])
        # "in the last 3 positions" means the three just placed: position 5 has
        # [b, c, d] behind it, so an artist from position 1 is free again
        g = self.ranked_pool(["a", "b", "c", "d", "a", "a", "a", "a", "a"], albums)
        self.assertEqual([e["diversity_relaxation"] for e in g.evidence][:6],
                         ["none", "none", "none", "none", "none", "artist"])
        # albums: five behind, and nothing clean left once '1' is blocked.
        # Position 6 has [1,2,3,4,5] behind it: '1' is blocked
        g = self.ranked_pool([f"a{i}" for i in range(9)], ["1", "2", "3", "4", "5", "1", "1", "1", "1"])
        self.assertEqual([e["diversity_relaxation"] for e in g.evidence][:6],
                         ["none"] * 5 + ["album"])
        # position 7 has [2,3,4,5,6] behind it: '1' is free; at 8 it is blocked again
        g = self.ranked_pool([f"a{i}" for i in range(9)], ["1", "2", "3", "4", "5", "6", "1", "1", "1"])
        self.assertEqual([e["diversity_relaxation"] for e in g.evidence][:8],
                         ["none"] * 7 + ["album"])

    def test_preferences_scale_flexible_weight_exactly_and_not_the_coverage_lane(self):
        view = {"track_id": "t", "artist": "a", "album": "b", "last_listen_ms": None,
                "listens_ago": None, "exposure_ms": None, "exposure_listens_ago": None,
                "claim_open": True}
        base = methods.weights("hybrid", {**view, "preference": "neutral"}, NOW)["coverage"]
        for pref, m in (("less", 0.5), ("neutral", 1.0), ("liked", 1.5), ("favorite", 2.0)):
            w = methods.weights("hybrid", {**view, "preference": pref}, NOW)
            self.assertAlmostEqual(w["flexible"], base * m, delta=1e-12)
            self.assertAlmostEqual(w["coverage"], base, delta=1e-12)

    def test_matched_preference_swaps_share_upstream_draws_and_keep_floors(self):
        # "Use the same base U for matched preference swaps."
        s = snap(24, 9)
        flipped = json.loads(json.dumps(s))
        for t in list(flipped["tracks"])[:8]:
            flipped["tracks"][t]["preference"] = "favorite"
        raw_a, tape_a = tape_for(s, "candidate_b", seed=9)
        raw_b, tape_b = tape_for(flipped, "candidate_b", seed=9)
        self.assertEqual(raw_a["upstream_uniforms"], raw_b["upstream_uniforms"])
        self.assertEqual(raw_a["reserved"], raw_b["reserved"])
        ga = methods.generate(s, "candidate_b", "u", tape_a)
        gb = methods.generate(flipped, "candidate_b", "u", tape_b)
        self.assertNotEqual(list(ga.order), list(gb.order))      # preference did move tracks
        self.assertEqual([t["feasible"] for t in ga.floors["targets"]],
                         [t["feasible"] for t in gb.floors["targets"]])  # floors did not move
        self.assertTrue(gb.floors["satisfied"] and ga.floors["satisfied"])

    def test_generation_refuses_what_it_cannot_honor(self):
        s = snap(4, 2)
        _, tape = tape_for(s, "candidate_a", seed=2)
        with self.assertRaises(ValueError):
            methods.generate(s, "candidate_a", "u", tape, ((70, 25), (30, 10)))
        with self.assertRaises(ValueError):
            methods.generate(s, "deck", "u", tape)
        with self.assertRaises(ValueError):
            methods.generate(s, "candidate_a", "u", tape, model="mood")


def load_fixture(name):
    directory = FIXTURE_ROOT / name
    return {f: json.loads((directory / f).read_text(encoding="utf-8"))
            for f in ("input.json", "actions.json", "tape.json", "expected.json")}


def snapshots_at_shuffles():
    """The snapshot each recorded shuffle read, rebuilt from the fixture's actions."""
    out = {}
    for make in scenarios.SCENARIOS:
        fid = make()["fixture_id"]
        fx = load_fixture(fid)
        world = listener.World([listener.Track(**t) for t in fx["input.json"]["tracks"].values()],
                               fx["input.json"]["pools"], fx["input.json"]["policy"],
                               fx["input.json"].get("claim_policy", "full_authorized_only"))
        for action in fx["actions.json"]:
            if action["op"] == "shuffle":
                unit = action["unit_id"]
                world.clock_ms = action.get("at_ms", world.clock_ms)  # as of this action's clock
                out[(fid, unit)] = methods.snapshot(world, action["pool"])
                g = fx["expected.json"]["generations"][unit]
                world.apply(action, {"unit_id": unit, "order": g["order"],
                                     "digest": g["digest"], "method": g["method"]})
            else:
                world.apply(action)
    return out


class RecordedFixtureTests(unittest.TestCase):
    """Invariants over every queue the committed fixtures recorded."""

    @classmethod
    def setUpClass(cls):
        cls.snapshots = snapshots_at_shuffles()
        cls.items = []
        for (fid, unit), snap in cls.snapshots.items():
            fx = load_fixture(fid)
            cls.items.append((fid, unit, fx["expected.json"]["generations"][unit],
                              fx["tape.json"]["units"][unit], fx["input.json"], snap))

    def test_every_recorded_queue_is_a_unique_permutation_of_its_pool(self):
        self.assertGreater(len(self.items), 40)
        for fid, unit, g, tape, inp, snap in self.items:
            self.assertEqual(sorted(g["order"]), sorted(snap["tracks"]), (fid, unit))
            self.assertEqual([e["track_id"] for e in g["evidence"]], g["order"])

    def test_recorded_weighted_queues_keep_the_hard_guard(self):
        for fid, unit, g, tape, inp, snap in self.items:
            if g["method"] not in ("candidate_a", "candidate_b", "weights_only"):
                continue
            model = inp["config"]["recency"]
            hard = {t: methods.hard_recent(model, v, snap["now_ms"])
                    for t, v in snap["tracks"].items()}
            guard = min(30, len(snap["tracks"]))
            remaining = set(snap["tracks"])
            for position, t in enumerate(g["order"], start=1):
                e = g["evidence"][position - 1]
                if position <= guard and hard[t]:
                    # permitted only as the least-recent fallback once nothing else is left
                    self.assertTrue(e["hard_fallback"], (fid, unit, position))
                    self.assertFalse(any(not hard[x] for x in remaining), (fid, unit, position))
                    least = min(remaining, key=lambda x: (
                        methods.fallback_r(model, snap["tracks"][x], snap["now_ms"]),
                        float.fromhex(tape["race_keys"][x]["flexible"]), x))
                    self.assertEqual(t, least, (fid, unit, position))
                remaining.discard(t)
            if g["method"] == "candidate_a":
                self.assertTrue(all(e["protection_triggered"] for e in g["evidence"]
                                    if e["lane"] == "coverage"), (fid, unit))

    def test_recorded_candidate_floors_are_met_and_truthfully_reported(self):
        for fid, unit, g, tape, inp, snap in self.items:
            if g["method"] not in ("candidate_a", "candidate_b"):
                continue
            opens = {t: v["claim_open"] for t, v in snap["tracks"].items()}
            n = len(g["order"])
            for target, (h, c) in zip(g["floors"]["targets"], inp["config"]["floors"]):
                got = sum(1 for t in g["order"][:min(h, n)] if opens[t])
                self.assertEqual(target["achieved"], got, (fid, unit))
                self.assertGreaterEqual(got, target["feasible"], (fid, unit, target))
                self.assertEqual(target["feasible"], min(c, min(h, n), target["available_open"]))
                self.assertEqual(target["relaxed"], target["feasible"] < c)
                self.assertEqual(target["binding"], (
                    "request" if target["feasible"] == c else
                    "horizon" if target["feasible"] == min(h, n) else "available_open"))
            self.assertTrue(g["floors"]["satisfied"], (fid, unit))
            self.assertTrue(g["floors"]["applicable"])

    def test_recorded_feasibility_equals_exhaustive_enumeration_on_small_pools(self):
        checked = 0
        for fid, unit, g, tape, inp, snap in self.items:
            n = len(g["order"])
            if g["method"] not in ("candidate_a", "candidate_b") or n > 7:
                continue
            checked += 1
            keys = {t: {l: float.fromhex(v) for l, v in k.items()}
                    for t, k in tape["race_keys"].items()}
            for target in g["floors"]["targets"]:
                self.assertEqual(target["available_open"],
                                 brute_force_max_open(snap, keys, target["effective_horizon"],
                                                      inp["config"]["recency"]), (fid, unit))
        self.assertGreaterEqual(checked, 8)

    def test_controls_owe_no_floor_and_report_none(self):
        for fid, unit, g, tape, inp, snap in self.items:
            if g["method"] in ("fresh_uniform", "oldest_first"):
                self.assertFalse(g["floors"]["applicable"], (fid, unit))
                self.assertIsNone(g["floors"]["satisfied"], (fid, unit))
                self.assertEqual(g["weights"], {})

    def test_recorded_weights_match_the_formulas_and_their_upstream_uniforms(self):
        for fid, unit, g, tape, inp, snap in self.items:
            if fid == "race-ties":
                continue  # a hand-set tape carries no real upstream uniforms
            for t, recorded in g["weights"].items():
                expected = methods.weights(inp["config"]["recency"], snap["tracks"][t],
                                           snap["now_ms"])
                for key in ("base", "soft", "coverage", "flexible", "r_full", "r_exposure",
                            "age_days"):
                    self.assertAlmostEqual(recorded[key], expected[key], delta=1e-12,
                                           msg=(fid, unit, key))
                for lane in tape["upstream_uniforms"][t]:
                    upstream = float.fromhex(tape["upstream_uniforms"][t][lane])
                    self.assertAlmostEqual(float.fromhex(tape["race_keys"][t][lane]),
                                           -math.log(upstream) / recorded[lane], delta=1e-9)

    def test_tape_integers_are_in_range_and_complete(self):
        for fid, unit, g, tape, inp, snap in self.items:
            n = len(g["order"])
            if g["method"] == "fresh_uniform":
                self.assertEqual(len(tape["fisher_yates"]), n - 1)
                for k, j in enumerate(tape["fisher_yates"]):
                    self.assertTrue(0 <= j <= n - 1 - k, (fid, unit))
            for name in ("first", "second"):
                positions = tape["reserved"][name]
                self.assertEqual(len(positions), len(set(positions)), (fid, unit, name))
            self.assertEqual(set(tape["race_keys"]), set(snap["tracks"]), (fid, unit))

    def test_hand_set_tape_orders_by_key_then_id(self):
        g = load_fixture("race-ties")["expected.json"]["generations"]["weights-only"]
        self.assertEqual(list(g["order"]), ["t0003", "t0000", "t0001", "t0002", "t0004", "t0005"])


if __name__ == "__main__":
    unittest.main()
