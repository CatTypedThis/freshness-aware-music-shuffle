"""Tests of the independent verifier itself (ticket 19).

The verifier is evidence only if it is right. Three kinds of test:
- parity: its own derivation reproduces every committed portable fixture;
- direct cases: approved-requirement boundaries written out by hand, including
  the scoped unrelated-route repro;
- packages: a well-formed package passes and each named defect fails with the
  contracted exit code.

    python -m unittest mobile/tools/tests/test_verify_export.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "mobile" / "tools"))

import verify_export as vx  # noqa: E402

FIXTURES = ROOT / "validation" / "fixtures" / "portable-v3"
VERSIONS = {
    "fixture_version": "portable-v3/1",
    "listening_version": "listening/3",
    "algorithm_version": "shuffle/2",
    "numeric_policy": "binary64-exposure-1e-9/2",
    "draws_version": "recorded-integers-and-binary64-keys/1",
}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def strip(event: dict) -> dict:
    return {k: v for k, v in event.items() if k not in vx.UNCOMPARED}


class FixtureParity(unittest.TestCase):
    def derive(self, directory: Path) -> list:
        name = directory.name
        inp, actions, tape, expected = (load(directory / n) for n in ("input.json", "actions.json", "tape.json", "expected.json"))
        problems = []
        for key, want in VERSIONS.items():
            if inp.get(key) != want:
                return [f"{name}: unsupported {key} {inp.get(key)!r}"]
        world = vx.Listening(inp["tracks"], inp["pools"], inp["policy"], inp.get("claim_policy", "full_authorized_only"))
        for i, action in enumerate(actions):
            order = digest = None
            if action["op"] == "shuffle":
                if "at_ms" in action:
                    world.clock = action["at_ms"]  # the snapshot is taken as of this action's clock
                got = vx.regenerate(world.snapshot(action["pool"]), action["method"], tape["units"][action["unit_id"]], inp["config"])
                want = expected["generations"][action["unit_id"]]
                vx.compare(want["order"], got["order"], 0, f"{name}.actions[{i}].order", problems)
                vx.compare(want["evidence"], got["evidence"], vx.TIME_TOL, f"{name}.actions[{i}].evidence", problems)
                vx.compare(want["weights"], got["weights"], vx.WEIGHT_TOL, f"{name}.actions[{i}].weights", problems)
                digest = vx.order_digest(action["method"], action["unit_id"], got["order"])
                if digest != want["digest"]:
                    problems.append({"path": f"{name}.actions[{i}].digest", "expected": want["digest"], "actual": digest})
                order = got["order"]
            out = world.step(action, order, digest)
            vx.compare([strip(e) for e in expected["transitions"][i]], [strip(e) for e in out], vx.TIME_TOL,
                       f"{name}.transitions[{i}]", problems)
            vx.compare(expected["states"][i], world.view(), vx.TIME_TOL, f"{name}.states[{i}]", problems)
        return [f"{name}: {p}" for p in problems]

    def test_every_committed_fixture_is_derived_exactly(self):
        directories = sorted(p for p in FIXTURES.iterdir() if p.is_dir())
        self.assertEqual(28, len(directories))
        problems = []
        for directory in directories:
            problems += self.derive(directory)
        self.assertEqual([], problems[:12])

    def test_the_verifier_is_not_importing_the_engine_it_checks(self):
        source = (ROOT / "mobile" / "tools" / "verify_export.py").read_text(encoding="utf-8")
        for forbidden in ("validation.listener", "validation.methods", "validation.replay", "validation import"):
            self.assertNotIn(forbidden, source)
        self.assertNotIn("prototype", source.replace("prototype/data", ""))


def world(tracks, pools, policy=None, claim_policy="full_authorized_only"):
    metadata = {t: {"artist": f"a{i}", "album": f"b{i}", "duration_seconds": d, "preference": "neutral"}
                for i, (t, d) in enumerate(tracks.items())}
    declarations = [{"pool_id": p, "kind": kind, "members": list(members)} for p, kind, members in pools]
    return vx.Listening(metadata, declarations, policy or {"general": {"all_songs": "none", "playlists": "none"}, "overrides": []},
                        claim_policy)


def start(w, enc, track, source="all", at=None, **extra):
    action = {"op": "start", "encounter_id": enc, "track_id": track, "source_pool": source, **extra}
    if at is not None:
        action["at_ms"] = at
    return w.step(action)


def check(w, enc, position, **extra):
    return w.step({"op": "checkpoint", "encounter_id": enc, "position_seconds": position, **extra})


def finish(w, enc, final=None, reason="skipped", at=None, **extra):
    action = {"op": "end", "encounter_id": enc, "reason": reason, **extra}
    if final is not None:
        action["final_position_seconds"] = final
    if at is not None:
        action["at_ms"] = at
    return w.step(action)


class DirectCases(unittest.TestCase):
    def test_a_seek_banks_only_delivered_audio(self):
        # Play 0-10 s, seek to 40 s, play to 45 s: 15 s delivered and no exposure.
        w = world({"t0": 180.0}, [("all", "all_songs", ["t0"])])
        start(w, "e1", "t0")
        check(w, "e1", 10)
        check(w, "e1", 40, seeked=True)
        check(w, "e1", 45)
        finish(w, "e1", 45)
        self.assertEqual(15.0, w.enc["countable"])
        self.assertEqual(0.0, w.pools["all"]["credit"]["t0"])
        self.assertEqual([], [f for f in w.facts if f[0] == "meaningful"])

    def test_a_twenty_second_skip_banks_its_final_interval_and_no_credit(self):
        w = world({"t0": 180.0}, [("all", "all_songs", ["t0"])])
        start(w, "e1", "t0")
        check(w, "e1", 15)
        out = finish(w, "e1", 20)
        self.assertEqual(20.0, w.enc["countable"])
        self.assertEqual(0.0, w.pools["all"]["credit"]["t0"])
        self.assertEqual(["encounter_ended"], [e["type"] for e in out])

    def test_an_unrelated_route_keeps_direct_credit_when_history_is_applied(self):
        # The scoped saved-history repro. fav holds t0 and has its own direct
        # listening; sleep listened later. Applying history only to an
        # unrelated route must leave fav exactly as it was.
        w = world({"t0": 180.0}, [("sleep", "playlist", ["t0"]), ("fav", "playlist", ["t0"]), ("gym", "playlist", [])])
        start(w, "f1", "t0", source="fav", at=100000)
        finish(w, "f1", 45, at=145000)
        start(w, "s1", "t0", source="sleep", at=200000)
        finish(w, "s1", 45, at=245000)
        self.assertEqual(45.0, w.pools["fav"]["credit"]["t0"])
        self.assertEqual(145000, w.pools["fav"]["exp"]["t0"])
        policy = {"general": {"all_songs": "none", "playlists": "partial"}, "overrides": []}

        out = w.step({"op": "policy", "policy": policy, "apply_history": True, "at_ms": 300000,
                      "history_scope": {"routes": [["sleep", "gym"]], "start_seq": 0, "end_seq": w.seq}})
        self.assertEqual(["policy_set", "history_applied"], [e["type"] for e in out])
        self.assertEqual(45.0, w.pools["fav"]["credit"]["t0"])      # direct credit survives
        self.assertEqual(145000, w.pools["fav"]["exp"]["t0"])      # its own exposure, not an import
        self.assertEqual("open", w.pools["fav"]["claim"]["t0"])
        self.assertEqual(45.0, w.pools["sleep"]["credit"]["t0"])    # source facts never change

        # Naming the route applies it: a partial import replaces the exposure
        # time, never adds credit and never closes the claim.
        w.step({"op": "policy", "policy": policy, "apply_history": True, "at_ms": 400000,
                "history_scope": {"routes": [["sleep", "fav"]], "start_seq": 0, "end_seq": w.seq}})
        self.assertEqual(245000, w.pools["fav"]["exp"]["t0"])
        self.assertEqual(45.0, w.pools["fav"]["credit"]["t0"])
        self.assertEqual("open", w.pools["fav"]["claim"]["t0"])

        # An omitted scope selects only routes whose effective mode changed: an unchanged policy moves nothing.
        w.step({"op": "policy", "policy": policy, "apply_history": True, "at_ms": 500000})
        self.assertEqual(245000, w.pools["fav"]["exp"]["t0"])
        self.assertEqual(3, w.epoch)

    def test_history_cannot_be_applied_during_an_open_encounter(self):
        w = world({"t0": 180.0}, [("all", "all_songs", ["t0"])])
        start(w, "e1", "t0")
        with self.assertRaises(ValueError):
            w.step({"op": "policy", "policy": {"general": {"all_songs": "full", "playlists": "none"}, "overrides": []},
                    "apply_history": True})


class Packages(unittest.TestCase):
    """A small package built from the routing-none fixture, then broken one way at a time."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="verify-export-")
        self.directory = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, *, mutate=None, manifest_change=None, extra=None, omit=(), capability="full_queue"):
        fixture = FIXTURES / "routing-none"
        inp, actions, tape, expected = (load(fixture / n) for n in ("input.json", "actions.json", "tape.json", "expected.json"))
        w = vx.Listening(inp["tracks"], inp["pools"], inp["policy"], inp["claim_policy"])
        lines = []
        seq = 1
        epoch = {"pools": inp["pools"], "policy": inp["policy"], "claim_policy": inp["claim_policy"]}

        def envelope(kind, payload, **ids):
            nonlocal seq
            event = {"event_id": f"e{seq:06d}", "sequence": seq, "type": kind, "type_version": "event/1",
                     "observed_utc_ms": seq, "monotonic_ms": seq, "logical_ms": seq, "run_id": "run-1",
                     "epoch_id": "epoch-1", "installation_id": "install-1", "payload": payload}
            seq += 1
            return vx.canon(event)

        lines.append(envelope("epoch_started", epoch))
        queues = {}
        for action in actions:
            payload = dict(action)
            if action["op"] == "shuffle":
                if "at_ms" in action:
                    w.clock = action["at_ms"]
                snapshot = w.snapshot(action["pool"])
                unit = tape["units"][action["unit_id"]]
                got = vx.regenerate(snapshot, action["method"], unit, inp["config"])
                digest = vx.order_digest(action["method"], action["unit_id"], got["order"])
                if action["method"] in ("candidate_a", "candidate_b"):
                    floors = {"targets": got["targets"], "applicable": True,
                              "satisfied": all(t["achieved"] >= t["feasible"] for t in got["targets"])}
                else:
                    floors = {"targets": [], "satisfied": None, "applicable": False}
                queues[action["unit_id"]] = {"unit_id": action["unit_id"], "method": action["method"], "config": inp["config"],
                                             "input": snapshot, "tape": unit,
                                             "result": {"order": got["order"], "evidence": got["evidence"],
                                                        "weights": got["weights"], "digest": digest, "floors": floors}}
                payload["order"] = got["order"]
                payload["digest"] = digest
            w.step(action, payload.get("order"), payload.get("digest"))
            lines.append(envelope("observation", payload))
        members = {
            "events.jsonl": ("\n".join(lines) + "\n").encode("utf-8"),
            "catalog.json": vx.canon({"tracks": [{"track_id": t, "title": t, "artist": m["artist"], "album": m["album"],
                                                  "duration_seconds": m["duration_seconds"]} for t, m in inp["tracks"].items()]}).encode("utf-8"),
            "history.json": vx.canon({"listening_version": "listening/3", "view": w.view()}).encode("utf-8"),
        }
        for unit_id, bundle in queues.items():
            members[f"queues/{unit_id}.json"] = vx.canon(bundle).encode("utf-8")
        if mutate:
            mutate(members)
        for name in omit:
            members.pop(name, None)
        members.update(extra or {})
        manifest = {
            "format_version": "mobile-evidence/1", "installation_id": "install-1", "epoch_id": "epoch-1",
            "exported_utc_ms": 1, "source_sha256": "0" * 64, "build_identity": "test", "implementation": {},
            "algorithm_config": {}, "event_version": "event/1", "listening_version": "listening/3",
            "algorithm_version": "shuffle/2", "numeric_policy": "binary64-exposure-1e-9/2",
            "draws_version": "recorded-integers-and-binary64-keys/1", "algorithm_quality": "not_established",
            "components": [{"path": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
                           for name, data in sorted(members.items())],
            "sequence_ranges": [{"first_sequence": 1, "last_sequence": seq - 1, "replay_capability": capability,
                                 "queue_unit_ids": sorted(queues)}],
            "known_gaps": [], "compaction_ledger": [],
        }
        if manifest_change:
            manifest_change(manifest)
        path = self.directory / "tracer.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(vx.MANIFEST, vx.canon(manifest))
            for name, data in sorted(members.items()):
                archive.writestr(name, data)
        return path, seq - 1

    def verify(self, path, require_full=False):
        report = vx.verify(path, require_full)
        return report["exit_code"], report

    def test_a_well_formed_package_passes_with_full_replay(self):
        code, report = self.verify(self.build()[0], require_full=True)
        self.assertEqual(vx.EXIT_OK, code, json.dumps(report, indent=1)[:1500])
        self.assertEqual("available", report["full_queue_replay"])
        self.assertEqual("not_established", report["algorithm_quality"])
        self.assertEqual(3, report["history"]["transition_counts"].get("meaningful_exposure"))  # two full listens and the 40 s skip
        self.assertEqual([40.0], [e["countable_seconds"] for e in report["history"]["encounters"] if e["reason"] == "skipped"])

    def test_a_phone_state_that_disagrees_with_its_own_observations_fails(self):
        def wrong(members):
            history = json.loads(members["history.json"])
            history["view"]["pools"]["all"]["counter"] = 99
            members["history.json"] = vx.canon(history).encode("utf-8")
        code, report = self.verify(self.build(mutate=wrong)[0])
        self.assertEqual(vx.EXIT_INVALID, code)
        self.assertTrue(any(p["path"] == "view.pools.all.counter" for p in report["history"]["problems"]))

    def test_a_queue_whose_order_is_not_what_its_draws_produce_fails(self):
        def swapped(members):
            name = next(n for n in members if n.startswith("queues/"))
            bundle = json.loads(members[name])
            bundle["result"]["order"][1], bundle["result"]["order"][2] = bundle["result"]["order"][2], bundle["result"]["order"][1]
            members[name] = vx.canon(bundle).encode("utf-8")
        code, report = self.verify(self.build(mutate=swapped)[0])
        self.assertEqual(vx.EXIT_INVALID, code)
        self.assertEqual("failed", report["queue"]["status"])

    def test_a_component_that_does_not_match_its_checksum_fails(self):
        path, _ = self.build()
        self.rewrite(path, "catalog.json", b"{}")  # the manifest still names the old checksum
        code, report = self.verify(path)
        self.assertEqual(vx.EXIT_INVALID, code)
        self.assertTrue(any("catalog.json" in p for p in report["integrity"]["problems"]))

    @staticmethod
    def rewrite(path, name, data):
        """Replaces one member and leaves every other byte of the package as it was."""
        with zipfile.ZipFile(path) as archive:
            members = [(info.filename, archive.read(info)) for info in archive.infolist()]
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for member_name, member in members:
                archive.writestr(member_name, data if member_name == name else member)

    def test_an_unknown_required_version_is_unsupported_never_skipped(self):
        code, report = self.verify(self.build(manifest_change=lambda m: m.__setitem__("listening_version", "listening/999"))[0])
        self.assertEqual(vx.EXIT_UNSUPPORTED, code)
        code, report = self.verify(self.build(manifest_change=lambda m: m.__setitem__("format_version", "mobile-evidence/9"))[0])
        self.assertEqual(vx.EXIT_UNSUPPORTED, code)

    def test_a_history_only_range_passes_by_default_and_fails_only_when_full_is_required(self):
        path, _ = self.build(capability="history_only")
        code, report = self.verify(path)
        self.assertEqual(vx.EXIT_OK, code)
        self.assertEqual("unavailable", report["full_queue_replay"])
        self.assertEqual(1, len(report["unavailable_ranges"]))
        code, report = self.verify(path, require_full=True)
        self.assertEqual(vx.EXIT_UNAVAILABLE, code)

    def test_unsafe_duplicate_and_unlisted_members_fail(self):
        def with_member(members):
            members["../escape.json"] = b"{}"
        code, _ = self.verify(self.build(mutate=with_member)[0])
        self.assertEqual(vx.EXIT_INVALID, code)
        code, _ = self.verify(self.build(omit=("catalog.json",))[0])
        self.assertEqual(vx.EXIT_INVALID, code)
        path, _ = self.build()
        with zipfile.ZipFile(path, "a") as archive:
            archive.writestr("catalog.json", b"{}")  # a duplicate member
        code, report = self.verify(path)
        self.assertEqual(vx.EXIT_INVALID, code)
        self.assertTrue(any("duplicate" in p for p in report["integrity"]["problems"]))

    def test_a_sequence_gap_without_a_recorded_gap_fails(self):
        def drop(members):
            lines = members["events.jsonl"].decode("utf-8").splitlines()
            del lines[3]
            members["events.jsonl"] = ("\n".join(lines) + "\n").encode("utf-8")
        code, report = self.verify(self.build(mutate=drop)[0])
        self.assertEqual(vx.EXIT_INVALID, code)
        self.assertTrue(report["integrity"]["problems"])


if __name__ == "__main__":
    unittest.main()
