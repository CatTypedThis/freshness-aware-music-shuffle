"""Ticket 10 supplement: hand-computed scoped history expectations."""

import copy
import unittest

from validation.listener import ContractError, Track, World
from validation.tests.test_listener import full, partial


def policy(sleep="none", workout="none"):
    return {"general": {"all_songs": "none", "playlists": "none"},
            "overrides": [{"source": "sleep", "destination": "all", "mode": sleep},
                          {"source": "workout", "destination": "fav", "mode": workout}]}


class ScopedHistoryTests(unittest.TestCase):
    def setUp(self):
        self.w = World([Track(t, "a", "b", 200) for t in "abcde"],
                       [{"pool_id": p, "kind": "all_songs" if p == "all" else "playlist",
                         "members": list("abcde")} for p in ("all", "sleep", "workout", "fav")],
                       policy("full", "full"))

    def apply_history(self, pol, start=0, end=None, routes=None):
        return self.w.apply({"op": "policy", "policy": pol, "apply_history": True,
                             "history_scope": {"routes": routes or [["workout", "fav"]],
                                               "start_seq": start,
                                               "end_seq": self.w.seq if end is None else end}})

    def test_unrelated_future_only_route_keeps_its_old_effect(self):
        full(self.w, "s1", "a", 0, 200, "sleep")
        self.w.apply({"op": "policy", "policy": policy("none", "full")})
        full(self.w, "s2", "b", 300000, 200, "sleep")
        full(self.w, "w1", "c", 600000, 200, "workout")
        before = copy.deepcopy(self.w.pools["all"].to_dict())
        self.apply_history(policy())
        self.assertEqual(self.w.pools["all"].to_dict(), before)
        self.assertEqual(self.w.pools["all"].counter, 1)
        self.assertEqual(self.w.pools["all"].tracks["a"].last_listen_ms, 200000)
        self.assertEqual(self.w.pools["fav"].counter, 0)

    def test_inferred_scope_changes_only_effective_routes(self):
        full(self.w, "s", "a", 0, 200, "sleep")
        self.w.apply({"op": "policy", "policy": policy("none", "full")})
        full(self.w, "w", "b", 300000, 200, "workout")
        out = self.w.apply({"op": "policy", "policy": policy(), "apply_history": True})
        self.assertEqual(out[-1]["scope"]["routes"], [["workout", "fav"]])
        self.assertEqual(self.w.pools["all"].counter, 1)
        self.assertEqual(self.w.pools["fav"].counter, 0)

    def test_fact_uses_encounter_policy_even_if_policy_changed_mid_encounter(self):
        self.w.apply({"op": "start", "encounter_id": "s", "track_id": "a", "source_pool": "sleep"})
        self.w.apply({"op": "policy", "policy": policy("none", "full")})
        self.w.apply({"op": "end", "encounter_id": "s", "final_position_seconds": 200,
                      "at_ms": 200000})
        self.apply_history(policy())
        self.assertEqual(self.w.pools["all"].counter, 1)
        source = [f for f in self.w.facts if f["kind"] == "qualified"][0]
        self.assertEqual(source["policy_epoch"], 0)

    def test_range_overlay_survives_reload_repeat_and_another_route(self):
        full(self.w, "w0", "a", 0, 200, "workout")
        start = self.w.seq
        full(self.w, "w1", "b", 300000, 200, "workout")
        end = self.w.seq
        self.w.apply({"op": "policy", "policy": policy()})
        full(self.w, "w2", "c", 600000, 200, "workout")
        full(self.w, "direct", "d", 900000, 200, "fav")
        partial(self.w, "credit", "e", 1200000, 40, "fav")
        original = copy.deepcopy([f for f in self.w.facts if f["kind"] in ("meaningful", "qualified")])
        self.apply_history(policy(), start, end)
        self.assertEqual(self.w.pools["fav"].counter, 2)
        self.assertEqual(self.w.pools["fav"].tracks["a"].last_listen_ms, 200000)
        self.assertIsNone(self.w.pools["fav"].tracks["b"].last_listen_ms)
        self.assertIsNone(self.w.pools["fav"].tracks["c"].last_listen_ms)
        self.assertEqual(self.w.pools["fav"].tracks["d"].last_listen_ms, 1100000)
        self.assertEqual(self.w.pools["fav"].tracks["e"].credit, 40)
        self.w.apply({"op": "reload"})
        once = copy.deepcopy(self.w.pools["fav"].to_dict())
        self.apply_history(policy(), start, end)
        self.apply_history(policy("partial"), routes=[["sleep", "all"]])
        self.assertEqual(self.w.pools["fav"].to_dict(), once)
        self.assertEqual([f for f in self.w.facts if f["kind"] in ("meaningful", "qualified")], original)
        self.apply_history(policy(workout="full"), start, end)
        self.assertEqual(self.w.pools["fav"].counter, 3)
        self.assertEqual(self.w.pools["fav"].tracks["b"].last_listen_ms, 500000)
        self.assertIsNone(self.w.pools["fav"].tracks["c"].last_listen_ms)

    def test_invalid_scope_refuses_without_mutation(self):
        for scope in ({"routes": [["fav", "fav"]], "start_seq": 0, "end_seq": 0},
                      {"routes": [["missing", "all"]], "start_seq": 0, "end_seq": 0},
                      {"routes": [["sleep", "all"]], "start_seq": 0, "end_seq": 1},
                      {"routes": [["sleep", "all"]], "start_seq": -1, "end_seq": 0}):
            before = copy.deepcopy(self.w.to_dict())
            with self.assertRaises(ContractError):
                self.w.apply({"op": "policy", "policy": policy(), "apply_history": True,
                              "history_scope": scope})
            self.assertEqual(self.w.to_dict(), before)

    def test_removed_member_keeps_direct_credit_on_unrelated_and_selected_destinations(self):
        partial(self.w, "s", "a", 0, 40, "sleep")
        partial(self.w, "f", "b", 300000, 40, "fav")
        for pool, track in (("sleep", "a"), ("fav", "b")):
            self.w.apply({"op": "membership", "pool": pool, "remove": [track]})
        self.apply_history(policy())
        self.w.apply({"op": "reload"})
        for pool, track in (("sleep", "a"), ("fav", "b")):
            self.assertEqual(self.w.pools[pool].tracks[track].credit, 40)
            self.w.apply({"op": "membership", "pool": pool, "add": [track]})
            self.assertEqual(self.w.pools[pool].tracks[track].credit, 40)

    def test_import_before_direct_credit_is_removed_without_losing_later_credit(self):
        full(self.w, "w", "a", 0, 200, "workout")
        partial(self.w, "f", "a", 300000, 40, "fav")
        self.assertEqual(self.w.pools["fav"].tracks["a"].credit, 40)
        self.apply_history(policy())
        self.assertEqual(self.w.pools["fav"].tracks["a"].credit, 40)

    def test_direct_credit_survives_removal_of_imported_cycle_rollover(self):
        self.w = World([Track(t, "a", "b", 160) for t in "ab"],
                       [{"pool_id": p, "kind": "playlist", "members": list("ab")}
                        for p in ("workout", "fav")],
                       {"general": {"all_songs": "none", "playlists": "full"}, "overrides": []})
        full(self.w, "w0", "a", 0, 160, "workout")
        full(self.w, "w1", "b", 300000, 160, "workout")
        partial(self.w, "f0", "a", 600000, 40, "fav")
        self.assertEqual(self.w.pools["fav"].cycle, 2)
        self.apply_history({"general": {"all_songs": "none", "playlists": "none"}, "overrides": []})
        self.assertEqual(self.w.pools["fav"].cycle, 1)
        self.assertEqual(self.w.pools["fav"].tracks["a"].credit, 40)
        partial(self.w, "f1", "a", 900000, 40, "fav")
        self.assertEqual(self.w.pools["fav"].tracks["a"].last_listen_ms, 940000)
