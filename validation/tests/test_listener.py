"""listening/2 rules against hand-computed expectations.

Each test states the rule from consolidated spec section 3 and the value the
contract requires, independent of any recorded fixture.
"""

from __future__ import annotations

import sys
import unittest

from validation import listener
from validation.listener import ContractError, Track, World

DAY = 86_400_000
HOUR = 3_600_000
T0 = 1_700_000_000_000
OFF = {"general": {"all_songs": "none", "playlists": "none"}, "overrides": []}


def world(tracks, pools=None, policy=None):
    pools = pools or [{"pool_id": "all", "kind": "all_songs",
                       "members": [t.track_id for t in tracks]}]
    return World(tracks, pools, policy or OFF)


def full(w, encounter, track_id, at, duration, pool="all"):
    w.apply({"op": "start", "encounter_id": encounter, "track_id": track_id,
             "source_pool": pool, "at_ms": at})
    return w.apply({"op": "end", "encounter_id": encounter, "reason": "natural_completion",
                    "natural_end": True, "final_position_seconds": float(duration),
                    "at_ms": at + int(duration * 1000)})


def partial(w, encounter, track_id, at, seconds, pool="all", reason="skipped"):
    w.apply({"op": "start", "encounter_id": encounter, "track_id": track_id,
             "source_pool": pool, "at_ms": at})
    return w.apply({"op": "end", "encounter_id": encounter, "reason": reason,
                    "natural_end": False, "final_position_seconds": float(seconds),
                    "at_ms": at + int(seconds * 1000)})


def claim(w, track_id, pool="all"):
    return w.pools[pool].claims[track_id].status


def types(events):
    return [e["type"] for e in events]


class CreditTests(unittest.TestCase):
    def setUp(self):
        self.w = world([Track("a", "x", "y", 160.0), Track("b", "x", "y", 60.0),
                        Track("c", "x", "y", 300.0)])

    def test_separate_brief_encounters_never_accumulate(self):
        # "Separate 20-second encounters do not accumulate coverage credit."
        partial(self.w, "e1", "a", T0, 20)
        partial(self.w, "e2", "a", T0 + HOUR, 20)
        self.assertEqual(self.w.pools["all"].tracks["a"].credit, 0.0)
        self.assertEqual(claim(self.w, "a"), "open")

    def test_credit_banks_the_whole_encounter_at_the_boundary(self):
        # "At that boundary credit the whole encounter once, then subsequent increments."
        self.w.apply({"op": "start", "encounter_id": "e", "track_id": "a", "source_pool": "all",
                      "at_ms": T0})
        self.w.apply({"op": "checkpoint", "encounter_id": "e", "position_seconds": 29.0,
                      "at_ms": T0 + 29_000})
        self.assertEqual(self.w.pools["all"].tracks["a"].credit, 0.0)
        events = self.w.apply({"op": "checkpoint", "encounter_id": "e", "position_seconds": 35.0,
                               "at_ms": T0 + 35_000})
        self.assertEqual(self.w.pools["all"].tracks["a"].credit, 35.0)
        self.assertEqual(types(events), ["meaningful_exposure"])

    def test_forty_plus_forty_qualifies_a_160_second_track(self):
        # threshold max(30, min(240, 160/2)) = 80
        partial(self.w, "e1", "a", T0, 40)
        self.assertEqual(claim(self.w, "a"), "open")
        events = partial(self.w, "e2", "a", T0 + HOUR, 40)
        self.assertEqual(types(events), ["meaningful_exposure", "claim_closed", "qualified",
                                         "encounter_ended"])
        self.assertEqual(self.w.pools["all"].tracks["a"].credit, 0.0)  # next encounter starts at zero

    def test_exactly_thirty_seconds_is_meaningful_and_no_more(self):
        # "A 30-second exposure alone does not close a claim unless the listened
        # threshold is also reached": for 300s the threshold is 150.
        events = partial(self.w, "e", "c", T0, 30)
        self.assertEqual(types(events), ["meaningful_exposure", "encounter_ended"])
        self.assertEqual(claim(self.w, "c"), "open")

    def test_thirty_seconds_closes_a_claim_whose_threshold_is_thirty(self):
        # max(30, min(240, 60/2)) = 30
        events = partial(self.w, "e", "b", T0, 30)
        self.assertIn("claim_closed", types(events))

    def test_meaningful_only_while_the_claim_is_open_but_repeats_qualify(self):
        events = full(self.w, "e1", "a", T0, 160)
        self.assertIn("meaningful_exposure", types(events))
        events = full(self.w, "e2", "a", T0 + 1_000_000, 160)
        self.assertNotIn("meaningful_exposure", types(events))
        self.assertIn("qualified", types(events))
        self.assertEqual(self.w.source_ordinal, 2)  # a new repeat qualifies independently

    def test_brief_encounters_still_count_as_delivery(self):
        # "Delivery totals include brief encounters."
        partial(self.w, "e", "a", T0, 12)
        self.assertEqual(self.w.encounter.countable_seconds, 12.0)


class ShortTrackTests(unittest.TestCase):
    def setUp(self):
        self.w = world([Track("s", "x", "y", 20.0)])

    def test_natural_end_qualifies(self):
        events = full(self.w, "e", "s", T0, 20)
        self.assertIn("qualified", types(events))
        # closing the pool's only claim rolls the cycle at once
        self.assertEqual(types(events), ["claim_closed", "cycle_rollover", "qualified",
                                         "encounter_ended"])
        self.assertEqual(self.w.pools["all"].cycle, 2)

    def test_seek_to_the_end_does_not_qualify(self):
        # "never after seeking to the end"
        self.w.apply({"op": "start", "encounter_id": "e", "track_id": "s", "source_pool": "all",
                      "at_ms": T0})
        self.w.apply({"op": "checkpoint", "encounter_id": "e", "position_seconds": 20.0,
                      "seeked": True, "at_ms": T0 + 1000})
        events = self.w.apply({"op": "end", "encounter_id": "e", "reason": "natural_completion",
                               "natural_end": True, "seek_to_end": True, "at_ms": T0 + 1000})
        self.assertNotIn("qualified", types(events))
        self.assertEqual(claim(self.w, "s"), "open")

    def test_interrupted_short_track_does_not_qualify(self):
        events = partial(self.w, "e", "s", T0, 19.0, reason="interrupted")
        self.assertNotIn("qualified", types(events))

    def test_short_track_within_tolerance_of_its_end_qualifies(self):
        self.w.apply({"op": "start", "encounter_id": "e", "track_id": "s", "source_pool": "all",
                      "at_ms": T0})
        events = self.w.apply({"op": "end", "encounter_id": "e", "reason": "natural_completion",
                               "natural_end": True, "final_position_seconds": 20.0 - 5e-10,
                               "at_ms": T0 + 20_000})
        self.assertIn("qualified", types(events))


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.w = world([Track("d", "x", "y", 300.0)])

    def start(self):
        self.w.apply({"op": "start", "encounter_id": "e", "track_id": "d", "source_pool": "all",
                      "at_ms": T0})

    def test_paused_seeking_buffering_and_mute_deliver_nothing(self):
        self.start()
        self.w.apply({"op": "checkpoint", "encounter_id": "e", "position_seconds": 10.0,
                      "at_ms": T0 + 10_000})
        for flag in ("paused", "seeked", "buffering", "muted"):
            self.w.apply({"op": "checkpoint", "encounter_id": "e", "position_seconds": 20.0,
                          flag: True, "at_ms": T0 + 20_000})
            self.assertEqual(self.w.encounter.countable_seconds, 10.0, flag)

    def test_final_interval_is_banked_at_the_real_stop_position(self):
        # ticket 15's defect: the interval before a skip must not be lost
        self.start()
        self.w.apply({"op": "checkpoint", "encounter_id": "e", "position_seconds": 25.0,
                      "at_ms": T0 + 25_000})
        events = self.w.apply({"op": "end", "encounter_id": "e", "reason": "skipped",
                               "natural_end": False, "final_position_seconds": 31.0,
                               "at_ms": T0 + 31_000})
        self.assertEqual(self.w.encounter.countable_seconds, 31.0)
        self.assertEqual(types(events), ["meaningful_exposure", "encounter_ended"])

    def test_end_at_the_last_checkpoint_banks_nothing(self):
        self.start()
        self.w.apply({"op": "checkpoint", "encounter_id": "e", "position_seconds": 29.9,
                      "at_ms": T0 + 29_900})
        events = self.w.apply({"op": "end", "encounter_id": "e", "reason": "skipped",
                               "natural_end": False, "final_position_seconds": 29.9,
                               "at_ms": T0 + 30_000})
        self.assertEqual(types(events), ["encounter_ended"])

    def test_backward_position_change_delivers_nothing(self):
        self.start()
        self.w.apply({"op": "checkpoint", "encounter_id": "e", "position_seconds": 40.0,
                      "at_ms": T0 + 40_000})
        self.w.apply({"op": "checkpoint", "encounter_id": "e", "position_seconds": 10.0,
                      "at_ms": T0 + 41_000})
        self.assertEqual(self.w.encounter.countable_seconds, 40.0)

    def test_only_one_encounter_is_open_at_a_time(self):
        self.start()
        with self.assertRaises(ContractError):
            self.w.apply({"op": "start", "encounter_id": "other", "track_id": "d",
                          "source_pool": "all", "at_ms": T0 + 1})


class RecencyTests(unittest.TestCase):
    def setUp(self):
        self.tracks = [Track(f"t{i}", "x", "y", 200.0) for i in range(3)]
        self.w = world(self.tracks)

    def listen(self, track_id, at, n_before=0):
        for i in range(n_before):
            full(self.w, f"pre{i}", "t2", at - (n_before - i) * 600_000, 200)
        full(self.w, f"main{n_before}", track_id, at, 200)

    def view(self, track_id, now):
        from validation import methods
        return methods.snapshot(self.w, "all", now)["tracks"][track_id]

    def test_hybrid_hard_recency_needs_both_anchors_unreleased(self):
        # v1 used OR; the contract is t < 7 AND l < 30.
        from validation import methods
        now = T0 + 40 * DAY
        self.listen("t0", now - 3 * DAY)                      # 3 days, l = 0: hard
        self.assertTrue(methods.hard_recent("hybrid", self.view("t0", now), now))

    def test_count_release_leaves_the_time_only_guard_in_force(self):
        from validation import methods
        now = T0 + 40 * DAY
        full(self.w, "main", "t1", now - 3 * DAY, 200)
        for i in range(30):                                    # 30 later listens: l = 30
            full(self.w, f"post{i}", "t2", now - 2 * DAY + i * 600_000, 200)
        view = self.view("t1", now)
        self.assertFalse(methods.hard_recent("hybrid", view, now))    # released by count
        self.assertTrue(methods.hard_recent("time_only", view, now))  # each model has its own guard
        self.assertFalse(methods.hard_recent("count_only", view, now))

    def test_time_release_leaves_the_count_only_guard_in_force(self):
        from validation import methods
        now = T0 + 40 * DAY
        full(self.w, "old", "t0", now - 8 * DAY, 200)           # 8 days, l = 0
        view = self.view("t0", now)
        self.assertFalse(methods.hard_recent("hybrid", view, now))     # released by time
        self.assertTrue(methods.hard_recent("count_only", view, now))
        self.assertFalse(methods.hard_recent("time_only", view, now))

    def test_exact_day_boundary_releases(self):
        from validation import methods
        now = T0 + 40 * DAY
        full(self.w, "e", "t0", now - 7 * DAY - 200_000, 200)   # qualified exactly 7 days before now
        view = methods.snapshot(self.w, "all", now)["tracks"]["t0"]
        self.assertFalse(methods.hard_recent("hybrid", view, now))
        self.assertEqual(methods.recency("hybrid", view, now)["full"], 0.0)

    def test_other_qualifying_events_advance_but_ignored_foreign_events_do_not(self):
        # a foreign listen under a "none" route does not advance this pool's counter
        pools = [{"pool_id": "all", "kind": "all_songs", "members": ["t0", "t1", "t2"]},
                 {"pool_id": "sleep", "kind": "playlist", "members": ["t2"]}]
        w = world(self.tracks, pools)
        full(w, "a", "t0", T0, 200)
        full(w, "b", "t2", T0 + 10_000_000, 200, pool="sleep")
        self.assertEqual(w.pools["all"].counter, 1)
        self.assertEqual(w.pools["all"].tracks["t0"].listens_ago(1), 0)

    def test_weights_follow_the_fixed_formulas(self):
        from validation import methods
        import math
        now = T0 + 40 * DAY
        view = {"track_id": "t", "artist": "x", "album": "y", "preference": "liked",
                "last_listen_ms": now - int(3.5 * DAY), "listens_ago": 15, "exposure_ms": None,
                "exposure_listens_ago": None, "claim_open": True}
        w = methods.weights("hybrid", view, now)
        base = (1.0 + 0.55 * math.log1p(3.5 / 7.0)) * 1.18
        self.assertAlmostEqual(w["base"], base, delta=1e-12)
        self.assertAlmostEqual(w["soft"], 1.0 - 0.95 * 0.5, delta=1e-12)   # min(0.5, 0.5) linear
        self.assertAlmostEqual(w["coverage"], base * 0.525, delta=1e-12)
        self.assertAlmostEqual(w["flexible"], base * 0.525 * 1.5, delta=1e-12)
        never = {**view, "last_listen_ms": None, "listens_ago": None}
        wn = methods.weights("hybrid", never, now)
        self.assertAlmostEqual(wn["base"], (1.0 + 0.55 * math.log1p(1460.0 / 7.0)) * 1.18, delta=1e-12)
        self.assertEqual(wn["soft"], 1.0)                                  # never listened: no penalty

    def test_exposure_only_recency_works_without_a_previous_full_listen(self):
        from validation import methods
        now = T0 + 40 * DAY
        view = {"track_id": "t", "artist": "x", "album": "y", "preference": "neutral",
                "last_listen_ms": None, "listens_ago": None,
                "exposure_ms": now - int(1.75 * DAY), "exposure_listens_ago": 7,
                "claim_open": True}
        w = methods.weights("hybrid", view, now)
        self.assertAlmostEqual(w["r_exposure"], 0.75, delta=1e-12)          # min(0.75, 1 - 7/30)
        self.assertAlmostEqual(w["soft"], 1.0 - 0.475 * 0.75, delta=1e-12)   # half the penalty
        self.assertEqual(w["age_days"], 1460.0)

    def test_effects_combine_with_the_smaller_multiplier_not_a_product(self):
        from validation import methods
        now = T0 + 40 * DAY
        view = {"track_id": "t", "artist": "x", "album": "y", "preference": "neutral",
                "last_listen_ms": now - int(1.0 * DAY), "listens_ago": 4,
                "exposure_ms": now - int(5.0 * DAY), "exposure_listens_ago": 21,
                "claim_open": False}
        w = methods.weights("hybrid", view, now)
        full_multiplier = max(0.05, 1.0 - 0.95 * (1.0 - 1.0 / 7.0))
        exposure_multiplier = max(0.05, 1.0 - 0.475 * (1.0 - 5.0 / 7.0))
        self.assertAlmostEqual(w["soft"], min(full_multiplier, exposure_multiplier), delta=1e-12)

    def test_soft_multiplier_never_drops_below_five_percent(self):
        from validation import methods
        now = T0
        view = {"track_id": "t", "artist": "x", "album": "y", "preference": "neutral",
                "last_listen_ms": now, "listens_ago": 0, "exposure_ms": None,
                "exposure_listens_ago": None, "claim_open": False}
        self.assertAlmostEqual(methods.weights("hybrid", view, now)["soft"], 0.05, delta=1e-15)


class CycleTests(unittest.TestCase):
    def setUp(self):
        self.tracks = [Track(f"t{i}", "x", "y", 200.0) for i in range(4)]
        self.w = world(self.tracks)

    def test_closing_the_last_open_claim_rolls_the_cycle_and_reopens_with_zero_credit(self):
        for i in range(4):
            events = full(self.w, f"e{i}", f"t{i}", T0 + i * 10_000_000, 200)
        self.assertEqual(self.w.pools["all"].cycle, 2)
        self.assertEqual([claim(self.w, f"t{i}") for i in range(4)], ["open"] * 4)
        self.assertTrue(all(self.w.pools["all"].tracks[f"t{i}"].credit == 0.0 for i in range(4)))
        # history survives the rollover: the last listens are still recent facts
        self.assertIsNotNone(self.w.pools["all"].tracks["t0"].last_listen_ms)

    def test_a_qualification_closes_one_claim_and_never_opens_another(self):
        full(self.w, "e0", "t0", T0, 200)
        events = full(self.w, "e1", "t0", T0 + 10_000_000, 200)
        self.assertEqual(types(events).count("claim_closed"), 0)
        self.assertEqual(self.w.pools["all"].cycle, 1)

    def test_tombstone_readd_in_the_same_cycle_restores_the_closed_claim(self):
        full(self.w, "e0", "t0", T0, 200)
        self.w.apply({"op": "membership", "pool": "all", "remove": ["t0"], "at_ms": T0 + DAY})
        events = self.w.apply({"op": "membership", "pool": "all", "add": ["t0"],
                               "at_ms": T0 + 2 * DAY})
        self.assertEqual(types(events), ["claim_restored"])
        self.assertEqual(claim(self.w, "t0"), "closed")

    def test_removal_cancels_a_claim_it_does_not_satisfy_it(self):
        events = self.w.apply({"op": "membership", "pool": "all", "remove": ["t0"], "at_ms": T0})
        self.assertEqual(types(events), ["claim_cancelled"])
        self.assertNotIn("t0", self.w.pools["all"].claims)

    def test_removing_the_last_open_claim_of_a_nonempty_pool_rolls_over(self):
        for i in (1, 2, 3):
            full(self.w, f"e{i}", f"t{i}", T0 + i * 10_000_000, 200)
        events = self.w.apply({"op": "membership", "pool": "all", "remove": ["t0"],
                               "at_ms": T0 + DAY})
        self.assertEqual(types(events), ["claim_cancelled", "cycle_rollover"])

    def test_an_empty_pool_stays_dormant_until_its_first_insertion(self):
        full(self.w, "e0", "t0", T0, 200)
        self.w.apply({"op": "membership", "pool": "all", "remove": ["t0", "t1", "t2", "t3"],
                      "at_ms": T0 + DAY})
        self.assertEqual(self.w.pools["all"].cycle, 1)
        self.w.tracks["t5"] = Track("t5", "x", "y", 100.0)
        events = self.w.apply({"op": "membership", "pool": "all", "add": ["t5"],
                               "at_ms": T0 + 2 * DAY})
        self.assertEqual(types(events), ["claim_opened"])
        self.assertEqual(self.w.pools["all"].cycle, 2)
        self.assertEqual(claim(self.w, "t5"), "open")

    def test_readd_after_the_pool_rolled_over_opens_a_claim(self):
        full(self.w, "e0", "t0", T0, 200)                                # t0 closed
        self.w.apply({"op": "membership", "pool": "all", "remove": ["t0"], "at_ms": T0 + DAY})
        for i in (1, 2, 3):                                              # last open: rollover
            full(self.w, f"e{i}", f"t{i}", T0 + DAY + i * 10_000_000, 200)
        self.assertEqual(self.w.pools["all"].cycle, 2)
        events = self.w.apply({"op": "membership", "pool": "all", "add": ["t0"],
                               "at_ms": T0 + 3 * DAY})
        self.assertEqual(types(events), ["claim_opened"])
        self.assertEqual(claim(self.w, "t0"), "open")


class ClockAndPurityTests(unittest.TestCase):
    def setUp(self):
        self.w = world([Track("a", "x", "y", 200.0), Track("b", "x", "y", 200.0)])

    def test_the_logical_clock_must_move_forward(self):
        self.w.apply({"op": "start", "encounter_id": "e", "track_id": "a", "source_pool": "all",
                      "at_ms": T0 + 1000})
        with self.assertRaises(ContractError):
            self.w.apply({"op": "end", "encounter_id": "e", "reason": "skipped",
                          "at_ms": T0})
        with self.assertRaises(ContractError):
            self.w.apply({"op": "end", "encounter_id": "e", "reason": "skipped", "at_ms": "late"})

    def test_no_system_clock_file_or_socket_is_consulted(self):
        import builtins
        import inspect
        import time
        from validation import draws, methods
        opened = []
        active = [True]

        def audit(event, args):
            if active[0] and (event == "open" or event.startswith("socket.")):
                opened.append(event)
        sys.addaudithook(audit)
        names = ("time", "monotonic", "monotonic_ns", "perf_counter", "time_ns", "localtime",
                 "gmtime")
        real = {name: getattr(time, name) for name in names}
        real_open = builtins.open

        def refuse(*a, **k):
            raise AssertionError("system clock or file consulted")
        try:
            for name in names:
                setattr(time, name, refuse)
            builtins.open = refuse
            full(self.w, "e1", "a", T0, 200)
            partial(self.w, "e2", "b", T0 + DAY, 45)
            events = self.w.apply({"op": "reload", "at_ms": T0 + 2 * DAY})
            # the generator and the draw stream run under the same prohibition
            snap = methods.snapshot(self.w, "all")
            w = {t: {"flexible": 1.0, "coverage": 1.0} for t in snap["tracks"]}
            unit = {"allocation_version": "a", "root": "r", "fixture_id": "f",
                    "method": "candidate_b", "unit_id": "u"}
            tape = draws.load_tape(draws.build_tape(unit, w, ["flexible", "coverage"], len(w),
                                                    (30, 70)))
            methods.generate(snap, "candidate_b", "u", tape)
        finally:
            for name, value in real.items():
                setattr(time, name, value)
            builtins.open = real_open
            active[0] = False
        self.assertEqual(opened, [])
        for module in (listener, methods, draws):
            source = inspect.getsource(module).replace(
                "from __future__ import annotations", "")
            self.assertNotIn("datetime", source)
            self.assertNotIn("time.", source)
            self.assertNotIn("open(", source)

    def test_save_and_reload_preserve_everything_twice_from_a_nonzero_origin(self):
        origin = 5_000_500_250
        full(self.w, "e1", "a", origin + DAY, 200)
        def stored():  # everything the reload carries; the clock legitimately moves on
            return {k: v for k, v in self.w.state_view().items() if k != "clock_ms"}
        first = listener.digest(stored())
        self.w.apply({"op": "reload", "at_ms": origin + 2 * DAY})
        second = listener.digest(stored())
        self.w.apply({"op": "reload", "at_ms": origin + 2 * DAY})
        third = listener.digest(stored())
        self.assertEqual(first, second)  # the first reload already preserves everything
        self.assertEqual(second, third)
        # elapsed time is still measured from the recorded events after reload
        partial(self.w, "e2", "b", origin + 3 * DAY, 40)
        self.assertEqual(self.w.pools["all"].tracks["b"].exposure_ms, origin + 3 * DAY + 40_000)

    def test_an_open_encounter_survives_a_reload(self):
        self.w.apply({"op": "start", "encounter_id": "e", "track_id": "a", "source_pool": "all",
                      "at_ms": T0})
        self.w.apply({"op": "checkpoint", "encounter_id": "e", "position_seconds": 20.0,
                      "at_ms": T0 + 20_000})
        self.w.apply({"op": "reload", "at_ms": T0 + 20_000})
        events = self.w.apply({"op": "checkpoint", "encounter_id": "e", "position_seconds": 40.0,
                               "at_ms": T0 + 40_000})
        self.assertEqual(types(events), ["meaningful_exposure"])
        self.assertEqual(self.w.encounter.countable_seconds, 40.0)


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.tracks = [Track(f"t{i}", "x", "y", 200.0) for i in range(3)]
        self.pools = [{"pool_id": "all", "kind": "all_songs", "members": ["t0", "t1", "t2"]},
                      {"pool_id": "sleep", "kind": "playlist", "members": ["t0", "t1", "t2"]}]
        self.t1 = T0 + 100 * DAY  # after these, a t0 listen at T0 is long released

    def policy(self, **kw):
        base = {"general": {"all_songs": kw.get("all_songs", "none"),
                            "playlists": kw.get("playlists", "none")}, "overrides": []}
        for (src, dst), mode in kw.get("overrides", {}).items():
            base["overrides"].append({"source": src, "destination": dst, "mode": mode})
        return base

    def test_default_off_listening_elsewhere_has_no_effect_on_all_songs(self):
        w = world(self.tracks, self.pools)
        events = full(w, "e", "t0", self.t1, 200, pool="sleep")
        self.assertNotIn("dest_effect", types(events))
        self.assertIsNone(w.pools["all"].tracks["t0"].last_listen_ms)
        self.assertEqual(claim(w, "t0"), "open")       # All Songs' own claim is untouched
        self.assertEqual(claim(w, "t0", "sleep"), "closed")  # the source fact is real and full

    def test_partial_route_applies_exposure_only(self):
        w = world(self.tracks, self.pools, self.policy(all_songs="partial"))
        events = full(w, "e", "t0", self.t1, 200, pool="sleep")
        effects = [e for e in events if e["type"] == "dest_effect"]
        self.assertEqual([(e["dest"], e["effect"]) for e in effects], [("all", "partial")])
        self.assertEqual(w.pools["all"].counter, 0)            # no qualifying event
        self.assertEqual(claim(w, "t0"), "open")               # no claim satisfaction
        # the helper delivers the whole track in one end event: that is the exposure time
        self.assertEqual(w.pools["all"].tracks["t0"].exposure_ms, self.t1 + 200_000)
        self.assertIsNone(w.pools["all"].tracks["t0"].last_listen_ms)  # no hard recency

    def test_brief_source_encounter_imports_nothing(self):
        w = world(self.tracks, self.pools, self.policy(all_songs="full"))
        events = partial(w, "e", "t0", self.t1, 10, pool="sleep")
        self.assertNotIn("dest_effect", types(events))
        self.assertIsNone(w.pools["all"].tracks["t0"].exposure_ms)

    def test_full_route_upgrades_a_meaningful_encounter_once(self):
        w = world(self.tracks, self.pools, self.policy(all_songs="full"))
        events = full(w, "e", "t0", self.t1, 200, pool="sleep")
        effects = [e for e in events if e["type"] == "dest_effect"]
        self.assertEqual([(e["dest"], e["effect"], e["replaces"]) for e in effects],
                         [("all", "partial", None), ("all", "full", "partial")])
        self.assertEqual(claim(w, "t0"), "closed")
        self.assertEqual(w.pools["all"].counter, 1)
        self.assertEqual(w.pools["all"].tracks["t0"].last_listen_ms, self.t1 + 200_000)

    def test_partial_route_does_not_repeat_a_partial_effect_at_qualification(self):
        w = world(self.tracks, self.pools, self.policy(all_songs="partial"))
        events = full(w, "e", "t0", self.t1, 200, pool="sleep")
        effects = [e for e in events if e["type"] == "dest_effect"]
        self.assertEqual(len(effects), 1)
        self.assertEqual(w.pools["all"].tracks["t0"].exposure_ms, self.t1 + 200_000)  # original time

    def test_short_track_qualification_is_downgraded_to_partial_on_a_partial_route(self):
        w = world([Track("s", "x", "y", 15.0)], [
            {"pool_id": "all", "kind": "all_songs", "members": ["s"]},
            {"pool_id": "sleep", "kind": "playlist", "members": ["s"]}],
            self.policy(all_songs="partial"))
        events = full(w, "e", "s", self.t1, 15, pool="sleep")
        self.assertIn(("qualified", "natural_end"),
                      [(e["type"], e.get("how")) for e in events])
        self.assertNotIn("meaningful_exposure", types(events))   # no fabricated 30s exposure
        self.assertEqual([e["effect"] for e in events if e["type"] == "dest_effect"], ["partial"])

    def test_explicit_exception_beats_the_general_default_and_inherit_reverts(self):
        pol = self.policy(all_songs="partial", overrides={("sleep", "all"): "none"})
        w = world(self.tracks, self.pools, pol)
        events = full(w, "e0", "t0", self.t1, 200, pool="sleep")
        self.assertNotIn("dest_effect", types(events))           # exception wins over the default
        revert = self.policy(all_songs="partial", overrides={("sleep", "all"): "inherit"})
        w.apply({"op": "policy", "policy": revert, "at_ms": self.t1 + DAY})
        self.assertEqual(w.policy["overrides"], [])               # inheritance: exception removed
        events = full(w, "e1", "t1", self.t1 + 2 * DAY, 200, pool="sleep")
        self.assertIn("dest_effect", types(events))              # now follows the general default

    def test_changing_the_general_default_moves_inheritors_and_keeps_exceptions(self):
        ov = {("sleep", "all"): "none"}
        w = world(self.tracks, self.pools, self.policy(all_songs="partial", overrides=ov))
        w.apply({"op": "policy", "policy": self.policy(all_songs="full", overrides=ov),
                 "at_ms": self.t1})
        full(w, "e0", "t0", self.t1 + 1000, 200, pool="sleep")
        self.assertEqual(claim(w, "t0"), "open")                 # Sleep's explicit none stays
        self.assertEqual(w.policy_epoch, 1)
        w.apply({"op": "policy", "policy": self.policy(all_songs="none"), "at_ms": self.t1 + DAY})
        full(w, "e1", "t1", self.t1 + DAY + 1000, 200, pool="sleep")
        self.assertIsNone(w.pools["all"].tracks["t1"].last_listen_ms)  # follows the default

    def test_policy_is_snapshotted_at_the_encounter(self):
        w = world(self.tracks, self.pools, self.policy(all_songs="none"))
        w.apply({"op": "start", "encounter_id": "e", "track_id": "t0", "source_pool": "sleep",
                 "at_ms": self.t1})
        w.apply({"op": "checkpoint", "encounter_id": "e", "position_seconds": 10.0,
                 "at_ms": self.t1 + 10_000})
        w.apply({"op": "policy", "policy": self.policy(all_songs="full"), "at_ms": self.t1 + 10_000})
        events = w.apply({"op": "end", "encounter_id": "e", "reason": "natural_completion",
                          "natural_end": True, "final_position_seconds": 200.0,
                          "at_ms": self.t1 + 200_000})
        self.assertNotIn("dest_effect", types(events))           # the encounter began under "none"
        self.assertEqual(w.encounter.policy_epoch, 0)

    def test_only_original_source_encounters_are_imported_never_transitively(self):
        pools = self.pools + [{"pool_id": "q", "kind": "playlist", "members": ["t0", "t1", "t2"]}]
        w = world(self.tracks, pools, self.policy(playlists="full", all_songs="full"))
        events = full(w, "e0", "t0", self.t1, 200, pool="sleep")
        # both destinations import the one original source encounter, once each
        self.assertEqual(sorted((e["dest"], e["effect"]) for e in events
                                if e["type"] == "dest_effect" and e["effect"] == "full"),
                         [("all", "full"), ("q", "full")])
        self.assertEqual(w.pools["q"].counter, 1)
        self.assertEqual(w.pools["all"].counter, 1)

    def test_outside_pool_ids_stay_outside_a_destinations_obligations(self):
        pools = [{"pool_id": "all", "kind": "all_songs", "members": ["t0"]},
                 {"pool_id": "sleep", "kind": "playlist", "members": ["t0", "t1"]}]
        w = world(self.tracks, pools, self.policy(all_songs="full"))
        full(w, "e", "t1", self.t1, 200, pool="sleep")
        self.assertNotIn("t1", w.pools["all"].tracks)
        self.assertEqual(w.pools["all"].counter, 0)


class HistoryApplicationTests(unittest.TestCase):
    def setUp(self):
        self.tracks = [Track(f"t{i}", "x", "y", 200.0) for i in range(4)]
        self.pools = [{"pool_id": "all", "kind": "all_songs", "members": ["t0", "t1", "t2", "t3"]},
                      {"pool_id": "sleep", "kind": "playlist", "members": ["t0", "t1", "t2", "t3"]}]
        self.pol = lambda all_songs: {
            "general": {"all_songs": all_songs, "playlists": "none"}, "overrides": []}
        self.w = world(self.tracks, self.pools, self.pol("full"))
        self.t0 = T0 + 100 * DAY
        full(self.w, "h0", "t0", self.t0, 200, pool="sleep")
        partial(self.w, "h1", "t1", self.t0 + DAY, 45, pool="sleep")

    def pool_view(self, pool="all"):
        p = self.w.pools[pool]
        return ([claim(self.w, f"t{i}", pool) for i in range(4)], p.counter,
                [p.tracks[f"t{i}"].exposure_ms for i in range(4)])

    def test_unchecked_change_keeps_recorded_effects_and_applies_only_afterwards(self):
        self.w.apply({"op": "policy", "policy": self.pol("none"), "at_ms": self.t0 + 2 * DAY})
        self.assertEqual(self.pool_view()[0], ["closed", "open", "open", "open"])
        full(self.w, "h2", "t2", self.t0 + 3 * DAY, 200, pool="sleep")
        self.assertEqual(self.pool_view()[0][2], "open")       # new listening has no effect

    def test_checked_change_reprojects_saved_history_in_original_time(self):
        self.w.apply({"op": "policy", "policy": self.pol("none"), "at_ms": self.t0 + 2 * DAY})
        full(self.w, "h2", "t2", self.t0 + 3 * DAY, 200, pool="sleep")
        events = self.w.apply({"op": "policy", "policy": self.pol("full"),
                               "apply_history": True, "history_scope": {"routes": [["sleep", "all"]], "start_seq": 0, "end_seq": self.w.seq}, "at_ms": self.t0 + 4 * DAY})
        self.assertEqual(types(events), ["policy_set", "history_applied"])
        self.assertEqual(self.pool_view()[0], ["closed", "open", "closed", "open"])
        self.assertEqual(self.pool_view()[1], 2)
        # recency uses the original listening time, not the time the box was ticked
        self.assertEqual(self.w.pools["all"].tracks["t2"].last_listen_ms,
                         self.t0 + 3 * DAY + 200_000)

    def test_checked_change_can_remove_earlier_imported_influence(self):
        events = self.w.apply({"op": "policy", "policy": self.pol("none"),
                               "apply_history": True, "history_scope": {"routes": [["sleep", "all"]], "start_seq": 0, "end_seq": self.w.seq}, "at_ms": self.t0 + 2 * DAY})
        self.assertEqual(self.pool_view(), (["open"] * 4, 0, [None] * 4))
        # direct listening and the source facts are untouched
        self.assertEqual(claim(self.w, "t0", "sleep"), "closed")
        self.assertEqual(self.w.pools["sleep"].counter, 1)
        self.assertEqual(self.w.source_ordinal, 1)

    def test_repeated_application_lands_on_the_same_projection(self):
        apply = lambda at: self.w.apply({"op": "policy", "policy": self.pol("none"),
                                         "apply_history": True, "history_scope": {"routes": [["sleep", "all"]], "start_seq": 0, "end_seq": self.w.seq}, "at_ms": at})
        apply(self.t0 + 2 * DAY)
        once = listener.digest(self.w.pools["all"].to_dict())
        full(self.w, "h2", "t3", self.t0 + 3 * DAY, 200, pool="sleep")
        apply(self.t0 + 4 * DAY)
        twice = listener.digest(self.w.pools["all"].to_dict())
        self.assertEqual(self.w.pools["all"].counter, 0)
        self.assertEqual(self.w.pools["all"].cycle, 1)
        self.assertEqual(once, twice)  # a repeat, and a later none-route fact, change nothing

    def test_history_application_never_rewrites_source_qualification(self):
        self.w.apply({"op": "policy", "policy": self.pol("none"), "apply_history": True, "history_scope": {"routes": [["sleep", "all"]], "start_seq": 0, "end_seq": self.w.seq},
                      "at_ms": self.t0 + 2 * DAY})
        self.assertEqual(self.w.pools["sleep"].tracks["t0"].last_listen_ms, self.t0 + 200_000)
        self.assertEqual(claim(self.w, "t0", "sleep"), "closed")

    def test_active_and_old_queues_are_unchanged_by_a_policy_change(self):
        self.w.apply({"op": "policy", "policy": self.pol("none"), "at_ms": self.t0 + 2 * DAY})
        self.w.apply({"op": "shuffle", "pool": "all", "unit_id": "u",
                      "at_ms": self.t0 + 2 * DAY + 1},
                     {"unit_id": "u", "order": ["t0", "t1", "t2", "t3"], "digest": "d",
                      "method": "candidate_b"})
        before = listener.canonical(self.w.state_view()["queues"])
        self.w.apply({"op": "policy", "policy": self.pol("full"), "apply_history": True, "history_scope": {"routes": [["sleep", "all"]], "start_seq": 0, "end_seq": self.w.seq},
                      "at_ms": self.t0 + 3 * DAY})
        self.assertEqual(listener.canonical(self.w.state_view()["queues"]), before)
        self.w.apply({"op": "reload", "at_ms": self.t0 + 3 * DAY + 1})
        self.assertEqual(listener.canonical(self.w.state_view()["queues"]), before)

    def test_saved_history_is_refused_during_an_open_encounter(self):
        # its fired effects are journalled only at the encounter's end
        self.w.apply({"op": "start", "encounter_id": "o", "track_id": "t2", "source_pool": "sleep",
                      "at_ms": self.t0 + 3 * DAY})
        self.w.apply({"op": "checkpoint", "encounter_id": "o", "position_seconds": 40.0,
                      "at_ms": self.t0 + 3 * DAY + 40_000})
        before = listener.digest(self.w.state_view()["pools"])
        with self.assertRaises(ContractError):
            self.w.apply({"op": "policy", "policy": self.pol("none"), "apply_history": True, "history_scope": {"routes": [["sleep", "all"]], "start_seq": 0, "end_seq": self.w.seq},
                          "at_ms": self.t0 + 3 * DAY + 40_000})
        self.assertEqual(listener.digest(self.w.state_view()["pools"]), before)
        self.assertEqual(self.w.policy_epoch, 0)                   # nothing was applied at all
        self.w.apply({"op": "end", "encounter_id": "o", "reason": "skipped",
                      "at_ms": self.t0 + 3 * DAY + 40_000})
        self.w.apply({"op": "policy", "policy": self.pol("none"), "apply_history": True, "history_scope": {"routes": [["sleep", "all"]], "start_seq": 0, "end_seq": self.w.seq},
                      "at_ms": self.t0 + 4 * DAY})                   # after the end: allowed
        self.assertEqual(self.w.policy_epoch, 1)

    def test_reprojection_uses_the_time_each_event_fired(self):
        # a 200s track qualifies at 100s; its end comes 100s later
        at = self.t0 + 3 * DAY
        self.w.apply({"op": "start", "encounter_id": "c", "track_id": "t2", "source_pool": "sleep",
                      "at_ms": at})
        self.w.apply({"op": "checkpoint", "encounter_id": "c", "position_seconds": 100.0,
                      "at_ms": at + 100_000})
        self.w.apply({"op": "end", "encounter_id": "c", "reason": "natural_completion",
                      "natural_end": True, "final_position_seconds": 200.0, "at_ms": at + 200_000})
        self.assertEqual(self.w.pools["all"].tracks["t2"].last_listen_ms, at + 100_000)
        before = listener.digest(self.w.state_view()["pools"])
        self.w.apply({"op": "policy", "policy": self.pol("full"), "apply_history": True, "history_scope": {"routes": [["sleep", "all"]], "start_seq": 0, "end_seq": self.w.seq},
                      "at_ms": at + DAY})                           # same policy, saved history
        self.assertEqual(listener.digest(self.w.state_view()["pools"]), before)

    def test_invalid_policy_shapes_are_refused(self):
        for bad in ({"general": {"all_songs": "maybe", "playlists": "none"}, "overrides": []},
                    {"general": {"all_songs": "none"}, "overrides": []},
                    {"general": {"all_songs": "none", "playlists": "none"},
                     "overrides": [{"source": "sleep", "destination": "sleep", "mode": "full"}]}):
            with self.assertRaises(ContractError):
                self.w.apply({"op": "policy", "policy": bad, "at_ms": self.t0 + 2 * DAY})


class QueueEditTests(unittest.TestCase):
    def setUp(self):
        self.w = world([Track(f"t{i}", "x", "y", 200.0) for i in range(3)])
        self.g = {"unit_id": "u", "order": ["t0", "t1", "t2"], "digest": "d", "method": "candidate_b"}
        self.w.apply({"op": "shuffle", "pool": "all", "unit_id": "u", "at_ms": T0}, self.g)

    def entries(self):
        return [(e["entry_id"], e["track_id"], e["explicit"]) for e in self.w.queues["all"].entries]

    def test_explicit_duplicate_entries_are_allowed_and_distinct_from_generated_ones(self):
        self.w.apply({"op": "queue_edit", "pool": "all", "action": "add", "entry_id": "x1",
                      "track_id": "t0", "after_entry_id": "u:1", "at_ms": T0 + 1})
        self.assertEqual(self.entries(), [("u:1", "t0", False), ("x1", "t0", True),
                                          ("u:2", "t1", False), ("u:3", "t2", False)])
        with self.assertRaises(ContractError):
            self.w.apply({"op": "queue_edit", "pool": "all", "action": "add", "entry_id": "x1",
                          "track_id": "t1", "at_ms": T0 + 2})

    def test_remove_and_move(self):
        self.w.apply({"op": "queue_edit", "pool": "all", "action": "move", "entry_id": "u:1",
                      "to_index": 2, "at_ms": T0 + 1})
        self.w.apply({"op": "queue_edit", "pool": "all", "action": "remove", "entry_id": "u:2",
                      "at_ms": T0 + 2})
        self.assertEqual(self.entries(), [("u:3", "t2", False), ("u:1", "t0", False)])

    def test_an_out_of_range_move_changes_nothing(self):
        before = listener.canonical(self.w.state_view()["queues"])
        for bad in (3, -1, "1", True):
            with self.assertRaises(ContractError):
                self.w.apply({"op": "queue_edit", "pool": "all", "action": "move",
                              "entry_id": "u:1", "to_index": bad, "at_ms": T0 + 1})
        self.assertEqual(listener.canonical(self.w.state_view()["queues"]), before)

    def test_listening_never_reorders_the_queue(self):
        before = listener.canonical(self.w.state_view()["queues"])
        full(self.w, "e", "t2", T0 + DAY, 200)
        self.assertEqual(listener.canonical(self.w.state_view()["queues"]), before)

    def test_the_entry_being_played_cannot_be_removed(self):
        self.w.apply({"op": "start", "encounter_id": "e", "track_id": "t0", "source_pool": "all",
                      "queue_entry_id": "u:1", "at_ms": T0 + DAY})
        with self.assertRaises(ContractError):
            self.w.apply({"op": "queue_edit", "pool": "all", "action": "remove", "entry_id": "u:1",
                          "at_ms": T0 + DAY + 1})

    def test_membership_change_leaves_the_active_queue_and_feeds_the_next_shuffle(self):
        before = listener.canonical(self.w.state_view()["queues"])
        self.w.tracks["t9"] = Track("t9", "x", "y", 100.0)
        self.w.apply({"op": "membership", "pool": "all", "add": ["t9"], "at_ms": T0 + 1})
        self.assertEqual(listener.canonical(self.w.state_view()["queues"]), before)
        from validation import methods
        self.assertEqual(sorted(methods.snapshot(self.w, "all")["tracks"]), ["t0", "t1", "t2", "t9"])


if __name__ == "__main__":
    unittest.main()
