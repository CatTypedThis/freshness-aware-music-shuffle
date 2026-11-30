"""Inspect a saved M1 result before the Android port consumes it (ticket 19).

    python mobile/tools/inspect_m1.py --result validation/runs/av3-m1-scoped-history/m1.json \
        --fixtures validation/fixtures/portable-v3 --require-scoped-history

Read-only. Nothing is run, regenerated or edited. A run's result, review and
index files are committed; its frozen review copies are not. Whatever is
missing is a named missing prerequisite (exit 2), never a regenerated result
and never an old JSON edited to match a new source hash.

The tool checks that the saved result passed, that the committed fixtures are
still exactly the ones it hashed, that its recorded source and spec identities
still describe this working tree, and that an independent review is on record.
With --require-scoped-history it also requires the supplemental scoped
saved-history cases and their review.

Line endings: the saved identities were computed over the working-tree bytes
of the machine that ran M1, and Git converts line endings on checkout. The
current-tree comparison therefore accepts a file whose content equals the
recorded bytes in any one of three forms: as checked out, with LF, with CRLF.
A real change to a file alters all three, so drift is still detected.

Exit codes: 0 every check passed, 1 a named check failed, 2 a named
prerequisite is missing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from validation import manifest as manifest_mod  # noqa: E402  (the identity definition itself)

M1_SCHEMA = "av3-m1/1"
SCOPED_CASES = ("scoped-history-epochs", "scoped-history-credit")
REQUIRED_ARTIFACTS = (
    "m1.json", "independent-review.md", "input_index.json", "manifest.resolved.json",
    "replay.json", "isolation.json", "regression.json", "tests.json",
    "review-target-round3/index.json",
)
CONTRACT_VERSIONS = {
    "listening_version": "listening/3",
    "algorithm_version": "shuffle/2",
    "numeric_policy": "binary64-exposure-1e-9/2",
}


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def matches_modulo_line_endings(recorded: str, path: Path) -> bool:
    """Whether the file's bytes equal the recorded hash in any line-ending form."""
    data = path.read_bytes()
    lf = data.replace(b"\r\n", b"\n")
    digests = {hashlib.sha256(data).hexdigest(), hashlib.sha256(lf).hexdigest(),
               hashlib.sha256(lf.replace(b"\n", b"\r\n")).hexdigest()}
    return recorded in digests


def current_tree_drift(recorded_files: dict) -> list[str]:
    """How the effective source on disk departs from the recorded identity.

    Paths come from the same definition the run used (manifest.source_files),
    so a file added to or removed from that set is drift too.
    """
    drift = []
    current = set(manifest_mod.source_files(ROOT))
    for path in sorted(set(recorded_files) | current):
        if path not in current:
            drift.append(f"{path}: no longer part of the effective source")
        elif path not in recorded_files:
            drift.append(f"{path}: added to the effective source after the run")
        elif not matches_modulo_line_endings(recorded_files[path], ROOT / path):
            drift.append(f"{path}: changed since the run")
    return drift


def inspect(result_path: Path, fixtures_arg: str, require_scoped: bool) -> dict:
    report = {"schema": "inspect-m1/1", "result": str(result_path), "ok": False,
              "missing_prerequisites": [], "failed_checks": [], "passed_checks": []}
    run_dir = result_path.parent
    artifacts = {name: run_dir / name for name in REQUIRED_ARTIFACTS}
    missing = [f"validation/runs/{run_dir.name}/{name}" for name, path in artifacts.items() if not path.is_file()]
    fixtures_root = ROOT / fixtures_arg
    if not (fixtures_root / "index.json").is_file():
        missing.append(f"{fixtures_arg}/index.json")
    if missing:
        report["missing_prerequisites"] = missing
        return report

    def passed(name: str, _detail=None) -> None:
        report["passed_checks"].append(name)

    def failed(name: str, detail) -> None:
        report["failed_checks"].append({"check": name, "detail": detail})

    m1 = load(artifacts["m1.json"])

    if m1.get("schema") == M1_SCHEMA:
        passed("schema")
    else:
        failed("schema", f"expected {M1_SCHEMA}, found {m1.get('schema')!r}")

    # The run itself must be a passing contract run with no quantitative or
    # listening claim.
    contract = {
        "contract_status": m1.get("contract_status") == "pass",
        "no_failed_assertions": m1.get("assertions", {}).get("failed") == 0,
        "tests": m1.get("assertions", {}).get("contract_tests", {}).get("failures") == []
        and m1.get("assertions", {}).get("contract_tests", {}).get("errors") == [],
        "replay": m1.get("replay", {}).get("ok") is True and m1.get("replay", {}).get("exit_code") == 0,
        "isolation": m1.get("isolation", {}).get("clean") is True,
        "regression": m1.get("regression", {}).get("passed") is True
        and m1.get("regression", {}).get("live_journal_unchanged") is True,
        "manifest_valid": m1.get("manifest_valid") is True,
        "validated_false": m1.get("validated") is False,
        "quantitative_not_run": m1.get("quantitative_status") == "not_run",
        "listening_not_run": m1.get("listening_status") == "not_run",
    }
    for name, ok in contract.items():
        (passed if ok else failed)(f"contract.{name}", None if ok else "not satisfied")

    versions = {k: m1.get("source", {}).get(k) == v for k, v in CONTRACT_VERSIONS.items()}
    for name, ok in versions.items():
        (passed if ok else failed)(f"source.{name}", CONTRACT_VERSIONS[name])

    # Independent review on record, with zero blocking findings on both axes.
    review = m1.get("independent_review", {})
    review_text = artifacts["independent-review.md"].read_text(encoding="utf-8")
    record = (ROOT / review["record"]) if review.get("record") else None
    review_checks = {
        "status_recorded": review.get("status") == "recorded",
        "record_exists": bool(record and record.is_file()),
        "standards_zero_blocking": re.search(r"Standards:\s*0 blocking", review_text) is not None,
        "spec_zero_blocking": re.search(r"Spec:\s*0 blocking", review_text) is not None,
    }
    for name, ok in review_checks.items():
        (passed if ok else failed)(f"independent_review.{name}", None if ok else review.get("status"))

    # The committed fixtures are still exactly the ones the run hashed.
    index = load(fixtures_root / "index.json")
    hash_index = m1.get("fixtures", {}).get("hash_index", {})
    problems = []
    if sorted(hash_index) != sorted(index.get("fixtures", {})):
        problems.append("the run's hash index and the committed index name different fixtures")
    if m1.get("fixtures", {}).get("root") != fixtures_arg.replace("\\", "/"):
        problems.append(f"run recorded fixture root {m1.get('fixtures', {}).get('root')!r}, not {fixtures_arg!r}")
    if m1.get("fixtures", {}).get("count") != len(hash_index):
        problems.append("fixture count does not match the hash index")
    for fixture_id, recorded in hash_index.items():
        directory = fixtures_root / fixture_id
        manifest_path = directory / "manifest.json"
        if not manifest_path.is_file():
            problems.append(f"{fixture_id}/manifest.json is missing")
            continue
        if sha256_file(manifest_path) != recorded:
            problems.append(f"{fixture_id}/manifest.json differs from the hashed manifest")
        if index["fixtures"].get(fixture_id, {}).get("manifest_sha256") != recorded:
            problems.append(f"{fixture_id} is not the manifest the committed index names")
        manifest = load(manifest_path)
        for name, want in manifest["files"].items():
            path = directory / name
            if not path.is_file() or sha256_file(path) != want:
                problems.append(f"{fixture_id}/{name} differs from its manifest")
        if sorted(manifest["files"]) != ["actions.json", "expected.json", "input.json", "tape.json"]:
            problems.append(f"{fixture_id}/manifest.json lists other files")
    (passed if not problems else failed)("fixtures.match_hash_index", problems or None)

    # Recorded identities agree with each other.
    input_index = load(artifacts["input_index.json"])
    resolved = load(artifacts["manifest.resolved.json"])
    source = m1.get("source", {})
    identity_problems = []
    if input_index.get("tree_sha256") != source.get("tree_sha256") or input_index.get("spec_sha256") != source.get("spec_sha256"):
        identity_problems.append("input_index.json does not carry the identities m1.json records")
    if hashlib.sha256(canonical(resolved)).hexdigest() != source.get("manifest_sha256"):
        identity_problems.append("manifest.resolved.json does not hash to the manifest digest m1.json records")
    if hashlib.sha256(canonical(input_index.get("files", {}))).hexdigest() != source.get("tree_sha256"):
        identity_problems.append("the recorded file index does not hash to the recorded tree identity")
    (passed if not identity_problems else failed)("identities.recorded_agree", identity_problems or None)

    # ... and still describe this working tree, modulo line endings.
    drift = current_tree_drift(input_index.get("files", {}))
    (passed if not drift else failed)("identities.describe_current_tree", drift or None)

    if require_scoped:
        scoped = []
        for case in SCOPED_CASES:
            if case not in hash_index:
                scoped.append(f"{case} is not among the hashed fixtures")
            replayed = next((f for f in m1.get("assertions", {}).get("replayed_fixtures", []) if f.get("fixture") == case), None)
            if not replayed or not replayed.get("ok") or replayed.get("difference_count") != 0:
                scoped.append(f"{case} has no clean recorded replay")
        if "scoped" not in review_text.lower():
            scoped.append("the independent review does not mention the scoped cases")
        (passed if not scoped else failed)("scoped_history.recorded", scoped or None)

    report["ok"] = not report["failed_checks"]
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Inspect a saved M1 result without running anything")
    parser.add_argument("--result", required=True, help="path to a saved m1.json")
    parser.add_argument("--fixtures", default="validation/fixtures/portable-v3")
    parser.add_argument("--require-scoped-history", action="store_true")
    args = parser.parse_args(argv)
    result_path = (ROOT / args.result).resolve()
    report = inspect(result_path, args.fixtures, args.require_scoped_history)
    print(json.dumps(report, indent=1, sort_keys=True))
    if report["missing_prerequisites"]:
        return 2
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
