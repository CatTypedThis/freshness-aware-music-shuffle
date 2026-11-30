"""Cases an independent spec review found that the fixtures did not reach.

Each test reproduces one reported defect with the reviewer's own scenario and
states the behaviour the contract requires.
"""

from __future__ import annotations

import copy
import json
import unittest

from validation import listener, methods
from validation.listener import ContractError, Track, World

T0 = 1_700_000_000_000
DAY = 86_400_000
HOUR = 3_600_000
NOW = T0 + 100 * DAY
OFF = {"general": {"all_songs": "none", "playlists": "none"}, "overrides": []}
SHARED = {"general": {"all_songs": "none", "playlists": "full"}, "overrides": []}


def world(tracks, pools, policy=OFF, claim_policy="full_authorized_only"):
    return World(tracks, pools, policy, claim_policy)


def both(tracks):
    members = [t.track_id for t in tracks]
    return [{"pool_id": "a", "kind": "all_songs", "members": members},
            {"pool_id": "b", "kind": "playlist", "members": members}]


def full(w, encounter, track_id, at, duration, pool="all"):
    w.apply({"op": "start", "encounter_id": encounter, "track_id": track_id,
             "source_pool": pool, "at_ms": at})
    return [e["type"] for e in w.apply({"op": "end", "encounter_id": encounter,
                                        "reason": "natural_completion", "natural_end": True,
                                        "final_position_seconds": float(duration),
                                        "at_ms": at + int(duration * 1000)})]


def partial(w, encounter, track_id, at, seconds, pool="all"):
    w.apply({"op": "start", "encounter_id": encounter, "track_id": track_id,
             "source_pool": pool, "at_ms": at})
    return [e["type"] for e in w.apply({"op": "end", "encounter_id": encounter,
                                        "reason": "skipped", "natural_end": False,
                                        "final_position_seconds": float(seconds),
                                        "at_ms": at + int(seconds * 1000)})]


def claim(w, track_id, pool="all"):
    return w.pools[pool].claims[track_id].status


def reproject(w, policy, at):
    return w.apply({"op": "policy", "policy": policy, "apply_history": True, "at_ms": at})


class SavedHistoryReprojectionTests(unittest.TestCase):
    def test_credit_is_not_carried_onto_a_claim_the_reprojection_closes(self):
        # 45s toward a 60s threshold in b; a then qualifies x while b is still off
        tracks = [Track("x", "p", "q", 120.0), Track("y", "p", "q", 120.0)]  # y keeps b open
        w = world(tracks, both(tracks))
        partial(w, "p", "x", T0, 45, pool="b")
        full(w, "q", "x", T0 + DAY, 120, pool="a")
        self.assertEqual(claim(w, "x", "b"), "open")
        reproject(w, SHARED, T0 + 2 * DAY)                 # the import now closes b's claim
        b = w.pools["b"]
        self.assertEqual(claim(w, "x", "b"), "closed")
        self.assertEqual(b.tracks["x"].credit, 0.0)        # the 45s must not survive that
        events = partial(w, "r", "x", T0 + 3 * DAY, 30, pool="b")
        self.assertNotIn("qualified", events)              # no spurious qualification at 30s
        self.assertEqual(b.counter, 1)

    def test_credit_survives_a_reprojection_that_leaves_the_claim_open(self):
        w = world([Track("x", "p", "q", 300.0)], both([Track("x", "p", "q", 300.0)]))
        partial(w, "p", "x", T0, 45, pool="a")
        reproject(w, OFF, T0 + DAY)
        self.assertEqual(w.pools["a"].tracks["x"].credit, 45.0)

    def test_reprojection_keeps_the_live_order_of_a_mid_playback_qualification(self):
        # x qualifies at a checkpoint and the pool rolls over; y is added; then the end
        w = world([Track("x", "p", "q", 200.0), Track("y", "p", "q", 200.0)],
                  [{"pool_id": "a", "kind": "all_songs", "members": ["x"]}])
        w.apply({"op": "start", "encounter_id": "c", "track_id": "x", "source_pool": "a",
                 "at_ms": T0})
        w.apply({"op": "checkpoint", "encounter_id": "c", "position_seconds": 100.0,
                 "at_ms": T0 + 100_000})
        self.assertEqual(w.pools["a"].cycle, 2)
        w.apply({"op": "membership", "pool": "a", "add": ["y"], "at_ms": T0 + 150_000})
        w.apply({"op": "end", "encounter_id": "c", "reason": "skipped", "at_ms": T0 + 200_000})
        before = listener.canonical(w.state_view()["pools"])
        reproject(w, OFF, T0 + DAY)
        after = w.state_view()["pools"]["a"]
        self.assertEqual(listener.canonical(w.state_view()["pools"]), before)
        self.assertEqual((after["cycle"], after["claims"]["x"]["status"]), (2, "open"))

    def test_reprojection_keeps_the_reopened_claims_opening_ordinal(self):
        w = world([Track("x", "p", "q", 60.0)],
                  [{"pool_id": "a", "kind": "all_songs", "members": ["x"]}])
        w.apply({"op": "start", "encounter_id": "c", "track_id": "x", "source_pool": "a",
                 "at_ms": T0})
        w.apply({"op": "checkpoint", "encounter_id": "c", "position_seconds": 30.0,
                 "at_ms": T0 + 30_000})
        w.apply({"op": "end", "encounter_id": "c", "reason": "skipped", "at_ms": T0 + 40_000})
        self.assertEqual(w.pools["a"].claims["x"].opened_seq, 1)   # rollover at the checkpoint
        before = listener.canonical(w.state_view()["pools"])
        reproject(w, OFF, T0 + DAY)
        self.assertEqual(listener.canonical(w.state_view()["pools"]), before)

    def test_a_reprojection_that_cannot_be_built_commits_nothing(self):
        # the shadow rebuild fails on an impossible membership fact: nothing changes
        w = world([Track("x", "p", "q", 200.0)], [{"pool_id": "a", "kind": "all_songs",
                                                 "members": ["x"]}])
        w.apply({"op": "membership", "pool": "a", "add": [], "remove": [], "at_ms": T0})
        w.facts.insert(0, {"kind": "membership", "seq": 0, "pool": "nope", "add": [], "remove": []})
        before = listener.canonical(w.state_view())
        with self.assertRaises(KeyError):
            reproject(w, SHARED, T0)
        self.assertEqual(listener.canonical(w.state_view()), before)
        self.assertEqual(w.policy_epoch, 0)


class MidEncounterTests(unittest.TestCase):
    def start(self):
        w = world([Track("x", "p", "q", 300.0), Track("y", "p", "q", 300.0)],
                  [{"pool_id": "all", "kind": "all_songs", "members": ["x", "y"]}])
        w.apply({"op": "start", "encounter_id": "c", "track_id": "x", "source_pool": "all",
                 "at_ms": T0})
        w.apply({"op": "checkpoint", "encounter_id": "c", "position_seconds": 20.0,
                 "at_ms": T0 + 20_000})
        return w

    def test_the_playing_track_cannot_leave_its_source_pool(self):
        w = self.start()
        before = listener.digest(w.state_view()["pools"])
        with self.assertRaises(ContractError):
            w.apply({"op": "membership", "pool": "all", "remove": ["x"], "at_ms": T0 + 20_000})
        self.assertEqual(listener.digest(w.state_view()["pools"]), before)
        self.assertEqual(w.source_ordinal, 0)
        w.apply({"op": "membership", "pool": "all", "remove": ["y"], "at_ms": T0 + 20_000})
        events = w.apply({"op": "checkpoint", "encounter_id": "c", "position_seconds": 150.0,
                          "at_ms": T0 + 150_000})
        self.assertIn("claim_closed", [e["type"] for e in events])
        self.assertEqual(w.source_ordinal, 1)

    def test_a_refused_action_does_not_move_the_clock_or_the_epoch(self):
        w = self.start()
        with self.assertRaises(ContractError):
            reproject(w, OFF, T0 + 5000)
        self.assertEqual((w.clock_ms, w.policy_epoch), (T0 + 20_000, 0))
        w.apply({"op": "end", "encounter_id": "c", "reason": "skipped", "at_ms": T0 + 21_000})
        reproject(w, OFF, T0 + 21_000)                     # the same clock is still legal
        self.assertEqual(w.policy_epoch, 1)


class MembershipHistoryTests(unittest.TestCase):
    def test_a_track_returning_after_a_rollover_keeps_its_listening_history(self):
        tracks = [Track("x", "p", "q", 200.0), Track("y", "p", "q", 200.0)]
        w = world(tracks, [{"pool_id": "all", "kind": "all_songs", "members": ["x", "y"]}])
        full(w, "e1", "x", T0, 200)
        w.apply({"op": "membership", "pool": "all", "remove": ["x"], "at_ms": T0 + DAY})
        full(w, "e2", "y", T0 + 2 * DAY, 200)              # rolls the pool over
        events = w.apply({"op": "membership", "pool": "all", "add": ["x"], "at_ms": T0 + 3 * DAY})
        self.assertEqual([e["type"] for e in events], ["claim_opened"])
        x = w.pools["all"].tracks["x"]
        self.assertEqual((claim(w, "x"), x.last_listen_ms, x.credit), ("open", T0 + 200_000, 0.0))
        # the empty-and-refill path agrees
        v = world(tracks, [{"pool_id": "all", "kind": "all_songs", "members": ["x", "y"]}])
        full(v, "e1", "x", T0, 200)
        v.apply({"op": "membership", "pool": "all", "remove": ["x", "y"], "at_ms": T0 + DAY})
        v.apply({"op": "membership", "pool": "all", "add": ["x"], "at_ms": T0 + 2 * DAY})
        self.assertEqual(v.pools["all"].tracks["x"].last_listen_ms, T0 + 200_000)


def reviewer_repro_snapshot():
    """45 tracks: 25 non-recent and closed, 20 hard-recent with equal r and rising
    keys; the last 10 recent tracks hold the open claims."""
    tracks = {}
    for i in range(45):
        recent = i >= 25
        tracks[f"t{i:02d}"] = {
            "artist": f"a{i}", "album": f"b{i}", "preference": "neutral",
            "last_listen_ms": NOW - DAY if recent else NOW - 30 * DAY,
            "listens_ago": 0, "exposure_ms": None, "exposure_listens_ago": None,
            "claim_open": recent and i >= 35,
        }
    return {"pool_id": "all", "now_ms": NOW, "cycle": 1, "tracks": tracks}


class GuardExhaustionTests(unittest.TestCase):
    floors = ((30, 10), (40, 10))

    def tape(self):
        n = 45
        return {"race_keys": {f"t{i:02d}": {"flexible": float(i), "coverage": float(i)}
                              for i in range(n)},
                "fisher_yates": [], "tie_keys": {}, "reserved": {"first": list(range(1, 31)),
                                                                 "second": list(range(31, 41))}}

    def test_candidates_still_meet_an_attainable_floor_once_the_guard_is_exhausted(self):
        for method in ("candidate_a", "candidate_b"):
            g = methods.generate(reviewer_repro_snapshot(), method, "u", self.tape(), self.floors)
            self.assertEqual([(t["feasible"], t["achieved"]) for t in g.floors["targets"]],
                             [(0, 0), (10, 10)], method)
            self.assertTrue(g.floors["satisfied"], method)
            # the forced least-recent order ends with the guard
            self.assertEqual([e["position"] for e in g.evidence if e["hard_fallback"]],
                             list(range(26, 31)), method)

    def test_beyond_the_guard_every_remaining_track_competes_by_its_race_key(self):
        g = methods.generate(reviewer_repro_snapshot(), "weights_only", "u", self.tape(),
                             self.floors)
        self.assertEqual(list(g.order)[:5], [f"t{i:02d}" for i in range(5)])   # non-recent first
        self.assertEqual(list(g.order)[5:], [f"t{i:02d}" for i in range(5, 45)])  # by key
        self.assertEqual([e["position"] for e in g.evidence if e["hard_fallback"]],
                         list(range(26, 31)))

    def test_random_pools_never_miss_an_attainable_floor_beyond_the_guard(self):
        import random
        for seed in range(60):
            rng = random.Random(seed)
            n = rng.randrange(31, 70)
            tracks = {}
            for i in range(n):
                recent = rng.random() < 0.6
                tracks[f"t{i:03d}"] = {
                    "artist": f"a{rng.randrange(5)}", "album": f"b{rng.randrange(5)}",
                    "preference": "neutral",
                    "last_listen_ms": NOW - rng.randrange(0, 5 * DAY) if recent
                    else NOW - rng.randrange(10 * DAY, 300 * DAY),
                    "listens_ago": rng.randrange(0, 25) if recent else 200,
                    "exposure_ms": None, "exposure_listens_ago": None,
                    "claim_open": rng.random() < 0.3}
            snap = {"pool_id": "all", "now_ms": NOW, "cycle": 1, "tracks": tracks}
            tape = {"race_keys": {t: {"flexible": rng.random(), "coverage": rng.random()}
                                  for t in tracks},
                    "fisher_yates": [], "tie_keys": {},
                    "reserved": {"first": list(range(1, 31)), "second": list(range(31, 71))}}
            for method in ("candidate_a", "candidate_b"):
                g = methods.generate(snap, method, "u", tape, ((30, 10), (70, 25)))
                for target in g.floors["targets"]:
                    self.assertGreaterEqual(target["achieved"], target["feasible"], (seed, method))


if __name__ == "__main__":
    unittest.main()
