"""Export package, human-readable scorecard, and independent verifier (ticket 16).

``build_package`` turns a harness export bundle into one zip: a manifest,
the study events with their hash chain, each session's linked usage-journal
events, readable track snapshots, the scorecard, and checksums over all of it.
It contains no audio and no file paths.

``verify_package`` is the replay half. It takes only a package (bytes or a
path) and nothing from the running app, and checks that the package is
internally consistent: checksums, the study chain, every anchored journal
event, sequence contiguity, and a re-derivation of each session's duration,
qualifying listens, behavioral counts, threshold transitions, and validity
from the raw events alone. Anyone can run it on an export they received; it
never opens the live data directory.

Independence, stated precisely: the verifier shares nothing with the live
listening state machine. It does share the pure replay and validity functions
with the harness, so it proves that the package supports its own claims, not
that those two modules are free of bugs.
"""

from __future__ import annotations

import hashlib
import io
import json
import statistics
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import study_protocol as protocol
import study_replay
from journal import row_hash
from study_store import GENESIS_HASH, event_hash

PACKAGE_FORMAT = "scored-study-export/1"
CHECKSUM_FILE = "checksums.sha256"
# Fixed entry timestamp so identical evidence yields an identical package.
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
DURATION_TOLERANCE_SECONDS = 1.0
SECONDS_TOLERANCE = 0.01

COMPLETE = "complete"
AWAITING_FEEDBACK = "awaiting_feedback"
INVALID = "invalid"
UNSCORABLE = "unscorable"
# Answers and exclusions may be recorded only before their block is revealed.
PRE_REVEL_EVENT_TYPES = (
    "session_excluded", "feedback_submitted", "feedback_corrected",
    "block_choice_submitted", "block_choice_corrected",
)


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=1).encode("utf-8")


def _ndjson(rows: list[dict]) -> bytes:
    return "".join(
        json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows
    ).encode("utf-8")


def _cell(value: Any) -> str:
    if value is None:
        return ""
    return str(value).replace("|", "\\|").replace("\n", " ")


def _minutes(seconds: Any) -> str:
    if not isinstance(seconds, (int, float)):
        return ""
    return f"{seconds / 60.0:.1f} min"


# --- Scorecard ---------------------------------------------------------------

def render_scorecard(data: dict) -> str:
    """Human-readable, descriptive summary. It reports evidence and never
    evaluates the listening gate."""
    lines: list[str] = ["# Scored-session scorecard", ""]
    if data.get("evidence_class") == "synthetic":
        lines.append("> **SYNTHETIC EVIDENCE.** This data came from a practice, test, or "
                     "preview instance. It is not real listening evidence and must never "
                     "be counted as study results.")
    else:
        lines.append("> Genuine study evidence, recorded by the live listening instance.")
    lines.append("")
    study = data.get("study")
    if study is None:
        lines.append("No study has been set up in this data directory.")
        return "\n".join(lines) + "\n"

    counts = study["counts"]
    sessions = [s for b in study["blocks"] for s in b["sessions"]]
    lines.extend([
        f"- Study: `{study['study_id']}`",
        f"- Protocol: {study['protocol_id']} v{study['protocol_version']}, "
        f"fingerprint `{study['protocol_fingerprint']}`",
        f"- Evidence class: {data.get('evidence_class')} (origin: {data.get('origin')})",
        f"- Generated: {data.get('generated_at_utc')}",
        f"- Status: {study['status'].replace('_', ' ')}",
        f"- Rated valid sessions: {counts['valid']} of "
        f"{study['blocks_total'] * study['sessions_per_block']}",
        f"- Blinding: {counts['revealed']} of {len(sessions)} sessions revealed; "
        "behavior names are withheld for the rest",
        f"- Pool: {study['pool']['name']}, {study['pool']['track_count']} tracks "
        f"(snapshot `{study['pool']['snapshot_sha256'][:12]}`)",
        "",
        "## Design",
        "",
        f"{study['main_blocks']} randomized balanced blocks of "
        f"{study['sessions_per_block']} sessions. Each block contains each of the "
        f"{study['protocol'].get('arm_count', 3)} queue behaviors exactly once, in random "
        f"order. A session is valid when it lasts at least {protocol.MIN_MINUTES} minutes "
        f"or reaches {protocol.MIN_QUALIFYING_LISTENED} qualifying listened tracks. An "
        "invalid, excluded, or unscorable session is replaced in the same slot.",
    ])
    if study["extension_blocks"]:
        lines.append("")
        lines.append(f"The preregistered extension adds {study['extension_blocks']} further blocks.")

    lines.extend([
        "",
        "## Sessions",
        "",
        "| # | Code | Block | Attempt | Status | Duration | Qualifying listens | Basis | "
        "Brief skips | Exposures | Reshuffles | Interruptions | Behavior |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ])
    for s in sorted(sessions, key=lambda x: x["number"]):
        validity = s.get("validity") or {}

        def count(key: str) -> str:
            return _cell(validity.get(key))

        # "algorithm" is absent, not null, until the session is revealed.
        lines.append(
            f"| {s['number']} | {s['blind_code']} | {s['block']} | {s['attempt']} | "
            f"{_cell(s['status'])} | {_cell(_minutes(validity.get('duration_seconds')))} | "
            f"{count('qualifying_listened')} | {count('basis')} | {count('brief_skips')} | "
            f"{count('meaningful_exposures')} | {count('reshuffles')} | "
            f"{count('interruptions')} | {_cell(s.get('algorithm') or 'hidden')} |")

    lines.extend(["", "## Ratings and notes", ""])
    any_feedback = False
    for s in sorted(sessions, key=lambda x: x["number"]):
        feedback = s["feedback"]
        validity = s.get("validity") or {}
        details: list[str] = []
        if s["interruptions"]:
            kinds = ", ".join(sorted({i["kind"] for i in s["interruptions"]}))
            details.append(f"- Interruptions logged: {len(s['interruptions'])} ({kinds})")
        if s["restarts"]:
            details.append(f"- App restarts during the session: {s['restarts']}")
        if s["kept_despite_interruption"]:
            details.append("- The listener kept this session despite the interruption or restart.")
        if s["exclusion"]:
            note = s["exclusion"].get("note")
            details.append(f"- Excluded: {s['exclusion']['reason']}" + (f" ({note})" if note else ""))
        if validity.get("integrity_problems"):
            details.append("- Evidence integrity problems: "
                           + ", ".join(validity["integrity_problems"]))
        if not feedback["submitted"]:
            # A session nobody rated still needs its record: why it did not count.
            if feedback["skipped"]:
                details.append("- Questionnaire skipped, so the session cannot be scored.")
            lines.extend([
                f"### {s['blind_code']} (session {s['number']}, block {s['block']}): {s['status']}",
                "",
                *(details or ["- No rating submitted."]),
                "",
            ])
            continue
        any_feedback = True
        lines.extend([
            f"### {s['blind_code']} (session {s['number']}, block {s['block']}): {s['status']}",
            "",
            "| Question | Answer (1 to 7) | Anchors |",
            "|---|---|---|",
        ])
        answers = feedback["answers"] or {}
        original = feedback["original_answers"] or {}
        for key, low, high in protocol.RATINGS:
            shown, was = answers.get(key), original.get(key)
            marked = f"{shown}" if shown == was else f"{shown} (corrected from {was})"
            lines.append(f"| {_cell(key.replace('_', ' '))} | {marked} | {low} to {high} |")
        balance = answers.get("favorite_balance")
        if balance != original.get("favorite_balance"):
            balance = f"{balance} (corrected from {original.get('favorite_balance')})"
        lines.extend([
            "",
            f"- Favorite balance (-3 to +3, 0 neutral): {balance}",
            f"- Something repeated too soon: "
            f"{'yes' if answers.get('repeated_too_soon') else 'no'}",
        ])
        if answers.get("implicated_track_id"):
            lines.append(f"- Implicated track: `{answers['implicated_track_id']}`")
        if answers.get("note"):
            lines.append(f"- Note: {answers['note']}")
        if feedback["corrections"]:
            reasons = "; ".join(c["reason"] for c in feedback["corrections"])
            lines.append(f"- Corrections: {len(feedback['corrections'])} (reason: {reasons})")
        lines.extend(details)
        lines.append("")
    if not any_feedback:
        lines.extend(["No ratings have been submitted yet.", ""])

    lines.extend(["## Block choices (everyday use, chosen label-hidden)", ""])
    for block in study["blocks"]:
        if block["choice"] is None:
            continue
        suffix = (f", corrected {block['choice']['corrections']} time(s)"
                  if block["choice"]["corrections"] else "")
        lines.append(f"- Block {block['block']}: {block['choice']['blind_code']}{suffix}")
    lines.append("")

    lines.extend(["## Behavior summary (revealed sessions only)", ""])
    revealed = [s for s in sessions if s["revealed"] and s["status"] == COMPLETE]
    if not revealed:
        lines.append("No revealed rated sessions yet, so no per-behavior summary is available.")
    else:
        keys = [key for key, _low, _high in protocol.RATINGS]
        lines.extend([
            "Medians over rated valid sessions, plus brief-skip rate (brief skips divided "
            "by playback encounters).",
            "",
            "| Behavior | Rated valid sessions | " + " | ".join(keys)
            + " | Favorite balance | Brief-skip rate |",
            "|---|" + "---|" * (len(keys) + 3),
        ])
        for algorithm in sorted({s["algorithm"] for s in revealed if s.get("algorithm")}):
            group = [s for s in revealed if s.get("algorithm") == algorithm]
            answers = [s["feedback"]["answers"] for s in group]
            medians = [statistics.median(a[key] for a in answers) for key in keys]
            balance = statistics.median(a["favorite_balance"] for a in answers)
            encounters = sum((s["validity"] or {}).get("encounters", 0) for s in group)
            skips = sum((s["validity"] or {}).get("brief_skips", 0) for s in group)
            rate = f"{skips / encounters:.2f}" if encounters else ""
            lines.append(f"| {algorithm} | {len(group)} | " + " | ".join(str(m) for m in medians)
                         + f" | {balance} | {rate} |")
    lines.append("")

    pacing = data.get("pacing") or {}
    lines.extend(["## Pacing", ""])
    if pacing.get("rated_valid_sessions"):
        meets = "met so far" if pacing.get("meets_two_week_spread") else "not met so far"
        lines.append(
            f"- Rated valid sessions on {pacing['listening_days']} distinct day(s), spanning "
            f"{pacing['span_days']} days (the standard asks for at least "
            f"{pacing['required_span_days']}: {meets}).")
    else:
        lines.append("- No rated valid sessions yet.")
    lines.append("")

    integrity = data.get("integrity") or {}
    chain = "intact" if integrity.get("chain_ok") else "BROKEN"
    problem = f", problem: {integrity['chain_problem']}" if integrity.get("chain_problem") else ""
    lines.extend([
        "## Evidence integrity",
        "",
        f"- Study event chain: {chain} ({integrity.get('chain_event_count', 0)} events{problem})",
        f"- Failed journal writes: {integrity.get('journal_failed_writes', 0)}",
        f"- Journal events without a chain anchor: {integrity.get('unanchored_events', 0)}",
    ])
    if integrity.get("readonly_reason"):
        lines.append(f"- Study is read-only in this instance: {integrity['readonly_reason']}")
    lines.extend([
        "",
        "## What this scorecard does not do",
        "",
        "It reports recorded evidence only. It does not evaluate the listening gate, and it "
        "does not say whether any queue behavior passed or failed validation. That "
        "evaluation is a separate analysis step.",
        "",
    ])
    return "\n".join(lines)


# --- Package -----------------------------------------------------------------

def build_package(bundle: dict, scorecard: dict) -> bytes:
    sessions_manifest = []
    files: dict[str, bytes] = {}

    events = [{
        "sequence_number": event["sequence_number"],
        "event_id": event["event_id"],
        "occurred_at_utc": event["occurred_at_utc"],
        "monotonic_time_ms": event["monotonic_time_ms"],
        "app_run_id": event["app_run_id"],
        "session_id": event["session_id"],
        "event_type": event["event_type"],
        "event_version": event["event_version"],
        "payload": event["payload"],
        "payload_text": event["payload_text"],
        "prev_hash": event["prev_hash"],
        "event_hash": event["event_hash"],
    } for event in bundle["events"]]
    head = events[-1]["event_hash"] if events else GENESIS_HASH
    files["study/events.ndjson"] = _ndjson(events)
    files["study/design.json"] = _json_bytes({
        "study": bundle["study"],
        "protocol": bundle["protocol"],
        "authoritative": bundle["authoritative"],
    })
    for entry in bundle["sessions"]:
        files[entry["event_file"]] = _ndjson(entry["events"])
        sessions_manifest.append({
            "session_id": entry["session_id"],
            "number": entry["number"],
            "blind_code": entry["blind_code"],
            "block": entry["block"],
            "position": entry["position"],
            "slot_id": entry["slot_id"],
            "attempt": entry["attempt"],
            "revealed": entry["revealed"],
            "event_file": entry["event_file"],
            "usage_first_sequence": entry["usage_first_sequence"],
            "usage_event_count": len(entry["events"]),
            "withheld_event_count": sum(1 for row in entry["events"] if row.get("_withheld")),
        })
    files["tracks.json"] = _json_bytes(bundle["tracks"])
    files["scorecard.json"] = _json_bytes(scorecard)
    files["scorecard.md"] = render_scorecard(scorecard).encode("utf-8")

    synthetic = bundle["evidence_class"] == "synthetic"
    manifest = {
        "package_format": PACKAGE_FORMAT,
        "created_at_utc": bundle["created_at_utc"],
        "study_id": bundle["study"]["study_id"],
        "protocol_id": bundle["study"]["protocol_id"],
        "protocol_version": bundle["study"]["protocol_version"],
        "protocol_fingerprint": bundle["study"]["protocol_fingerprint"],
        "evidence_class": bundle["evidence_class"],
        "origin": bundle["origin"],
        "usage_testing_epoch_id": bundle["study"]["usage_epoch_id"],
        "blinding": {
            "session_count": len(sessions_manifest),
            "revealed_sessions": sum(1 for s in sessions_manifest if s["revealed"]),
            "withheld_sessions": sum(1 for s in sessions_manifest if not s["revealed"]),
            "assignments_included": bundle["authoritative"] is not None,
            "assignments_released": sorted(name for name, record in (bundle["authoritative"] or {}).items()
                                           if record is not None),
            "assignments_withheld": sorted({"main", "extension"} - {
                name for name, record in (bundle["authoritative"] or {}).items()
                if record is not None}),
            "note": ("Algorithm identity and queue seeds of unrevealed sessions are withheld "
                     "until their block is revealed; the assignment records of any block not "
                     "yet revealed are withheld with them."),
        },
        "chain": {"event_count": len(events), "head_hash": head,
                  "verified_at_export": bundle["chain"].get("ok")},
        "readonly_reason": bundle["readonly_reason"],
        "sessions": sessions_manifest,
        "statement": ("SYNTHETIC EVIDENCE: not real listening data." if synthetic
                      else "Descriptive evidence only; the listening gate is not evaluated here."),
        "components": [],
    }
    checksum_lines = []
    for name in sorted(files):
        digest = hashlib.sha256(files[name]).hexdigest()
        checksum_lines.append(f"{digest}  {name}")
        manifest["components"].append({"path": name, "sha256": digest, "bytes": len(files[name])})
    files["manifest.json"] = _json_bytes(manifest)
    files[CHECKSUM_FILE] = ("\n".join(checksum_lines) + "\n").encode("utf-8")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=ZIP_TIMESTAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, files[name])
    return buffer.getvalue()


# --- Verifier ----------------------------------------------------------------

class VerifyReport:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.total = 0
        self.failed = 0

    def check(self, name: str, ok: bool, detail: str = "") -> None:
        self.total += 1
        if not ok:
            self.failed += 1
        self.lines.append(f"[{'ok' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))

    def note(self, text: str) -> None:
        self.lines.append(f"       {text}")

    @property
    def ok(self) -> bool:
        return self.failed == 0


def _load_lines(data: bytes) -> list[dict]:
    return [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]


def _authenticated_payload(event: dict) -> dict:
    """The payload the chain hash covers: ``payload_text`` parsed. A text that
    is not a JSON object yields ``{}``, which the caller reports as diverged."""
    parsed = _parsed_journal_payload(event.get("payload_text"))
    return parsed if isinstance(parsed, dict) else {}


def _started_payload(events: list[dict], session_id: str) -> dict | None:
    for event in events:
        if event["event_type"] == "session_started" and event["session_id"] == session_id:
            return event["payload"]
    return None


def verify_package(source) -> VerifyReport:
    """Replay a package on its own and check it against its own claims."""
    report = VerifyReport()
    if isinstance(source, (bytes, bytearray)):
        archive = zipfile.ZipFile(io.BytesIO(bytes(source)))
    else:
        archive = zipfile.ZipFile(Path(source))
    with archive:
        names = set(archive.namelist())

        # 1. Nothing in the package was altered after it was built. The
        #    checksums file cannot cover itself, and the manifest cannot
        #    contain its own digest, so those two envelope files are exempt.
        envelope = {CHECKSUM_FILE, "manifest.json"}
        checksums: dict[str, str] = {}
        if CHECKSUM_FILE not in names:
            report.check("package has checksums", False, CHECKSUM_FILE)
        for line in archive.read(CHECKSUM_FILE).decode("utf-8").splitlines():
            if line.strip():
                digest, _, path = line.partition("  ")
                checksums[path] = digest
        report.check("every file in the package is covered by the checksums",
                     names - envelope == set(checksums),
                     f"unlisted={sorted(names - envelope - set(checksums))}")
        for path, digest in sorted(checksums.items()):
            report.check(f"checksum {path}",
                         hashlib.sha256(archive.read(path)).hexdigest() == digest)

        # 2. The manifest describes exactly those files.
        manifest = json.loads(archive.read("manifest.json"))
        report.check("package format", manifest.get("package_format") == PACKAGE_FORMAT)
        listed = {c["path"]: c["sha256"] for c in manifest.get("components", [])}
        report.check("manifest components match the checksums", listed == checksums)

        # 3. The study chain recomputes from the package alone.
        events = _load_lines(archive.read("study/events.ndjson"))
        prev = GENESIS_HASH
        chain_ok = True
        for index, event in enumerate(events):
            recomputed = event_hash(
                event["sequence_number"], event["event_id"], event["occurred_at_utc"],
                event["monotonic_time_ms"], event["app_run_id"], event["session_id"],
                event["event_type"], event["event_version"], event["payload_text"], prev)
            if (event["sequence_number"] != index + 1 or event["prev_hash"] != prev
                    or recomputed != event["event_hash"]):
                chain_ok = False
                break
            prev = recomputed
        report.check(f"study event chain intact ({len(events)} events)", chain_ok)
        report.check("manifest chain head matches", manifest["chain"]["head_hash"] == (
            events[-1]["event_hash"] if events else GENESIS_HASH))

        # 3b. Only ``payload_text`` is hashed into the chain. Every payload
        #     consumed below (anchors, baselines, claims, reveals) is taken
        #     from it, never from the separate parsed ``payload`` field, and
        #     a parsed payload that differs from it fails the package: an
        #     altered anchor would otherwise pass beside an intact chain.
        diverged: list[int] = []
        for event in events:
            parsed = _authenticated_payload(event)
            if parsed != event.get("payload"):
                diverged.append(event["sequence_number"])
            event["payload"] = parsed
        report.check(f"every study event payload is its hashed payload_text ({len(events)} events)",
                     not diverged, f"diverged sequences {diverged[:12]}")

        # 4. Each session's journal evidence and claims.
        known = {entry["session_id"] for entry in manifest["sessions"]}
        for entry in manifest["sessions"]:
            _verify_session(report, entry, archive, events)

        # 5. Rules that span sessions.
        report.check("every anchored journal event belongs to a session in the package",
                     all(e["session_id"] in known for e in events
                         if e["event_type"] == "usage_event_anchored"))
        reveals: dict[int, list[int]] = {}
        for event in events:
            if event["event_type"] == "algorithm_revealed":
                block = event["payload"].get("block")
                if isinstance(block, int):
                    reveals.setdefault(block, []).append(event["sequence_number"])
        for block, sequences in sorted(reveals.items()):
            first_reveal = min(sequences)
            late = [
                e for e in events
                if e["event_type"] in PRE_REVEL_EVENT_TYPES and e["sequence_number"] > first_reveal
                and (_started_payload(events, e["session_id"]) or {}).get("block") == block
            ]
            report.check(f"block {block}: exclusions, answers, and the choice precede its reveal",
                         not late, f"{len(late)} recorded after the reveal")

        # 6. Balance, once the assignments are in the package.
        design = json.loads(archive.read("study/design.json"))
        authoritative = design.get("authoritative") or {}
        included = manifest["blinding"]["assignments_included"]
        # Neither the flag nor the design file is hashed, so each is checked
        # against the chain: assignments may be absent only while the chain
        # shows a registered block that is not revealed yet.
        report.check("the manifest's assignments-included flag matches the design file",
                     included == (design.get("authoritative") is not None))
        if not included:
            main_range, extension_range = _registered_ranges(report, events, protocol)
            withheld = _withheld_blocks(report, events, {}, protocol)
            if set(main_range) <= withheld and set(extension_range) <= withheld:
                report.note("Assignments are withheld while a preregistered block is unrevealed, "
                            "so balance is not verifiable from this package yet.")
            else:
                report.check("no assignment record may be withheld once every block it "
                             "schedules is revealed", False,
                             "unexcused blocks: " + str(sorted(
                                 (set(main_range) | set(extension_range)) - withheld)))
            return report
        if (any(e["event_type"] == "study_extended" for e in events)
                and not (authoritative.get("extension") or {}).get("schedule")):
            report.note("The extension's assignment record is withheld in this package, so its "
                        "blocks are not checked here.")
        schedule = list((authoritative.get("main") or {}).get("schedule", []))
        schedule += list((authoritative.get("extension") or {}).get("schedule", []))
        per_block: dict[int, list[str]] = {}
        for slot in schedule:
            per_block.setdefault(slot["block"], []).append(slot["algorithm"])
        report.check("every block contains each arm exactly once",
                     all(sorted(arms) == sorted(protocol.ARMS) for arms in per_block.values()),
                     f"{len(per_block)} blocks")
        per_arm: dict[str, int] = {}
        for arms in per_block.values():
            for arm in arms:
                per_arm[arm] = per_arm.get(arm, 0) + 1
        report.check("each arm has the same number of sessions",
                     len(set(per_arm.values())) <= 1, str(per_arm))
        assigned = {slot["slot_id"]: slot["algorithm"] for slot in schedule}
        # Which blocks are still withheld is read from the chain, which is
        # hashed, and never from the design file, which is not: a schedule
        # dropped from a package whose blocks are all revealed must fail
        # here, and could not be told from honest withholding otherwise.
        wrong, unverifiable = [], []
        for event in events:
            if event["event_type"] != "algorithm_revealed":
                continue
            started = _started_payload(events, event["session_id"]) or {}
            slot, block = started.get("slot_id"), started.get("block")
            if slot in assigned:
                if assigned[slot] != event["payload"].get("algorithm"):
                    wrong.append(event["payload"].get("blind_code"))
            elif block in _withheld_blocks(report, events, authoritative, protocol):
                unverifiable.append(event["payload"].get("blind_code"))
            else:
                wrong.append(event["payload"].get("blind_code"))
        report.check("revealed behaviors match the preregistered assignment", not wrong, str(wrong))
        if unverifiable:
            report.note(f"Reveals whose assignment is still withheld in this package are not "
                        f"compared: {len(unverifiable)} session(s).")
    return report


def _whole_number(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _withheld_blocks(report: "VerifyReport", events: list[dict], authoritative: dict,
                     protocol) -> set[int]:
    """Blocks whose reveals this package cannot compare, because their schedule
    is absent and the chain shows the schedule is not fully revealed yet. An
    absent schedule whose every block is revealed withholds nothing."""
    main_range, extension_range = _registered_ranges(report, events, protocol)
    revealed = {(_started_payload(events, e["session_id"]) or {}).get("block")
                for e in events if e["event_type"] == "algorithm_revealed"}
    blocks: set[int] = set()
    if not (authoritative.get("main") or {}).get("schedule") and any(
            b not in revealed for b in main_range):
        blocks.update(main_range)
    if extension_range and not (authoritative.get("extension") or {}).get("schedule") and any(
            b not in revealed for b in extension_range):
        blocks.update(extension_range)
    return blocks


def _registered_ranges(report: "VerifyReport", events: list[dict], protocol):
    """The main blocks and, when the chain records an extension, its blocks,
    both read from the chain and checked for shape."""
    preregistered = next((e["payload"] for e in events
                          if e["event_type"] == "study_preregistered"), {})
    main_count = preregistered.get("main_blocks")
    if not _whole_number(main_count) or not 1 <= main_count <= protocol.MAIN_BLOCKS:
        report.check("the preregistered record states its number of main blocks", False,
                     repr(main_count))
        main_count = protocol.MAIN_BLOCKS
    main_range = range(1, main_count + 1)
    extension_range: range = range(0)
    for event in events:
        if event["event_type"] != "study_extended":
            continue
        first, last = event["payload"].get("first_block"), event["payload"].get("last_block")
        sound = (_whole_number(first) and _whole_number(last) and first == main_count + 1
                 and first <= last <= main_count + protocol.EXTENSION_BLOCKS)
        report.check("the extension record states a range of whole blocks after the main study",
                     sound, repr(first) + " " + repr(last))
        if sound:
            extension_range = range(first, last + 1)
    return main_range, extension_range


def _legitimately_withheld(row: dict, anchor: dict | None, revealed: bool) -> bool:
    """Whether a journal row is one the exporter withheld for blinding: a
    queue-related row of a session not revealed on the chain. Neither the
    mark nor the row's own type can be checked against a hash here, because
    the exporter strips the hashed payload, so both must be confirmed by the
    row's chain-authenticated anchor. The payload itself cannot be checked."""
    return (bool(row.get("_withheld")) and not revealed and anchor is not None
            and row.get("event_type") in study_replay.WITHHELD_USAGE_TYPES
            and anchor.get("usage_event_type") == row.get("event_type")
            and anchor.get("shuffle_session_id") == row.get("shuffle_session_id"))


def _unanchored_queue_row(row: dict, anchor: dict | None, revealed: bool) -> bool:
    """A marked queue-related row of an unrevealed session that has no anchor
    in this package. No anchor can confirm or refute its mark; the anchor
    check admits it only in a session recorded unscorable for a lost anchor."""
    return (bool(row.get("_withheld")) and not revealed and anchor is None
            and row.get("event_type") in study_replay.WITHHELD_USAGE_TYPES)


def _parsed_journal_payload(text) -> object:
    """A journal row's payload as its hashed text states it, or ``None`` when
    the text is missing or is not JSON."""
    if not isinstance(text, str):
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _verify_session(report: VerifyReport, entry: dict, archive, events: list[dict]) -> None:
    sid = entry["session_id"]
    label = f"session {entry['number']} ({entry['blind_code']})"
    rows = _load_lines(archive.read(entry["event_file"]))
    own = [e for e in events if e.get("session_id") == sid]
    anchors = {e["payload"]["usage_sequence_number"]: {
                   **e["payload"], "anchor_sequence_number": e["sequence_number"]}
               for e in own if e["event_type"] == "usage_event_anchored"
               and "usage_sequence_number" in e["payload"]}
    # The chain, not the manifest envelope, says whether the session was
    # revealed: revealing appends an algorithm_revealed event for it.
    revealed = any(e["event_type"] == "algorithm_revealed" for e in own)
    report.check(f"{label}: manifest reveal state agrees with the chain's reveal events",
                 bool(entry["revealed"]) == revealed)
    started = next((e for e in own if e["event_type"] == "session_started"), None)
    ended = next((e for e in own if e["event_type"] == "session_ended"), None)
    claims = ended["payload"].get("validity") if ended else None
    # A session recorded unscorable is an honest record of incomplete evidence,
    # not a broken package: a lost anchor or a replay disagreement it names is
    # expected in it. An anchor that does not hash to its journal event never is.
    # A session demoted after it ended (a journal edit found at startup) keeps
    # its intact end record, so its package is reported as inconsistent.
    named_problems = claims.get("integrity_problems") if isinstance(claims, dict) else None
    excused = (isinstance(claims, dict) and claims.get("status") == UNSCORABLE
               and set(named_problems if isinstance(named_problems, list) else []))

    anchored = linked = playback_linked = True
    unanchored_rows = mismatched_rows = 0
    withheld = mislabelled = 0
    # Rows whose payloads count as evidence: everything not legitimately withheld.
    judged: set[int] = set()
    for row in rows:
        anchor = anchors.get(row["sequence_number"])
        if _legitimately_withheld(row, anchor, revealed):
            withheld += 1
            continue
        judged.add(row["sequence_number"])
        # A withheld mark that the anchor does not confirm is reported, and the
        # row is judged in full like any other. The exception is a queue-related
        # row of an unrevealed session that has no anchor in this package; the
        # anchor check below admits it only in a session recorded unscorable
        # for the lost anchor.
        if row.get("_withheld") and not _unanchored_queue_row(row, anchor, revealed):
            mislabelled += 1
        if (_parsed_journal_payload(row.get("payload_text")) != row.get("payload") or anchor is None
                or anchor.get("usage_event_sha256") != row_hash(row)):
            anchored = False
            if anchor is None:
                unanchored_rows += 1
            else:
                mismatched_rows += 1
        if row.get("scored_session_id") != sid:
            linked = False
        if (row.get("event_type") in study_replay.PLAYBACK_EVENT_TYPES
                and (not row.get("shuffle_session_id") or row.get("queue_revision") is None)):
            playback_linked = False
    report.check(f"{label}: every journal event matches its chain anchor",
                 anchored or (mismatched_rows == 0 and bool(excused)
                              and "usage_event_unanchored" in excused),
                 "" if anchored else f"{unanchored_rows} without an anchor, "
                 f"{mismatched_rows} not matching their anchor")
    report.check(f"{label}: every row marked withheld is a queue-related row of an unrevealed "
                 "session, as its chain anchor confirms, unless it has no anchor",
                 mislabelled == 0, f"{mislabelled} row(s) marked withheld without that basis")
    report.check(f"{label}: every journal event names the scored session", linked)
    report.check(f"{label}: every playback event names its shuffle session and queue revision",
                 playback_linked)
    # The other direction, a journal event without an anchor, is the check above.
    report.check(f"{label}: no anchor lacks its journal event",
                 set(anchors) <= {r["sequence_number"] for r in rows}
                 or (bool(excused) and "anchor_without_usage_event" in excused))
    sequences = [r["sequence_number"] for r in rows]
    report.check(f"{label}: journal sequence is contiguous", bool(sequences) and sequences == list(
        range(sequences[0], sequences[0] + len(sequences))))
    if withheld:
        report.note(f"{label}: {withheld} queue-related journal payload(s) withheld "
                    "(session not revealed).")

    baselines = {e["payload"]["track_id"]: {
                     **e["payload"], "study_sequence_number": e["sequence_number"]}
                 for e in own if e["event_type"] == "session_track_baseline"
                 and "track_id" in e["payload"]}
    # The thresholds are replayed under the policy the session's start record
    # names on the chain. A record without the marker was written by the
    # strict player. A marker this verifier does not know is rejected and the
    # transitions are not judged under any other rule.
    policy = None if started is None else study_replay.session_numeric_policy(
        started["payload"])
    report.check(f"{label}: numeric policy is supported", policy is not None,
                 repr((started or {}).get("payload", {}).get(study_replay.NUMERIC_POLICY_KEY)))
    if policy is not None:
        report.note(f"{label}: numeric policy {policy.name} (margin {policy.margin_seconds!r}s)")
    replay = (study_replay.replay_transitions(rows, baselines, policy) if policy is not None
              else {"agrees": False, "missing": [], "extra": []})
    report.check(f"{label}: threshold transitions re-derived from raw events",
                 policy is not None
                 and (replay["agrees"] or (bool(excused) and "replay_mismatch" in excused)),
                 f"missing={len(replay['missing'])} extra={len(replay['extra'])}")
    # Withheld payloads are not evidence in this package, so their anchors are
    # not judged here.
    evidence = study_replay.evidence_problems(
        [r for r in rows if r["sequence_number"] in judged],
        {seq: a for seq, a in anchors.items() if seq in judged}, baselines)

    if started is None or ended is None:
        report.note(f"{label}: not ended yet, so validity is not checked.")
        return
    if not isinstance(claims, dict):
        report.check(f"{label}: the end record carries its validity claims", False)
        return
    report.check(f"{label}: recorded integrity outcome matches the evidence in the package",
                 all(problem in (claims.get("integrity_problems") or []) for problem in evidence)
                 and (policy is None
                      or replay["agrees"]
                      or "replay_mismatch" in (claims.get("integrity_problems") or [])),
                 f"unrecorded={sorted(set(evidence) - set(claims.get('integrity_problems') or []))}")
    duration = (datetime.fromisoformat(ended["occurred_at_utc"])
                - datetime.fromisoformat(started["occurred_at_utc"])).total_seconds()
    report.check(f"{label}: duration re-derived from event times",
                 abs(duration - claims["duration_seconds"]) <= DURATION_TOLERANCE_SECONDS,
                 f"{duration:.1f}s vs claimed {claims['duration_seconds']}s")
    summary = study_replay.summarize(rows)
    for key in ("qualifying_listened", "brief_skips", "meaningful_exposures", "encounters",
                "reshuffles", "queue_edits", "manual_selections"):
        report.check(f"{label}: {key} re-derived", summary[key] == claims.get(key),
                     f"{summary[key]} vs claimed {claims.get(key)}")
    report.check(f"{label}: countable playback re-derived",
                 abs(summary["countable_seconds"] - claims["countable_seconds"]) <= SECONDS_TOLERANCE)
    validity = protocol.assess_validity(duration, summary["qualifying_listened"])
    report.check(f"{label}: validity rule re-applied",
                 all(validity[k] == claims[k] for k in
                     ("meets_duration", "meets_listens", "meets_rule", "basis")))
    problems = claims.get("integrity_problems") or []
    expected = UNSCORABLE if problems else (AWAITING_FEEDBACK if claims["meets_rule"] else INVALID)
    report.check(f"{label}: status recorded at the end follows the rule and the integrity check",
                 claims["status"] == expected, f"{claims['status']} vs {expected}")
    submissions = [e for e in own if e["event_type"] == "feedback_submitted"]
    corrections = [e for e in own if e["event_type"] == "feedback_corrected"]
    report.check(f"{label}: at most one rating submission", len(submissions) <= 1)
    if submissions:
        links_ok = all(c["payload"].get("corrects") == submissions[0]["event_id"] for c in corrections)
    else:
        links_ok = not corrections
    report.check(f"{label}: every correction links to the original submission", links_ok)
    if claims.get("needs_decision"):
        decided = any(e["event_type"] in ("session_kept", "session_excluded") for e in own)
        report.check(f"{label}: rated only after the interruption decision",
                     not submissions or decided)
