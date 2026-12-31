"""Portable fixtures: replay agreement, drift, tamper detection and content.

The committed fixtures are the contract a native port consumes. They must be
exactly what the current engine produces, replay in a separate implementation,
and fail replay when anyone edits them.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from validation import listener, replay, runner, scenarios

T0 = scenarios.T0
DAY = scenarios.DAY

FIXTURE_ROOT = runner.FIXTURE_ROOT


def load(directory, name):
    return json.loads((directory / name).read_text(encoding="utf-8"))


class FixtureTests(unittest.TestCase):
    def ids(self):
        return sorted(p.name for p in FIXTURE_ROOT.iterdir() if p.is_dir())

    def test_every_fixture_replays_and_matches_its_hash_index(self):
        ids = self.ids()
        self.assertEqual(len(ids), 28)
        index = load(FIXTURE_ROOT, "index.json")["fixtures"]
        self.assertEqual(sorted(index), ids)
        for fid in ids:
            result = replay.replay_fixture(FIXTURE_ROOT / fid)
            self.assertTrue(result["ok"], (fid, result["differences"][:3]))
            self.assertEqual(result["checks"]["hash_index"], 4)
            manifest = load(FIXTURE_ROOT / fid, "manifest.json")
            self.assertEqual(
                hashlib.sha256((FIXTURE_ROOT / fid / "manifest.json").read_bytes()).hexdigest(),
                index[fid]["manifest_sha256"], fid)
            self.assertEqual(sorted(manifest["files"]),
                             ["actions.json", "expected.json", "input.json", "tape.json"])

    def test_fixtures_are_canonical_json_without_nan_and_with_declared_tolerances(self):
        for fid in self.ids():
            for name in ("input.json", "actions.json", "tape.json", "expected.json"):
                text = (FIXTURE_ROOT / fid / name).read_text(encoding="utf-8")
                self.assertEqual(text, listener.canonical(json.loads(text)))
                self.assertNotIn("NaN", text)
                self.assertNotIn("Infinity", text)
            inp = load(FIXTURE_ROOT / fid, "input.json")
            self.assertEqual(inp["tolerances"], {"time_seconds": 1e-9, "exposure_seconds": 1e-9,
                                                 "weight_absolute": 1e-12})
            self.assertEqual(inp["listening_version"], "listening/3")
            self.assertEqual(inp["algorithm_version"], "shuffle/2")
            self.assertEqual(inp["numeric_policy"], "binary64-exposure-1e-9/2")
            self.assertEqual(inp["fixture_version"], "portable-v3/1")

    def test_recorded_draws_are_binary64_hex_strings(self):
        for fid in self.ids():
            tape = load(FIXTURE_ROOT / fid, "tape.json")
            self.assertEqual(tape["draws_version"], "recorded-integers-and-binary64-keys/1")
            for unit_id, unit in tape["units"].items():
                for value in unit["upstream_uniforms"].values():
                    for v in value.values():
                        self.assertTrue(v.startswith("0x1.") or v.startswith("0x0."), (fid, v))
                for value in unit["race_keys"].values():
                    self.assertTrue(all(v.startswith("0x") for v in value.values()))

    def test_unknown_or_missing_contract_versions_are_unsupported(self):
        inp = load(FIXTURE_ROOT / "scoped-history-epochs", "input.json")
        for key in ("fixture_version", "listening_version", "algorithm_version",
                    "numeric_policy", "draws_version"):
            for value in (None, "unsupported/999"):
                bad = {**inp, key: value}
                with self.assertRaises(replay.ReplayError):
                    replay.Reducer(bad)

    def test_historical_v2_fixtures_remain_replayable(self):
        historical = replay.replay_all(FIXTURE_ROOT.parent / "portable-v2")
        self.assertEqual(len(historical["fixtures"]), 26)
        self.assertTrue(historical["ok"])

    def test_committed_fixtures_are_exactly_what_the_engine_produces_now(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner.build_fixtures(Path(tmp))
            for fid in self.ids():
                for name in ("input.json", "actions.json", "tape.json", "expected.json",
                             "manifest.json"):
                    self.assertEqual((Path(tmp) / fid / name).read_bytes(),
                                     (FIXTURE_ROOT / fid / name).read_bytes(), (fid, name))

    def tampered(self, mutate):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "methods-default"
            shutil.copytree(FIXTURE_ROOT / "methods-default", copy)
            mutate(copy)
            result = replay.replay_fixture(copy)
        return result

    def test_a_changed_queue_order_fails_replay(self):
        def mutate(copy):
            fx = load(copy, "expected.json")
            fx["generations"]["md-candidate_b"]["order"][0], fx["generations"]["md-candidate_b"]["order"][1] = \
                fx["generations"]["md-candidate_b"]["order"][1], fx["generations"]["md-candidate_b"]["order"][0]
            (copy / "expected.json").write_text(listener.canonical(fx), encoding="utf-8")
            self.refresh(copy)
        result = self.tampered(mutate)
        self.assertFalse(result["ok"])
        self.assertTrue(any("order" in d.get("path", "") for d in result["differences"]))

    def test_a_changed_draw_fails_replay(self):
        def mutate(copy):
            tape = load(copy, "tape.json")
            tape["units"]["md-weights_only"]["race_keys"]["t0000"]["flexible"] = (0.0001).hex()
            (copy / "tape.json").write_text(listener.canonical(tape), encoding="utf-8")
            self.refresh(copy)
        result = self.tampered(mutate)
        self.assertFalse(result["ok"])

    def test_a_changed_action_fails_replay(self):
        def mutate(copy):
            actions = load(copy, "actions.json")
            actions[1]["final_position_seconds"] = 30.0   # a full listen becomes a brief one
            (copy / "actions.json").write_text(listener.canonical(actions), encoding="utf-8")
            self.refresh(copy)
        result = self.tampered(mutate)
        self.assertFalse(result["ok"])

    def test_a_changed_state_fails_replay(self):
        def mutate(copy):
            fx = load(copy, "expected.json")
            fx["states"][-1]["pools"]["all"]["counter"] += 1
            (copy / "expected.json").write_text(listener.canonical(fx), encoding="utf-8")
            self.refresh(copy)
        result = self.tampered(mutate)
        self.assertFalse(result["ok"])
        self.assertTrue(any("states" in d.get("path", "") for d in result["differences"]))

    def test_an_edited_file_fails_its_own_hash_index(self):
        def mutate(copy):
            fx = load(copy, "expected.json")
            fx["note"] = "edited without regenerating the index"
            (copy / "expected.json").write_text(listener.canonical(fx), encoding="utf-8")
        result = self.tampered(mutate)
        self.assertFalse(result["ok"])
        self.assertTrue(any(d.get("check") == "hash_index" for d in result["differences"]))

    def test_a_missing_file_is_reported_not_guessed(self):
        def mutate(copy):
            (copy / "tape.json").unlink()
            self.refresh(copy)
        with self.assertRaises(FileNotFoundError):
            self.tampered(mutate)

    @staticmethod
    def refresh(copy):
        """Keep the index honest after an edit, so the failure is a real disagreement."""
        manifest = load(copy, "manifest.json")
        for name in manifest["files"]:
            manifest["files"][name] = hashlib.sha256((copy / name).read_bytes()).hexdigest()
        (copy / "manifest.json").write_text(listener.canonical(manifest), encoding="utf-8")

    def test_an_extra_action_fails_replay(self):
        def mutate(copy):
            actions = load(copy, "actions.json")
            actions.append({"op": "preference", "track_id": "t0000", "preference": "liked",
                            "at_ms": actions[-1].get("at_ms", 0) + 1})
            (copy / "actions.json").write_text(listener.canonical(actions), encoding="utf-8")
            self.refresh(copy)
        result = self.tampered(mutate)
        self.assertFalse(result["ok"])
        self.assertTrue(any("unexpected" in str(d) for d in result["differences"]))


class FixtureContentTests(unittest.TestCase):
    """What the recorded fixtures show about the contract, stated by hand.

    Every expectation here was derived from the contract and the scenario's
    actions, then compared with the recording; none was copied from it.
    """

    @classmethod
    def setUpClass(cls):
        cls.fx = {}
        for make in scenarios.SCENARIOS:
            fid = make()["fixture_id"]
            cls.fx[fid] = {n: load(FIXTURE_ROOT / fid, n)
                           for n in ("input.json", "actions.json", "expected.json")}

    def types(self, fid, index):
        return [e["type"] for e in self.fx[fid]["expected.json"]["transitions"][index]]

    def state(self, fid, index):
        return self.fx[fid]["expected.json"]["states"][index]

    def pool(self, fid, index, pool="all"):
        return self.state(fid, index)["pools"][pool]

    def claims(self, fid, index, pool="all"):
        p = self.pool(fid, index, pool)
        return "".join("o" if p["claims"][t]["status"] == "open" else "c" for t in p["members"])

    def test_connected_slice_plays_from_the_generated_queue(self):
        actions = self.fx["connected-slice"]["actions.json"]
        queue = self.state("connected-slice", 8)["queues"]["all"]["entries"]
        # actions 9, 11 and 13 start playback of queue entries 0, 1 and 2
        for index, position in ((9, 0), (11, 1), (13, 2)):
            self.assertEqual(actions[index]["track_id"], queue[position]["track_id"])
            self.assertEqual(actions[index]["queue_entry_id"], queue[position]["entry_id"])

    def test_scoped_history_preserves_epochs_direct_effects_and_queue(self):
        fx = self.fx["scoped-history-epochs"]
        states = fx["expected.json"]["states"]
        edits = [i for i, a in enumerate(fx["actions.json"]) if a.get("apply_history")]
        first, repeat, unrelated, enable = edits
        before = states[first - 1]
        for i in (first, repeat):
            self.assertEqual(states[i]["pools"]["all"], before["pools"]["all"])
            fav = states[i]["pools"]["fav"]
            self.assertEqual(fav["counter"], 2)  # pre-range import plus direct listen
            self.assertIsNone(fav["tracks"]["t0001"]["last_listen_ms"])
            self.assertIsNone(fav["tracks"]["t0002"]["last_listen_ms"])
            self.assertEqual(fav["tracks"]["t0003"]["last_listen_ms"], 5 * DAY + 200000)
            self.assertEqual(fav["tracks"]["t0004"]["credit"], 40)
        self.assertEqual(states[unrelated]["pools"]["fav"], states[repeat]["pools"]["fav"])
        final = states[enable]["pools"]["fav"]
        self.assertEqual(final["counter"], 3)
        self.assertEqual(final["tracks"]["t0001"]["last_listen_ms"], 3 * DAY + 200000)
        self.assertIsNone(final["tracks"]["t0002"]["last_listen_ms"])
        for state in states[first:]:
            self.assertEqual(state["queues"], before["queues"])

    def test_scoped_credit_survives_tombstones_and_changed_cycles(self):
        states = self.fx["scoped-history-credit"]["expected.json"]["states"]
        self.assertEqual(states[5]["pools"]["fav"]["cycle"], 2)
        for i in (10, 12):  # apply and repeat after reload
            self.assertEqual(states[i]["pools"]["fav"]["cycle"], 1)
            self.assertEqual(states[i]["pools"]["fav"]["tracks"]["t0000"]["credit"], 40)
            self.assertEqual(states[i]["pools"]["sleep"]["tracks"]["t0002"]["credit"], 40)
        self.assertEqual(states[-1]["pools"]["fav"]["tracks"]["t0000"]["last_listen_ms"],
                         4 * DAY + 40000)

    def test_partial_and_brief_listening_leave_the_claim_open(self):
        # 45s is a meaningful exposure; 12s is nothing; neither closes a claim
        self.assertEqual(self.types("connected-slice", 10), ["meaningful_exposure",
                                                            "encounter_ended"])
        self.assertEqual(self.types("connected-slice", 12), ["encounter_ended"])
        self.assertEqual(self.claims("connected-slice", 12), "ccccoooooooo")
        self.assertEqual(self.types("connected-slice", 14),
                         ["meaningful_exposure", "claim_closed", "qualified", "encounter_ended"])

    def test_unreached_queued_tracks_keep_their_listening_state(self):
        before = self.pool("connected-slice", 8)["tracks"]          # right after the shuffle
        played = {a["track_id"] for a in self.fx["connected-slice"]["actions.json"][9:]
                  if a["op"] == "start"}
        after = self.pool("connected-slice", 14)["tracks"]
        self.assertEqual(len(played), 3)
        for track_id, state in before.items():
            if track_id not in played:
                self.assertEqual(after[track_id], state, track_id)

    def test_listening_never_changes_the_active_queue(self):
        queue = self.state("connected-slice", 8)["queues"]["all"]
        for index in range(9, 15):
            self.assertEqual(self.state("connected-slice", index)["queues"]["all"], queue)

    def test_generation_leaves_history_unchanged(self):
        # methods-default: five shuffles in a row on one state
        before = self.pool("methods-default", 39)
        for index in range(40, 45):
            self.assertEqual(self.pool("methods-default", index), before)

    def test_every_reload_keeps_every_derived_value(self):
        seen = 0
        for fid, fx in self.fx.items():
            for index, events in enumerate(fx["expected.json"]["transitions"]):
                for e in events:
                    if e["type"] == "state_reloaded":
                        seen += 1
                        self.assertTrue(e["unchanged"], (fid, index))
        self.assertGreaterEqual(seen, 5)

    def test_sleep_listening_does_not_touch_all_songs_by_default(self):
        last = self.state("routing-none", -1)["pools"]
        self.assertEqual(last["all"]["counter"], 0)
        self.assertEqual(self.claims("routing-none", -1), "oooooo")
        self.assertIsNone(last["all"]["tracks"]["t0002"]["exposure_ms"])
        self.assertEqual(last["sleep"]["counter"], 2)       # two full source listens

    def test_partial_import_never_closes_a_claim_or_grants_hard_recency(self):
        last = self.state("routing-partial", -1)["pools"]
        self.assertEqual(last["all"]["counter"], 0)
        self.assertEqual(self.claims("routing-partial", -1), "oooooo")
        # the 40s source exposure is imported at its original time; the 10s skip is not
        self.assertEqual(last["all"]["tracks"]["t0002"]["exposure_ms"],
                         last["sleep"]["tracks"]["t0002"]["exposure_ms"])
        self.assertIsNone(last["all"]["tracks"]["t0003"]["exposure_ms"])
        self.assertIsNone(last["all"]["tracks"]["t0002"]["last_listen_ms"])

    def test_full_import_closes_the_destination_claim_once(self):
        last = self.state("routing-full", -1)["pools"]
        self.assertEqual(self.claims("routing-full", -1), "cooooo")
        self.assertEqual(last["all"]["counter"], 1)
        events = self.types("routing-full", 1)
        self.assertEqual(events.count("claim_closed"), 2)        # source and destination
        self.assertEqual([e for e in events if e == "dest_effect"], ["dest_effect"] * 2)
        # a 40s encounter stays partial; 80 of 90 seconds does not qualify
        self.assertIsNotNone(last["all"]["tracks"]["t0001"]["exposure_ms"])
        self.assertIsNone(last["all"]["tracks"]["t0002"]["last_listen_ms"])

    def test_explicit_exception_wins_over_the_general_default(self):
        # Workout -> All Songs is explicitly partial: a qualifying listen gives no full effect
        events = [e for e in self.fx["routing-overrides"]["expected.json"]["transitions"][1]
                  if e["type"] == "claim_closed"]
        self.assertEqual([e["dest"] for e in events], ["workout"])   # the source only
        self.assertEqual(self.claims("routing-overrides", 1), "oooooo")
        # Favourites -> All Songs and -> Sleep are explicitly full
        self.assertEqual(self.claims("routing-overrides", 3), "ocoooo")
        self.assertEqual(self.claims("routing-overrides", 3, "sleep"), "ocoooo")
        # Sleep -> All Songs is explicitly none, before and after the default moves to full
        self.assertEqual(self.claims("routing-overrides", 8), "ocoooo")

    def test_inheriting_routes_follow_the_general_default(self):
        # "other" inherits: full at action 10, none at action 13
        self.assertEqual(self.claims("routing-overrides", 10), "ocooco")
        self.assertEqual(self.claims("routing-overrides", 13), "ocooco")
        self.assertEqual(self.pool("routing-overrides", 13)["counter"], 2)
        self.assertIsNone(self.pool("routing-overrides", 13)["tracks"]["t0005"]["last_listen_ms"])

    def test_one_effect_per_destination_per_encounter(self):
        for fid in self.fx:
            for index, events in enumerate(self.fx[fid]["expected.json"]["transitions"]):
                partial, full = set(), set()
                for e in events:
                    if e["type"] == "dest_effect" and e["effect"] == "partial":
                        self.assertNotIn(e["dest"], partial, (fid, index))
                        partial.add(e["dest"])
                    elif e["type"] == "dest_effect":
                        self.assertNotIn(e["dest"], full, (fid, index))
                        full.add(e["dest"])
                        if e["dest"] in partial:
                            self.assertEqual(e["replaces"], "partial", (fid, index))

    def test_no_transitive_or_multiplied_import(self):
        last = self.state("no-recursive-imports", -1)["pools"]
        # z1 was listened before sharing was on; z2 in p and z3 in q each reach the
        # other two playlists once. All Songs shares nothing (general none).
        self.assertEqual({p: last[p]["counter"] for p in ("all", "p", "q", "r")},
                         {"all": 0, "p": 3, "q": 2, "r": 2})
        for dest in ("q", "r"):
            effects = [e["effect"] for e in
                       self.fx["no-recursive-imports"]["expected.json"]["transitions"][4]
                       if e["type"] == "dest_effect" and e["dest"] == dest]
            self.assertEqual(effects, ["partial", "full"])

    def test_history_application_by_hand(self):
        c = lambda i, p="all": self.claims("history-application", i, p)
        self.assertEqual(c(7), "cccooo")      # three listens imported under full
        self.assertEqual(c(9), "cccooo")      # policy off, unchecked: effects remain
        self.assertEqual(c(13), "cccoco")     # a later listen under full again
        self.assertEqual(c(16), "cccoco")     # policy off, unchecked; new listening has no effect
        self.assertEqual(c(18), "oooooo")     # checked: earlier imported influence removed
        self.assertEqual(c(19), "oooooo")     # repeated: identical
        self.assertEqual(c(20), "cccocc")     # checked under full: everything re-applied
        self.assertEqual(self.pool("history-application", 20)["counter"], 5)
        self.assertEqual(c(20, "sleep"), "cccocc")     # the source facts never change
        self.assertEqual(self.pool("history-application", 20, "sleep")["counter"], 5)

    def test_reprojection_under_the_same_policy_is_state_identical(self):
        # ha-w qualified at a checkpoint 120s in; its end came 80s later
        fid = "history-application"
        sleep = self.pool(fid, 24, "sleep")["tracks"]["t0000"]
        self.assertEqual(sleep["last_listen_ms"], T0 - 5 * DAY + 120_000)
        self.assertEqual(self.state(fid, 25)["pools"], self.state(fid, 24)["pools"])
        self.assertEqual(self.types(fid, 25), ["policy_set", "history_applied"])

    def test_source_only_import_refreshes_recency_but_leaves_the_claim_open(self):
        fid = "claim-policy-source-only"
        self.assertEqual(self.fx[fid]["input.json"]["claim_policy"], "source_only")
        last = self.state(fid, -1)["pools"]
        # t0000..t0002 were only imported: claims open, recency refreshed, counter advanced
        self.assertEqual([last["all"]["claims"][f"t000{i}"]["status"] for i in range(3)], ["open"] * 3)
        self.assertEqual([last["all"]["tracks"][f"t000{i}"]["last_listen_ms"] for i in range(3)],
                         [last["sleep"]["tracks"][f"t000{i}"]["last_listen_ms"] for i in range(3)])
        self.assertEqual(last["all"]["counter"], 5)      # three imports, one direct, one repeat import
        # t0003 was listened directly in All Songs: closed, cancelled, restored closed
        self.assertEqual(last["all"]["claims"]["t0003"]["status"], "closed")
        self.assertEqual(self.types(fid, 9), ["claim_cancelled"])
        self.assertEqual(self.types(fid, 10), ["claim_restored"])
        # t0004: one full import that leaves the claim open
        self.assertEqual(last["all"]["claims"]["t0004"]["status"], "open")
        self.assertIsNotNone(last["all"]["tracks"]["t0004"]["last_listen_ms"])
        self.assertEqual([e["dest"] for e in self.fx[fid]["expected.json"]["transitions"][12]
                          if e["type"] == "claim_closed"], ["sleep"])

    def test_no_protection_fires_while_the_flexible_choice_keeps_the_floor_attainable(self):
        for fid, fx in self.fx.items():
            for unit, g in fx["expected.json"]["generations"].items():
                if g["method"] not in ("candidate_a", "candidate_b"):
                    continue
                opens = [e["claim_open"] for e in g["evidence"]]
                for target in g["floors"]["targets"]:
                    end = target["effective_horizon"]
                    for position in range(1, end + 1):
                        got = sum(opens[:position - 1])
                        left = sum(opens[position - 1:])
                        attainable = got + min(end - position + 1, left)
                        if position <= 30 and got + left > attainable:
                            continue  # hard-recent opens cannot all be placed: witness only
                        self.assertGreaterEqual(attainable, target["feasible"], (fid, unit))

    def test_guard_exhausted_queues_still_meet_attainable_floors(self):
        # 26 non-recent (25 closed long ago, 1 never listened) and 20 hard-recent open
        # claims: four protected positions fall back, and everything else competes
        g = self.fx["guard-exhausted"]["expected.json"]["generations"]
        for unit in ("ge-a", "ge-b", "ge-w"):
            self.assertEqual([(t["available_open"], t["feasible"], t["achieved"])
                              for t in g[unit]["floors"]["targets"]], [(5, 5, 5), (21, 21, 21)])
            self.assertEqual([e["position"] for e in g[unit]["evidence"] if e["hard_fallback"]],
                             [27, 28, 29, 30])
        self.assertTrue(g["ge-a"]["floors"]["satisfied"])
        self.assertTrue(g["ge-b"]["floors"]["satisfied"])

    def test_history_application_keeps_original_listening_times_and_queues(self):
        t2 = self.pool("history-application", 20)["tracks"]["t0002"]
        source = self.pool("history-application", 20, "sleep")["tracks"]["t0002"]
        self.assertEqual(t2["last_listen_ms"], source["last_listen_ms"])
        for index in (10, 18, 19, 20):        # a policy change never touches an active queue
            self.assertEqual(self.state("history-application", index)["queues"],
                             self.state("history-application", index - 1)["queues"])

    def test_queue_edits_are_logged_and_explicit_entries_are_distinct(self):
        fx = self.fx["queue-edits"]
        entries = lambda i: self.state("queue-edits", i)["queues"]["all"]["entries"]
        marks = lambda i: "".join("E" if e["explicit"] else "g" for e in entries(i))
        edits = [e["action"] for ev in fx["expected.json"]["transitions"]
                 for e in ev if e["type"] == "queue_edited"]
        self.assertEqual(edits, ["add", "add", "move", "remove"])
        self.assertEqual(marks(12), "g" * 20)
        self.assertEqual(marks(13)[:4], "ggEg")                 # added after the second entry
        self.assertEqual(marks(14), marks(13) + "E")            # a duplicate, appended
        self.assertEqual(len(marks(14)), 22)
        moved = list(marks(13) + "E")
        moved.insert(4, moved.pop(0))
        self.assertEqual(marks(15), "".join(moved))             # first entry moved to index 4
        self.assertEqual(entries(15)[4]["entry_id"], "qe-q:1")
        ids = [e["entry_id"] for e in entries(15)]
        self.assertEqual(ids[:6], ["qe-q:2", "x1", "qe-q:3", "qe-q:4", "qe-q:1", "qe-q:5"])
        self.assertEqual((len(ids), ids[-1]), (22, "x2"))
        duplicate = entries(14)[-1]["track_id"]
        self.assertEqual(sum(1 for e in entries(15) if e["track_id"] == duplicate), 2)
        self.assertEqual(marks(16), marks(15)[1:])             # the entry qe-q:2 was removed
        self.assertEqual(len(marks(16)), 21)

    def test_membership_and_preference_feed_the_next_shuffle_only(self):
        self.assertNotIn("n0000", self.pool("queue-edits", 16)["members"])
        self.assertIn("n0000", self.pool("queue-edits", 17)["members"])
        for index in (17, 18):
            self.assertEqual(self.state("queue-edits", index)["queues"],
                             self.state("queue-edits", 16)["queues"])
        self.assertEqual(marks := "".join("E" if e["explicit"] else "g" for e in
                                          self.state("queue-edits", 19)["queues"]["all"]["entries"]),
                         "g" * 21)
        self.assertIn("n0000", self.fx["queue-edits"]["expected.json"]["generations"]["qe-q2"]["order"])

    def test_cycle_and_tombstone_events(self):
        fid = "cycles-and-membership"
        self.assertEqual(self.types(fid, 6), ["claim_cancelled"])           # a closed claim
        self.assertEqual(self.types(fid, 7), ["claim_restored"])            # same cycle: closed
        self.assertEqual(self.claims(fid, 7), "ccoooc")   # re-added at the end, still closed
        self.assertEqual(self.types(fid, 8), ["claim_cancelled"])           # an open claim
        self.assertEqual(self.types(fid, 12)[:3], ["meaningful_exposure", "claim_closed",
                                                   "cycle_rollover"])
        self.assertEqual(self.claims(fid, 12), "ooooo")                     # reopened, zero credit
        self.assertEqual(self.types(fid, 13), ["claim_opened"])             # rolled over while absent
        self.assertEqual(self.types(fid, 14), ["claim_cancelled"] * 6)      # emptied: dormant
        self.assertEqual(self.pool(fid, 14)["cycle"], self.pool(fid, 12)["cycle"])
        self.assertEqual(self.types(fid, 15), ["claim_opened"] * 2)         # first insertion
        self.assertEqual(self.pool(fid, 15)["cycle"], self.pool(fid, 14)["cycle"] + 1)
        self.assertEqual(self.types(fid, 18), ["claim_cancelled", "cycle_rollover"])  # last open removed

    def test_cycle_rollover_resets_credit_and_keeps_history(self):
        tracks = self.pool("cycles-and-membership", 12)["tracks"]
        self.assertTrue(all(t["credit"] == 0.0 for t in tracks.values()))
        self.assertIsNotNone(tracks["t0005"]["last_listen_ms"])

    def test_delivery_flags_bank_only_delivered_audio(self):
        fid = "delivery-flags"
        count = lambda i: self.state(fid, i)["encounter"]["countable_seconds"]
        self.assertEqual([count(i) for i in (1, 2, 3, 4, 5, 6, 7, 8, 9)],
                         [10.0, 10.0, 10.0, 10.0, 10.0, 20.0, 20.0, 30.0, 40.0])
        self.assertEqual(self.types(fid, 8), ["meaningful_exposure"])      # at exactly 30s
        self.assertEqual(self.pool(fid, 8)["tracks"]["d1"]["credit"], 30.0)
        # the final interval before the stop is banked by the end event
        self.assertEqual([count(i) for i in (11, 12, 13)], [100.0, 100.0, 100.0])
        self.assertEqual(self.types(fid, 13), ["encounter_ended"])

    def test_all_recent_pool_falls_back_in_least_recent_order(self):
        for unit in ("ar-candidate_a", "ar-candidate_b", "ar-weights_only"):
            g = self.fx["floors-all-recent"]["expected.json"]["generations"][unit]
            self.assertEqual([e["hard_fallback"] is not None for e in g["evidence"]],
                             [True] * 14)
            self.assertEqual([(t["feasible"], t["achieved"], t["binding"]) for t in g["floors"]["targets"]],
                             [(10, 14, "request"), (14, 14, "horizon")])

    def test_small_pool_floors_are_clipped_to_what_exists(self):
        g = self.fx["floors-small-pools"]["expected.json"]["generations"]
        shape = lambda unit: [(t["count"], t["effective_horizon"], t["available_open"],
                               t["feasible"], t["achieved"], t["binding"])
                              for t in g[unit]["floors"]["targets"]]
        # 5 tracks, 2 closed a day ago: 3 open claims exist, both horizons clip to 5
        self.assertEqual(shape("fl-p5-candidate_b"), [(10, 5, 3, 3, 3, "available_open"),
                                                      (25, 5, 3, 3, 3, "available_open")])
        self.assertEqual(shape("fl-p12-candidate_a"), [(10, 12, 3, 3, 3, "available_open"),
                                                      (25, 12, 3, 3, 3, "available_open")])
        # 30 tracks: 18 never-listened open, 12 hard-recent; the 70 horizon clips to 30
        self.assertEqual(shape("fl-p30-candidate_a"), [(10, 30, 18, 10, 18, "request"),
                                                       (25, 30, 18, 18, 18, "available_open")])
        # Candidate B reserves 18 slots among positions 1..30; those after the open
        # claims run out fall back to the flexible lane
        lanes = "".join("C" if e["lane"] == "coverage" else "f"
                        for e in g["fl-p30-candidate_b"]["evidence"])
        self.assertEqual(lanes, "ffCCCCCCCfffCffffC" + "f" * 12)
        self.assertEqual([e["hard_fallback"] is not None for e in g["fl-p30-candidate_b"]["evidence"]],
                         [False] * 18 + [True] * 12)

    def test_one_artist_one_album_relaxes_without_breaking_the_floor(self):
        for unit in ("dv-candidate_a", "dv-candidate_b"):
            g = self.fx["diversity-pressure"]["expected.json"]["generations"][unit]
            self.assertEqual([(t["feasible"], t["achieved"]) for t in g["floors"]["targets"]],
                             [(10, 22), (22, 22)])
            self.assertIn("artist", set(e["diversity_relaxation"] for e in g["evidence"]))
            self.assertNotIn("album", set(e["diversity_relaxation"] for e in g["evidence"]))

    def test_each_recency_model_judges_the_same_tracks_differently(self):
        weights = lambda fid: list(self.fx[fid]["expected.json"]["generations"].values())[0]["weights"]
        hybrid, time_only, count_only = (weights("recency-hybrid"), weights("recency-time-only"),
                                         weights("recency-count-only"))
        # t0021 was listened just under 7 days ago with 30 later listens:
        # t0021 qualified 7 days less 3,800 seconds before the shuffle, with 30 later listens
        self.assertAlmostEqual(time_only["t0021"]["r_full"], 1 - 601000 / 604800, places=15)
        self.assertAlmostEqual(time_only["t0021"]["age_days"], 601000 / 86400, places=12)
        self.assertEqual(hybrid["t0021"]["r_full"], 0.0)        # released by count as well
        self.assertEqual(count_only["t0021"]["r_full"], 0.0)
        self.assertEqual(hybrid["t0021"]["age_days"], 7.0)      # max(6.956 days, 7*30/30)
        # t0005 was last qualified by the 28-listen series with 4 listens after it
        self.assertEqual(count_only["t0005"]["r_full"], 1 - 4 / 30)
        self.assertAlmostEqual(count_only["t0005"]["age_days"], 7 * 4 / 30, places=15)
        self.assertAlmostEqual(hybrid["t0005"]["r_full"], time_only["t0005"]["r_full"], places=15)

    def test_scenario_tags_cover_every_m1_requirement(self):
        covered = set()
        for fx in self.fx.values():
            covered.update(fx["input.json"]["tags"])
        for tag in ("connected_slice", "pending_encounter_credit", "short_track_natural_end",
                    "seek_to_end", "pause", "seek", "buffering", "mute", "final_interval",
                    "cycle_rollover", "tombstone", "claim_cancelled", "hard_guard_boundary",
                    "recency_hybrid", "recency_time_only", "recency_count_only", "small_pool",
                    "feasible_floor", "relaxation_witness", "hard_fallback", "unknown_metadata",
                    "preference_multipliers", "coverage_lane_omits_preference", "matched_swap",
                    "exact_tie", "adjacent_keys", "route_none", "route_partial", "route_full",
                    "explicit_exception", "inherited_default", "default_change",
                    "reversion_to_inheritance", "independent_routes", "no_recursive_import",
                    "no_duplicate_listen", "history_checkbox_off", "history_checkbox_on",
                    "removes_earlier_import", "repeated_application", "original_time_recency",
                    "stable_active_queue", "explicit_duplicate", "queue_edit", "unreached",
                    "membership_next_shuffle", "listening_never_reorders", "logical_clock",
                    "nonzero_clock_origin", "save_reload_twice", "partial_exposure",
                    "brief_skip", "reload_mid_encounter", "recovery", "threshold", "repeat",
                    "meaningful_only_when_open", "interrupted", "dormant_pool",
                    "new_id_opens_claim", "removal_rollover", "least_recent_fallback",
                    "fallback_witness", "diversity_relaxation", "album_before_artist",
                    "floor_not_reduced_by_diversity", "mixed_pool_partial", "stable_queue",
                    "history_unchanged_by_generation", "larger_pool", "recent_cohort",
                    "claim_policy_source_only", "same_policy_reprojection_identical",
                    "guard_exhausted", "recent_open_claims"):
            self.assertIn(tag, covered, tag)


if __name__ == "__main__":
    unittest.main()
