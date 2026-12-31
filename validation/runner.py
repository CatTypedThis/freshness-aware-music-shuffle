"""Runner for the scoped automated validation (ticket 10, av/3-scoped).

Commands, from the repository root:

    python -m validation.runner validate --manifest specs/automated-validation.example.json
    python -m validation.runner m1 --manifest <manifest> --run-id <id> --execute
    python -m validation.runner replay --fixture validation/fixtures/portable-v3/<id>

``validate`` is read-only. ``m1`` produces the portable fixtures, runs the
contract tests, replays every fixture in a fresh process, proves isolation and
runs the prototype's regression suites, then writes ``m1.json``. The snapshot,
resume and report commands belong to milestone 2 and are refused here.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path

from . import draws
from . import listener
from . import manifest as manifest_mod
from . import methods
from . import scenarios
from . import store

ROOT = store.repo_root()
FIXTURE_ROOT = ROOT / "validation" / "fixtures" / "portable-v3"
TEST_DIR = ROOT / "validation" / "tests"
ALLOCATION_VERSION = "av-snapshot-seeds/1"
DRAW_ROOT = "av3-m1-fixtures"
FIXTURE_VERSION = "portable-v3/1"
M1_SCHEMA = "av3-m1/1"
TOLERANCES = {"time_seconds": 1e-9, "exposure_seconds": 1e-9, "weight_absolute": 1e-12}
LANES = ("candidate_a", "candidate_b")


class RunnerError(RuntimeError):
    pass


# --- fixtures ---------------------------------------------------------------

def config_of(scenario: dict) -> dict:
    config = {"recency": "hybrid", "floors": [list(f) for f in methods.DEFAULT_FLOORS]}
    config.update(scenario["config"])
    config.pop("claim_policy", None)  # a listening input, not a generator setting
    return config


def produce_fixture(scenario: dict) -> dict:
    """Play one scenario through the real engine and return its fixture files."""
    claim_policy = scenario["config"].get("claim_policy", "full_authorized_only")
    world = listener.World([listener.Track(**t) for t in scenario["tracks"]],
                           scenario["pools"], scenario["policy"], claim_policy)
    config = config_of(scenario)
    floors = tuple(tuple(f) for f in config["floors"])
    model = config["recency"]
    fixture_id = scenario["fixture_id"]
    tape_units, generations, transitions, states, actions = {}, {}, [], [], []
    for raw in scenario["actions"]:
        action = dict(raw)
        placeholder = action.pop("track_from_queue", None)
        if placeholder:
            entry = world.queues[placeholder["pool"]].entries[placeholder["index"]]
            action["track_id"] = entry["track_id"]
            action["queue_entry_id"] = entry["entry_id"]
        if action["op"] == "shuffle":
            # the generation reads the state as of this action's own clock
            if "at_ms" in action:
                if not isinstance(action["at_ms"], int) or action["at_ms"] < world.clock_ms:
                    raise listener.ContractError("the logical clock must move forward")
                world.clock_ms = action["at_ms"]
            method, unit_id = action["method"], action["unit_id"]
            snap = methods.snapshot(world, action["pool"])
            n = len(snap["tracks"])
            w = {t: methods.weights(model, v, snap["now_ms"]) for t, v in snap["tracks"].items()}
            unit = {"allocation_version": ALLOCATION_VERSION, "root": DRAW_ROOT,
                    "fixture_id": fixture_id, "method": method, "unit_id": unit_id}
            reserve = None
            if method == "candidate_b":
                reserve = (min(floors[0][0], n), min(floors[1][0], n))
            override = scenario["tape"].get(unit_id)
            if override:  # a hand-set tape still carries the draws version
                tape = {"draws_version": draws.DRAWS_VERSION, **override}
            else:
                tape = draws.build_tape(
                    unit, {t: {"flexible": w[t]["flexible"], "coverage": w[t]["coverage"]}
                           for t in sorted(w)}, _lanes(method), n, reserve)
            generation = methods.generate(snap, method, unit_id, draws.load_tape(tape),
                                          floors, model)
            tape_units[unit_id] = tape
            generations[unit_id] = generation.to_dict()
            out = world.apply(action, {"unit_id": unit_id, "order": list(generation.order),
                                       "digest": generation.digest, "method": method})
        else:
            out = world.apply(action)
        actions.append(action)
        transitions.append(out)
        states.append(world.state_view())
    return {
        "input.json": {
            "fixture_version": FIXTURE_VERSION, "fixture_id": fixture_id,
            "listening_version": listener.LISTENING_VERSION,
            "algorithm_version": methods.ALGORITHM_VERSION,
            "numeric_policy": listener.NUMERIC_POLICY, "draws_version": draws.DRAWS_VERSION,
            "tolerances": TOLERANCES, "tags": scenario["tags"],
            "tracks": {t["track_id"]: t for t in scenario["tracks"]},
            "pools": scenario["pools"], "policy": world_policy(scenario), "config": config,
            "claim_policy": claim_policy,
        },
        "actions.json": actions,
        "tape.json": {"draws_version": draws.DRAWS_VERSION, "units": tape_units},
        "expected.json": {"generations": generations, "transitions": transitions, "states": states},
    }


def world_policy(scenario: dict) -> dict:
    return listener.validate_policy(scenario["policy"])


def _lanes(method: str) -> list[str]:
    return ["flexible", "coverage"] if method in LANES else ["flexible"]


def write_fixture(directory: Path, files: dict) -> dict:
    directory.mkdir(parents=True, exist_ok=True)
    index = {}
    for name, payload in files.items():
        path = directory / name
        path.write_bytes(listener.canonical(payload).encode("utf-8"))
        index[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    record = {"fixture_id": directory.name, "files": index, "tolerances": TOLERANCES,
              "tags": files["input.json"]["tags"]}
    store.write_json_atomic(directory / "manifest.json", record)
    return record


def build_fixtures(root: Path = FIXTURE_ROOT) -> dict:
    """Produce every scenario's fixture and the hash index over all of them."""
    root.mkdir(parents=True, exist_ok=True)
    index = {}
    for make in scenarios.SCENARIOS:
        scenario = make()
        directory = root / scenario["fixture_id"]
        record = write_fixture(directory, produce_fixture(scenario))
        index[scenario["fixture_id"]] = {
            "manifest_sha256": hashlib.sha256((directory / "manifest.json").read_bytes()).hexdigest(),
            "files": record["files"], "tags": record["tags"]}
    store.write_json_atomic(root / "index.json", {"fixture_version": FIXTURE_VERSION,
                                                  "fixtures": index})
    return index


# --- checks -----------------------------------------------------------------

def _flatten(suite: unittest.TestSuite) -> list:
    tests = []
    for item in suite:
        tests.extend(_flatten(item) if isinstance(item, unittest.TestSuite) else [item])
    return tests


def run_contract_tests() -> dict:
    """The validation test suite, in this process, in isolated state."""
    suite = unittest.defaultTestLoader.discover(str(TEST_DIR), top_level_dir=str(ROOT / "validation"))
    names = [t.id() for t in _flatten(suite)]
    with open(os.devnull, "w") as sink:
        result = unittest.TextTestRunner(stream=sink, verbosity=0).run(suite)
    return {"tests": result.testsRun, "failures": [t.id() for t, _ in result.failures],
            "errors": [t.id() for t, _ in result.errors], "skipped": [t.id() for t, _ in result.skipped],
            "passed": result.wasSuccessful(), "ids": sorted(names)}


def fresh_process_replay() -> dict:
    """Replay every fixture in a new interpreter that loads only ``validation.replay``."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", MUSIC_SHUFFLE_TEST_PROCESS="1")
    started = time.perf_counter()
    proc = subprocess.run([sys.executable, "-B", "-m", "validation.replay", "--all"],
                          cwd=str(ROOT), env=env, capture_output=True, text=True,
                          timeout=900)
    try:
        report = json.loads(proc.stdout)
    except ValueError:
        report = None
    return {"command": [sys.executable, "-B", "-m", "validation.replay", "--all"],
            "exit_code": proc.returncode, "seconds": round(time.perf_counter() - started, 3),
            "ok": bool(report) and report["ok"] and proc.returncode == 0, "report": report,
            "stderr_tail": proc.stderr[-2000:]}


class IsolationGuard:
    """Audit hook + import check proving the M1 core touched no live resource."""

    SOCKET_EVENTS = ("socket.connect", "socket.bind", "socket.getaddrinfo", "socket.sendto")

    def __init__(self):
        self.opened: set[str] = set()
        self.socket_events: list[str] = []
        self.children = 0

    def __enter__(self):
        sys.addaudithook(self._hook)
        return self

    def __exit__(self, *exc):
        return False

    def _hook(self, event, args):
        if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
            try:
                self.opened.add(str(Path(os.fsdecode(args[0])).resolve()))
            except (OSError, ValueError):
                self.opened.add("<unresolvable>")
        elif event in self.SOCKET_EVENTS:
            self.socket_events.append(event)
        elif event == "subprocess.Popen":
            self.children += 1

    def report(self) -> dict:
        forbidden = [str(p) for p in store.forbidden_roots(ROOT)]
        leaked = sorted(p for p in self.opened
                        if any(os.path.normcase(p).startswith(os.path.normcase(f + os.sep))
                               or os.path.normcase(p) == os.path.normcase(f) for f in forbidden))
        prototype_modules = sorted(m for m in sys.modules
                                   if m in ("server", "state", "journal", "shuffle", "listening",
                                            "library", "clock", "study", "study_export",
                                            "study_protocol", "study_replay", "study_store"))
        return {"socket_events": len(self.socket_events), "genuine_store_opens": leaked,
                "prototype_modules_loaded": prototype_modules, "child_processes": self.children,
                "files_opened": len(self.opened), "live_port_forbidden": store.FORBIDDEN_PORTS[0],
                "clean": not self.socket_events and not leaked and not prototype_modules}


def _live_journal_stat() -> dict:
    """Size and mtime of the live journal, read without opening it."""
    stat = {}
    for name in ("usage_journal.db", "app_state.json"):
        path = ROOT / "prototype" / "data" / name
        stat[name] = ({"size": path.stat().st_size, "mtime_ns": path.stat().st_mtime_ns}
                      if path.exists() else None)
    return stat


REGRESSION_SUITES = (
    "study_harness_test.py", "evidence_path_test.py", "journal_migration_test.py",
    "persistence_test.py", "layout_regression_test.py", "ticket15_regression_test.py",
    "e2e_flow_test.py",
)


def run_regression() -> dict:
    """The prototype's own suites, each on its own isolated instance.

    They run the v1 engine, which M1 does not change; this records that the
    baseline still passes beside the new package. The live journal's size and
    mtime are compared before and after.
    """
    before = _live_journal_stat()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", MUSIC_SHUFFLE_TEST_PROCESS="1")
    results = {}
    # Some historical suites fingerprint their adjacent data directory. Give
    # them a source-only copy so even those reads cannot reach genuine stores.
    with tempfile.TemporaryDirectory(prefix="shuffle-regression-") as tmp:
        isolated = Path(tmp) / "prototype"
        media = Path(tmp) / "synthetic-media"
        media.mkdir()
        for i in range(12):
            with wave.open(str(media / f"track-{i:02d}.wav"), "wb") as audio:
                audio.setparams((1, 1, 1000, 0, "NONE", "not compressed"))
                audio.writeframes(bytes([128 + i]) * 200000)
        env["MUSIC_LIBRARY_ROOT"] = str(media)
        for source_dir in (ROOT / "prototype", ROOT / "prototype" / "app",
                           ROOT / "prototype" / "app" / "static"):
            dest = isolated / source_dir.relative_to(ROOT / "prototype")
            dest.mkdir(parents=True, exist_ok=True)
            for source in source_dir.iterdir():
                if source.is_file() and (source.suffix == ".py" or source_dir.name == "static"):
                    shutil.copyfile(source, dest / source.name)
        for suite in REGRESSION_SUITES:
            started = time.perf_counter()
            try:
                proc = subprocess.run([sys.executable, "-B", suite], cwd=str(isolated),
                                      env=env, capture_output=True, text=True, timeout=1800)
                results[suite] = {"exit_code": proc.returncode, "seconds": round(time.perf_counter() - started, 1),
                                  "tail": (proc.stdout + proc.stderr)[-600:]}
            except subprocess.TimeoutExpired:
                results[suite] = {"exit_code": None, "seconds": 1800, "tail": "timed out"}
    after = _live_journal_stat()
    return {"suites": results, "source_only_copy": True, "synthetic_media": True,
            "live_journal_before": before, "live_journal_after": after,
            "live_journal_unchanged": before == after,
            "passed": all(r["exit_code"] == 0 for r in results.values()) and before == after}


# --- commands ---------------------------------------------------------------

def cmd_validate(args) -> int:
    manifest, errors = manifest_mod.load(ROOT, args.manifest)
    ident = manifest_mod.identity(ROOT)
    _, why = manifest_mod.approval_record_resolved(ROOT, (manifest.get("approval") or {}).get("record"))
    report = {
        "schema_valid": not errors, "errors": errors, "status": manifest.get("status"),
        "approval_record": why,
        "source": {"declared": manifest.get("source"), "computed": {
            "tree_sha256": ident["tree_sha256"], "spec_sha256": ident["spec_sha256"],
            "source_files": len(ident["files"])}},
        "authorize_work": False,
        "note": "validation is read-only; a valid manifest is well-formed, not an authorization",
    }
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0 if not errors else 1


def cmd_m1(args) -> int:
    if not args.execute:
        raise RunnerError("m1 executes work and needs --execute beside the separate request")
    manifest, errors = manifest_mod.load(ROOT, args.manifest)
    if errors:
        raise RunnerError("manifest does not validate: " + "; ".join(errors[:5]))
    if manifest["source"]["listening_version"] != listener.LISTENING_VERSION:
        raise RunnerError("manifest listening version does not match the executing engine")
    approved, why = manifest_mod.approval_record_resolved(ROOT, manifest["approval"]["record"])
    if not approved:
        raise RunnerError(f"m1 is not authorized: {why}")
    run = store.run_dir(ROOT, args.run_id, create=True)
    store.check_safe(run, ROOT)
    synthetic = store.synthetic_dir(run)
    ident = manifest_mod.identity(ROOT)
    started = time.perf_counter()

    guard = IsolationGuard()
    guard.__enter__()
    fixture_index = build_fixtures()
    tests = run_contract_tests()
    core = {"seconds": round(time.perf_counter() - started, 3), "synthetic_dir": str(synthetic)}
    isolation = guard.report()
    store.write_json_atomic(run / "isolation.json", isolation)
    replay = fresh_process_replay()
    store.write_json_atomic(run / "replay.json", replay)
    regression = run_regression()
    store.write_json_atomic(run / "regression.json", regression)
    store.write_json_atomic(run / "tests.json", tests)

    resolved = dict(manifest)
    resolved["source"] = {**manifest["source"], "tree_sha256": ident["tree_sha256"],
                          "spec_sha256": ident["spec_sha256"],
                          "input_index": f"validation/runs/{args.run_id}/input_index.json"}
    resolved["status"] = "approved"
    store.write_json_atomic(run / "input_index.json", {"tree_sha256": ident["tree_sha256"],
                                                       "spec_sha256": ident["spec_sha256"],
                                                       "files": ident["files"]})
    store.write_json_atomic(run / "manifest.resolved.json", resolved)

    tags: dict[str, int] = {}
    for entry in fixture_index.values():
        for tag in entry["tags"]:
            tags[tag] = tags.get(tag, 0) + 1
    replayed_actions = sum(f["actions"] for f in replay["report"]["fixtures"]) if replay["report"] else 0
    checks = {
        "contract_tests": tests["passed"],
        "fresh_process_replay": replay["ok"],
        "isolation": isolation["clean"],
        "regression": regression["passed"],
    }
    failed = sum(not ok for ok in checks.values())
    status = "fail" if failed else ("pass" if args.review else "pass_pending_review")
    report = {
        "schema": M1_SCHEMA, "run_id": args.run_id,
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "contract_status": status, "quantitative_status": "not_run",
        "listening_status": "not_run", "validated": False,
        "scope": {"methods": ["candidate_a", "candidate_b", "fresh_uniform"],
                  "also_exercised": ["weights_only", "oldest_first"],
                  "excluded": "best_of_several_proxy, snapshot comparison, full 06 matrix"},
        "source": {"tree_sha256": ident["tree_sha256"], "spec_sha256": ident["spec_sha256"],
                   "listening_version": listener.LISTENING_VERSION,
                   "algorithm_version": methods.ALGORITHM_VERSION,
                   "numeric_policy": listener.NUMERIC_POLICY,
                   "manifest_sha256": hashlib.sha256(listener.canonical(resolved).encode()).hexdigest()},
        "manifest_valid": True, "approval_record": why,
        "fixtures": {"root": "validation/fixtures/portable-v3", "count": len(fixture_index),
                     "hash_index": {k: v["manifest_sha256"] for k, v in fixture_index.items()},
                     "tags": tags},
        "assertions": {"applicable": tests["tests"] + replayed_actions,
                       "failed": failed_checks(tests, replay),
                       "contract_tests": {k: tests[k] for k in ("tests", "failures", "errors", "skipped")},
                       "replayed_fixtures": (replay["report"]["fixtures"] if replay["report"] else [])},
        "replay": {"fresh_process": True, "exit_code": replay["exit_code"], "ok": replay["ok"],
                   "evidence": f"validation/runs/{args.run_id}/replay.json"},
        "isolation": {**isolation, "evidence": f"validation/runs/{args.run_id}/isolation.json"},
        "regression": {"passed": regression["passed"], "suites": {k: v["exit_code"] for k, v in
                                                                   regression["suites"].items()},
                       "live_journal_unchanged": regression["live_journal_unchanged"],
                       "evidence": f"validation/runs/{args.run_id}/regression.json"},
        "independent_review": ({"status": "recorded", "record": args.review} if args.review
                               else {"status": "pending"}),
        "unsupported": ["best_of_several_proxy",
                        "weights_only/oldest_first formal own-rule checks (M2; both are "
                        "exercised here as recorded fixtures only)",
                        "snapshot comparison (M2)", "full 06 quantitative matrix", "listening study"],
        "core": core, "elapsed_seconds": round(time.perf_counter() - started, 1),
    }
    store.write_json_atomic(run / "m1.json", report)
    print(json.dumps({k: report[k] for k in ("run_id", "contract_status", "quantitative_status",
                                             "listening_status", "validated")}, indent=1))
    print(f"checks: {checks}")
    print(f"m1.json: {run / 'm1.json'}")
    return 0 if status != "fail" else 1


def failed_checks(tests: dict, replay: dict) -> int:
    failed = len(tests["failures"]) + len(tests["errors"])
    if replay["report"]:
        failed += sum(f["difference_count"] for f in replay["report"]["fixtures"])
    else:
        failed += 1
    return failed


def cmd_replay(args) -> int:
    from . import replay as replay_mod
    result = replay_mod.replay_fixture(Path(args.fixture))
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if result["ok"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="validation.runner")
    sub = ap.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate", help="read-only manifest check")
    v.add_argument("--manifest", required=True)
    m = sub.add_parser("m1", help="produce fixtures, test, replay and record M1")
    m.add_argument("--manifest", required=True)
    m.add_argument("--run-id", required=True)
    m.add_argument("--execute", action="store_true", help="confirm the separate execution request")
    m.add_argument("--review", help="path to a recorded independent review")
    r = sub.add_parser("replay", help="replay one fixture in this process")
    r.add_argument("--fixture", required=True)
    for name in ("snapshot", "resume", "report"):
        later = sub.add_parser(name, help="milestone 2; refused until M1 passes")
        later.add_argument("--manifest")
        later.add_argument("--run-id")
        later.add_argument("--run")
    args = ap.parse_args(argv)
    if args.command in ("snapshot", "resume", "report"):
        print(json.dumps({"command": args.command, "status": "unsupported_until_m2",
                          "reason": "milestone 2 requires an actual passing M1 and controls checks"}))
        return 2
    try:
        return {"validate": cmd_validate, "m1": cmd_m1, "replay": cmd_replay}[args.command](args)
    except (RunnerError, store.PathRejected, manifest_mod.ManifestError, listener.ContractError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
