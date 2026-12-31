"""Manifest checking, source identity, isolated storage and the read-only command."""

from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from validation import manifest as manifest_mod, runner, store

ROOT = store.repo_root()
EXAMPLE = "specs/automated-validation.example.json"


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.manifest, self.errors = manifest_mod.load(ROOT, EXAMPLE)
        self.schema = json.loads((ROOT / "specs" / "automated-validation.manifest.schema.json")
                                 .read_text(encoding="utf-8"))

    def check(self, manifest):
        return manifest_mod.validate(manifest, self.schema)

    def test_the_example_is_well_formed_but_proposed_and_unpinned(self):
        self.assertEqual(self.errors, [])
        self.assertEqual(self.manifest["status"], "proposed")
        self.assertIsNone(self.manifest["source"]["tree_sha256"])
        self.assertIsNone(self.manifest["source"]["spec_sha256"])
        self.assertIsNone(self.manifest["source"]["input_index"])

    def test_negative_manifests_are_rejected(self):
        bad = []
        m = copy.deepcopy(self.manifest); m["schema_version"] = "av-manifest/2"; bad.append(m)
        m = copy.deepcopy(self.manifest); m["experiment_version"] = "av/2"; bad.append(m)
        m = copy.deepcopy(self.manifest); m["status"] = "approved"; bad.append(m)  # null digests
        m = copy.deepcopy(self.manifest); del m["budgets"]; bad.append(m)
        m = copy.deepcopy(self.manifest); m["extra"] = 1; bad.append(m)
        m = copy.deepcopy(self.manifest); m["methods"] = ["candidate_a"]; bad.append(m)
        m = copy.deepcopy(self.manifest); m["configuration"]["floors"] = [[30, 12], [70, 30]]; bad.append(m)
        m = copy.deepcopy(self.manifest); m["snapshots"]["expected_queues"] = 100; bad.append(m)
        m = copy.deepcopy(self.manifest); m["approval"]["execution_scope"] = "full"; bad.append(m)
        m = copy.deepcopy(self.manifest); m["approval"]["record"] = "../escape.md"; bad.append(m)
        m = copy.deepcopy(self.manifest); m["approval"]["record"] = "C:/evil.md"; bad.append(m)
        m = copy.deepcopy(self.manifest); m["approval"]["record"] = "specs\\\\evil.md"; bad.append(m)
        m = copy.deepcopy(self.manifest); m["source"]["listening_version"] = "listening/1"; bad.append(m)
        m = copy.deepcopy(self.manifest); m["source"]["tree_sha256"] = "abc"; bad.append(m)
        m = copy.deepcopy(self.manifest); m["budgets"]["snapshot"]["workers"] = 2; bad.append(m)
        m = copy.deepcopy(self.manifest); m["budgets"]["full_campaign"] = {}; bad.append(m)
        m = copy.deepcopy(self.manifest); m["paths"]["forbidden_data_roots"] = []; bad.append(m)
        m = copy.deepcopy(self.manifest); m["claims"]["validated"] = True; bad.append(m)
        m = copy.deepcopy(self.manifest); m["deferred"].append("something_new"); bad.append(m)
        for i, m in enumerate(bad):
            with self.subTest(case=i):
                self.assertTrue(self.check(m), "accepted a manifest it should refuse")

    def test_an_approved_manifest_needs_real_digests_and_a_record(self):
        m = copy.deepcopy(self.manifest)
        m["status"] = "approved"
        self.assertTrue(self.check(m))                         # null digests are not enough
        m["source"].update(tree_sha256="0" * 64, spec_sha256="0" * 64,
                           input_index="validation/runs/x/input_index.json")
        self.assertEqual(self.check(m), [])
        m["approval"]["record"] = None
        self.assertTrue(self.check(m))                         # approval without a record

    def test_identity_is_stable_and_covers_uncommitted_files(self):
        first = manifest_mod.identity(ROOT)
        second = manifest_mod.identity(ROOT)
        self.assertEqual(first["tree_sha256"], second["tree_sha256"])
        self.assertEqual(first["spec_sha256"], second["spec_sha256"])
        self.assertEqual(len(first["spec_sha256"]), 64)
        for name in ("validation/listener.py", "validation/methods.py", "validation/replay.py",
                     "validation/runner.py", "validation/scenarios.py",
                     "specs/automated-validation.md", "specs/automated-validation-snapshot.md",
                     "prototype/app/shuffle.py", "prototype/app/listening.py"):
            self.assertIn(name, first["files"], name)
        self.assertFalse(any(name.startswith("validation/runs") for name in first["files"]))
        self.assertFalse(any("__pycache__" in name for name in first["files"]))

    def test_identity_changes_when_a_source_file_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "validation").mkdir()
            (base / "specs").mkdir()
            (base / "validation" / "a.py").write_text("x = 1\n", encoding="utf-8")
            for name in manifest_mod.ACTIVE_SPECS:
                (base / name).write_text("spec\n", encoding="utf-8")
            before = manifest_mod.identity(base)
            (base / "validation" / "a.py").write_text("x = 2\n", encoding="utf-8")
            after = manifest_mod.identity(base)
            self.assertNotEqual(before["tree_sha256"], after["tree_sha256"])
            self.assertEqual(before["spec_sha256"], after["spec_sha256"])
            (base / manifest_mod.ACTIVE_SPECS[0]).write_text("changed\n", encoding="utf-8")
            self.assertNotEqual(after["spec_sha256"], manifest_mod.identity(base)["spec_sha256"])
            without = manifest_mod.identity(base)["tree_sha256"]
            (base / "validation" / "runs").mkdir()
            (base / "validation" / "runs" / "junk.py").write_text("x = 3\n", encoding="utf-8")
            (base / "validation" / "b.json").write_text("{}", encoding="utf-8")  # not source
            self.assertEqual(manifest_mod.identity(base)["tree_sha256"], without)

    def test_the_planning_record_is_resolved_and_approved(self):
        ok, why = manifest_mod.approval_record_resolved(
            ROOT, self.manifest["approval"]["record"])
        self.assertTrue(ok, why)
        self.assertFalse(manifest_mod.approval_record_resolved(ROOT, None)[0])
        self.assertFalse(manifest_mod.approval_record_resolved(ROOT, "README.md")[0])
        self.assertFalse(manifest_mod.approval_record_resolved(ROOT, "no/such/file.md")[0])


class StoreTests(unittest.TestCase):
    def test_run_ids_are_plain_names(self):
        for bad in ("", "../x", "a/b", "a\\b", ".", "..", "C:x", " n", "n\n"):
            with self.subTest(run_id=bad), self.assertRaises(store.PathRejected):
                store.run_dir(ROOT, bad, create=False)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "validation").mkdir()
            self.assertEqual(store.run_dir(base, "av3-m1_1.x", create=True).name, "av3-m1_1.x")

    def test_paths_inside_or_aliasing_the_genuine_data_root_are_refused(self):
        data = ROOT / "prototype" / "data"
        self.assertTrue(data.is_dir())
        with self.assertRaises(store.PathRejected):
            store.check_safe(data / "app_state.json")
        with self.assertRaises(store.PathRejected):
            store.check_safe(data)
        with self.assertRaises(store.PathRejected):
            store.check_safe(ROOT / "prototype" / ".." / "prototype" / "data" / "usage_journal.db")
        # a run id is a plain name, so no run directory can reach outside runs/
        self.assertEqual(store.run_dir(ROOT, "prototype", create=False).parent,
                         ROOT / "validation" / "runs")

    def test_escapes_and_outside_paths_are_refused(self):
        with self.assertRaises(store.PathRejected):
            store.check_safe(ROOT / "validation" / ".." / ".." / "elsewhere.json")
        with self.assertRaises(store.PathRejected):
            store.check_safe(Path(tempfile.gettempdir()) / "x.json")

    def test_a_junction_or_symlink_to_the_genuine_store_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / "alias"
            made = None
            try:
                os.symlink(ROOT / "prototype" / "data", link, target_is_directory=True)
                made = "symlink"
            except (OSError, NotImplementedError):
                proc = subprocess.run(["cmd", "/c", "mklink", "/J", str(link),
                                       str(ROOT / "prototype" / "data")],
                                      capture_output=True, text=True)
                if proc.returncode == 0:
                    made = "junction"
            if made is None:
                self.skipTest("could not create a link on this machine")
            try:
                with self.assertRaises(store.PathRejected):
                    store.check_safe(link / "app_state.json")
            finally:
                if made == "junction":
                    os.rmdir(link)
                else:
                    os.unlink(link)

    def test_the_live_port_is_refused(self):
        with self.assertRaises(store.PathRejected):
            store.refuse_live_endpoint(port=8765)

    def test_atomic_writes_leave_no_temp_files_behind(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "x.json"
            store.write_json_atomic(target, {"b": 1, "a": [1.5, "é"]})
            self.assertEqual(target.read_text(encoding="utf-8"), '{"a":[1.5,"é"],"b":1}')
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["x.json"])
            with self.assertRaises(ValueError):
                store.write_json_atomic(target, {"nan": float("nan")})
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["x.json"])


class CommandTests(unittest.TestCase):
    def run_cmd(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = runner.main(list(argv))
        return code, out.getvalue()

    def test_validate_is_read_only_and_does_not_authorize(self):
        runs = ROOT / "validation" / "runs"
        before = sorted(p.name for p in runs.iterdir()) if runs.exists() else []
        code, out = self.run_cmd("validate", "--manifest", EXAMPLE)
        report = json.loads(out)
        self.assertEqual(code, 0)
        self.assertFalse(report["authorize_work"])
        self.assertEqual(report["status"], "proposed")
        self.assertEqual(len(report["source"]["computed"]["tree_sha256"]), 64)
        after = sorted(p.name for p in runs.iterdir()) if runs.exists() else []
        self.assertEqual(before, after)

    def test_validate_reports_a_broken_manifest_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            manifest = json.loads((ROOT / EXAMPLE).read_text(encoding="utf-8"))
            manifest["methods"] = ["deck"]
            bad.write_text(json.dumps(manifest), encoding="utf-8")
            code, out = self.run_cmd("validate", "--manifest", str(bad))
            self.assertEqual(code, 1)
            self.assertTrue(json.loads(out)["errors"])

    def test_m1_refuses_to_run_without_the_explicit_execution_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = json.loads((ROOT / EXAMPLE).read_text(encoding="utf-8"))
            self.assertEqual(self.run_cmd("m1", "--manifest", EXAMPLE, "--run-id", "x")[0], 1)
            self.assertFalse((ROOT / "validation" / "runs" / "x").exists())

    def test_milestone_two_commands_are_refused_until_m1_passes(self):
        for command in ("snapshot", "resume", "report"):
            code, out = self.run_cmd(command, "--run", "validation/runs/none")
            self.assertEqual(code, 2, command)
            self.assertEqual(json.loads(out)["status"], "unsupported_until_m2")

    def test_historical_manifest_validates_but_cannot_execute_current_engine(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "validation" / "runs") as tmp:
            historical = json.loads((ROOT / EXAMPLE).read_text(encoding="utf-8"))
            historical["source"]["listening_version"] = "listening/2"
            path = Path(tmp) / "historical.json"
            path.write_text(json.dumps(historical), encoding="utf-8")
            relative = path.relative_to(ROOT).as_posix()
            code, out = self.run_cmd("validate", "--manifest", relative)
            self.assertEqual(code, 0, out)
            code, out = self.run_cmd("m1", "--manifest", relative, "--run-id", "legacy-refused", "--execute")
            self.assertEqual(code, 1, out)
            self.assertIn("does not match the executing engine", out)
            self.assertFalse((ROOT / "validation/runs/legacy-refused").exists())

    def test_replay_command_reports_one_fixture(self):
        code, out = self.run_cmd("replay", "--fixture",
                                 "validation/fixtures/portable-v2/race-ties")
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["ok"])


if __name__ == "__main__":
    unittest.main()
