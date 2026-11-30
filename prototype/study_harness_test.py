"""Scored-session validation harness tests (ticket 16).

Every case runs on a disposable server: ephemeral port, temp data dir, fake
library. The live server (port 8765) and the live data dir are never opened;
the last case proves the live files are byte-for-byte unchanged.

Run:  python study_harness_test.py
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile

import study_test_support as support
from study_test_support import (
    FakeClock,
    brief_skip,
    check,
    live_data_fingerprint,
    next_track,
    qualifying_listen,
    section,
)

ANSWERS = {
    "felt_fresh": 6,
    "pleasantly_surprising": 5,
    "too_predictable": 2,
    "overall_enjoyment": 6,
    "would_keep_listening": 7,
    "favorite_balance": 1,
    "repeated_too_soon": False,
    "implicated_track_id": None,
    "note": "sounded varied",
}

# Every identifier by which a participant could recognize a queue behavior:
# internal ids, display labels, the legacy fixed blind codes, and the version
# strings the journal records. None may appear in a blinded response.
ALGORITHM_WORDS = (
    "candidate_b", "candidate_a", "weights_only", "fresh_uniform", "oldest_first",
    "Candidate", "Weights Only", "Fresh Uniform", "Oldest First",
    "Mode S", "Mode R", "Mode K", "Mode W", "Mode O",
    "cov-random-slots", "cov-adaptive-guard", "weights-only/", "fresh-uniform/",
    "oldest-first/", "algorithm_version", "config_fingerprint", '"seed"',
)


def setup_study(c, pool_name="Fixture Pool"):
    """Create a pool over the fixture library and preregister the study."""
    _, pool = c.post("/api/pool", {"name": pool_name})
    status, study = c.post("/api/study/preregister", {"pool_id": pool["pool_id"]})
    check("study preregistered", status == 200, f"status={status}")
    return study


# ---------------------------------------------------------------------------
# Slice 1: start -> linked playback -> end -> validity -> feedback -> export
# ---------------------------------------------------------------------------

def case_one_complete_session_and_export():
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)

        section("start a scored session")
        status, started = c.post("/api/study/sessions/start",
                                 {"context": "working at desk", "output": "headphones"})
        check("session start accepted", status == 200, f"status={status} {started if status != 200 else ''}")
        session = started["session"]
        sid = session["session_id"]
        check("session is active in block 1", session["status"] == "active"
              and session["block"] == 1, f"status={session.get('status')} block={session.get('block')}")
        check("session carries the listener's context and output",
              session["context"] == "working at desk" and session["output"] == "headphones")
        check("session shows a blind code and no algorithm",
              isinstance(session.get("blind_code"), str) and len(session["blind_code"]) >= 2
              and session.get("algorithm") is None and session["revealed"] is False,
              f"code={session.get('blind_code')} algorithm={session.get('algorithm')}")
        check("a queue was generated for the session", started.get("queue_length", 0) > 0,
              f"{started.get('queue_length')} entries")

        section("capture linked playback")
        for _ in range(2):
            brief_skip(c)
            next_track(c)
            fx.clock.advance(10)
        played = []
        for _ in range(10):
            _, queue = c.get("/api/queue")
            played.append(queue["now_playing"]["track_id"])
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)

        section("end the session and determine validity")
        status, ended = c.post("/api/study/sessions/end", {})
        check("session end accepted", status == 200, f"status={status}")
        validity = ended["session"]["validity"]
        check("10 qualifying listened tracks counted", validity["qualifying_listened"] == 10,
              f"{validity.get('qualifying_listened')}")
        check("duration 2020s is below the 45-minute floor",
              validity["meets_duration"] is False and validity["duration_seconds"] == 2020,
              f"{validity.get('duration_seconds')}s")
        check("session is valid through the qualifying-listen clause",
              validity["meets_listens"] is True and validity["meets_rule"] is True
              and validity["basis"] == "qualifying_listens", str({k: validity.get(k) for k in (
                  "meets_listens", "meets_rule", "basis")}))
        check("2 brief skips recorded", validity["brief_skips"] == 2,
              f"{validity.get('brief_skips')}")
        check("10 meaningful exposures recorded", validity["meaningful_exposures"] == 10,
              f"{validity.get('meaningful_exposures')}")
        check("evidence integrity is clean", validity["integrity_ok"] is True,
              str(validity.get("integrity_problems")))
        check("session awaits feedback", ended["session"]["status"] == "awaiting_feedback",
              ended["session"]["status"])

        section("collect feedback")
        status, questionnaire = c.get(f"/api/study/sessions/{sid}/questionnaire")
        check("questionnaire is served", status == 200
              and questionnaire.get("questionnaire", {}).get("protocol_version") == 1)
        answers = dict(ANSWERS, implicated_track_id=played[3], repeated_too_soon=True)
        status, feedback = c.post("/api/study/sessions/feedback",
                                  {"session_id": sid, "answers": answers})
        check("feedback accepted", status == 200, f"status={status}")
        check("session complete after feedback", feedback["session"]["status"] == "complete")
        check("stored answers match what was submitted",
              feedback["session"]["feedback"]["answers"] == answers)

        section("export a scorecard and replayable evidence")
        status, card = c.get("/api/study/scorecard")
        check("scorecard served", status == 200 and card.get("markdown", "").strip() != "",
              f"status={status} {card if status != 200 else ''}")
        md = card["markdown"]
        check("scorecard lists the session", session["blind_code"] in md)
        check("scorecard reports 10 qualifying listens and a valid session",
              "| 10 |" in md and "awaiting_feedback" in md.replace(" ", "_")
              or "complete" in md)
        check("scorecard states its evidence class", "synthetic" in md.lower())
        check("scorecard does not name any algorithm while blinded",
              not any(word in md for word in ALGORITHM_WORDS), "found an algorithm name")

        status, blob, headers = c.get("/api/study/export", raw=True)
        check("export is a zip package", status == 200 and blob[:2] == b"PK",
              f"status={status} len={len(blob)}")
        names = zipfile.ZipFile(io.BytesIO(blob)).namelist()
        for required in ("manifest.json", "checksums.sha256", "scorecard.md",
                         "study/events.ndjson"):
            check(f"package contains {required}", required in names, str(names))
        check("package contains no audio or paths",
              not any(n.lower().endswith((".mp3", ".flac", ".m4a", ".wav", ".opus", ".aac"))
                      for n in names)
              and b"nonexistent-fixture" not in blob and b"file_path" not in blob)
        manifest = json.loads(zipfile.ZipFile(io.BytesIO(blob)).read("manifest.json"))
        check("manifest declares the evidence class", manifest["evidence_class"] == "synthetic")

        import study_export
        report = study_export.verify_package(blob)
        for line in report.lines:
            print(f"        {line}")
        check("independent verifier accepts the package", report.ok,
              f"{report.failed} failed of {report.total}")
    finally:
        support.shutdown_fixture_server(fx)


def run_valid_session(fx, c, answers=ANSWERS, *, listens=10, extra_seconds=0.0,
                      check_start=True):
    """Start, listen to ``listens`` qualifying tracks, end, and rate."""
    status, started = c.post("/api/study/sessions/start",
                             {"context": "testing at desk", "output": "headphones"})
    if check_start:
        check("session start accepted", status == 200, f"status={status} {started if status != 200 else ''}")
    played = []
    for _ in range(listens):
        _, queue = c.get("/api/queue")
        played.append(queue["now_playing"]["track_id"])
        qualifying_listen(c, 200.0)
        fx.clock.advance(200)
    if extra_seconds:
        fx.clock.advance(extra_seconds)
    status, ended = c.post("/api/study/sessions/end", {})
    check("session end accepted", status == 200, f"status={status}")
    if answers is not None:
        status, feedback = c.post("/api/study/sessions/feedback",
                                  {"session_id": started["session"]["session_id"], "answers": answers})
        check("feedback accepted", status == 200, f"status={status} {feedback if status != 200 else ''}")
        return feedback["session"]
    return ended["session"]


def leaks_in(history, words=ALGORITHM_WORDS):
    found = []
    for method, path, status, text in history:
        for word in words:
            if word in text:
                found.append(f"{method} {path} [{status}] contains {word!r}")
    return found


# ---------------------------------------------------------------------------
# Slice 2: nothing participant-facing names the assigned behavior before reveal
# ---------------------------------------------------------------------------

def case_no_disclosure_before_reveal():
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)
        track_ids = [t.track_id for t in support.fixture_tracks()]
        _, other_pool = c.post("/api/pool", {"name": "Other Pool", "track_ids": track_ids[:10]})

        mark = len(c.history)
        status, started = c.post("/api/study/sessions/start",
                                 {"context": "first blinded session", "output": "headphones"})
        check("session 1 started", status == 200, f"status={status}")
        first = started["session"]

        section("provoke every refusal path while blinded")
        status, body = c.post("/api/study/sessions/start", {"context": "x", "output": "speakers"})
        check("a second session cannot start", status == 409 and body.get("error") == "session_active")
        status, body = c.post("/api/arm", {"algorithm": "fresh_uniform"})
        check("arming another behavior is refused inside a session",
              status == 409 and body.get("error") == "study_session_active", str(body))
        status, body = c.post("/api/shuffle", {"pool_id": other_pool["pool_id"]})
        check("shuffling another pool is refused inside a session",
              status == 409 and body.get("error") == "study_pool_fixed", str(body))
        status, body = c.post("/api/study/sessions/feedback",
                              {"session_id": first["session_id"], "answers": {"felt_fresh": 9}})
        check("rating an active session is refused", status == 409, f"status={status}")
        status, body = c.post("/api/study/blocks/choice", {"block": 1, "chosen_session_id": "nope"})
        check("block choice before the block is complete is refused", status == 409, f"status={status}")
        status, body = c.post("/api/study/blocks/reveal", {"block": 1})
        check("reveal before the block choice is refused",
              status == 409 and body.get("error") == "block_choice_required", str(body))
        status, body = c.post("/api/study/blocks/reveal", {"block": "not-a-block"})
        check("an unknown block is refused", status == 404, f"status={status}")
        status, body = c.get("/api/study/sessions/std_missing/questionnaire")
        check("an unknown session is refused", status == 404, f"status={status}")

        section("an internal failure must not leak through its message")
        harness = fx.state.study
        original = harness.public_view

        def exploding_view():
            raise RuntimeError("boom while handling candidate_b seed 12345")
        harness.public_view = exploding_view
        try:
            status, body = c.get("/api/study")
        finally:
            harness.public_view = original
        check("an internal failure returns a generic error",
              status == 500 and body.get("error") == "internal_error", f"status={status} {body}")

        section("ordinary player surfaces stay blinded")
        status, state = c.get("/api/state")
        check("player state names no behavior during a session",
              state["algorithms"] == [] and state["armed_algorithm_id"] is None
              and state["scored_session_active"] is True, str(state)[:200])
        status, queue = c.get("/api/queue")
        check("now playing shows the blind code as the active mode",
              queue["now_playing"]["active_algorithm"] == first["blind_code"], str(queue["now_playing"]))
        status, events = c.get("/api/journal/events")
        withheld = [e for e in events["events"] if e["event_type"] in ("shuffle_requested", "queue_generated")]
        check("journal view withholds the queue-generation payloads of a blinded session",
              withheld and all(e["payload"].get("withheld") for e in withheld)
              and all("payload_text" not in e for e in events["events"]),
              f"{len(withheld)} generation events")
        c.get("/api/tracks?limit=3")
        c.get("/api/pools")
        c.get("/api/history")
        c.get("/api/study/scorecard")
        c.get("/api/study/export", raw=True)
        c.get(f"/api/study/sessions/{first['session_id']}/questionnaire")

        section("finish the block label-hidden, then scan everything")
        for _ in range(10):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        status, ended = c.post("/api/study/sessions/end", {})
        sid1 = ended["session"]["session_id"]
        status, bad = c.post("/api/study/sessions/feedback",
                             {"session_id": sid1, "answers": dict(ANSWERS, felt_fresh=8)})
        check("an out-of-range rating is refused with a readable reason",
              status == 400 and bad.get("error") == "invalid_answers", str(bad))
        status, feedback = c.post("/api/study/sessions/feedback", {"session_id": sid1, "answers": ANSWERS})
        check("session 1 rated", status == 200, str(feedback)[:200])
        run_valid_session(fx, c)
        run_valid_session(fx, c)

        _, view = c.get("/api/study")
        block = view["study"]["blocks"][0]
        check("block 1 holds three rated valid sessions",
              block["complete"] and len(block["sessions"]) == 3
              and all(s["status"] == "complete" for s in block["sessions"]), str(block)[:300])
        check("no session view carries an algorithm key before reveal",
              all("algorithm" not in s for b in view["study"]["blocks"] for s in b["sessions"]))

        found = leaks_in(c.history[mark:])
        check("no algorithm identifier appears in any response before reveal", not found,
              "; ".join(found[:4]))

        status, choice = c.post("/api/study/blocks/choice",
                                {"block": 1, "chosen_session_id": block["sessions"][1]["session_id"]})
        check("block choice accepted", status == 200, str(choice)[:200])
        found = leaks_in(c.history[mark:])
        check("still nothing named after the block choice", not found, "; ".join(found[:4]))

        status, revealed = c.post("/api/study/blocks/reveal", {"block": 1})
        check("block 1 revealed", status == 200, str(revealed)[:200])
        names = [s.get("algorithm") for s in revealed["block"]["sessions"]]
        check("the reveal names a different behavior for each session in the block",
              sorted(names) == sorted(["candidate_b", "weights_only", "fresh_uniform"]), str(names))

        section("later blocks stay blinded after an earlier reveal")
        mark = len(c.history)
        status, started = c.post("/api/study/sessions/start",
                                 {"context": "block two", "output": "speakers"})
        check("session 4 starts in block 2", status == 200
              and started["session"]["block"] == 2, f"status={status}")
        qualifying_listen(c, 200.0)
        c.get("/api/study")
        c.get("/api/state")
        c.get("/api/queue")
        c.get("/api/journal/events")
        c.get("/api/study/scorecard")
        c.get("/api/study/export", raw=True)
        _, view = c.get("/api/study")
        later = [s for b in view["study"]["blocks"][1:] for s in b["sessions"]]
        check("sessions of unrevealed blocks still carry no algorithm key",
              later and all("algorithm" not in s for s in later))
        check("the active session of block 2 still shows only its blind code",
              view["study"]["active"]["revealed"] is False
              and "algorithm" not in view["study"]["active"])
    finally:
        support.shutdown_fixture_server(fx)


# ---------------------------------------------------------------------------
# Slice 3a: the validity rule exactly as specified, and interruption semantics
# ---------------------------------------------------------------------------

def start_session(c, context="testing", output="headphones"):
    status, started = c.post("/api/study/sessions/start", {"context": context, "output": output})
    check("session start accepted", status == 200, f"status={status} {started if status != 200 else ''}")
    return started["session"]


def end_session(c):
    status, ended = c.post("/api/study/sessions/end", {})
    check("session end accepted", status == 200, f"status={status} {ended if status != 200 else ''}")
    return ended["session"]


def rate(c, session, answers=ANSWERS):
    status, feedback = c.post("/api/study/sessions/feedback",
                              {"session_id": session["session_id"], "answers": answers})
    check("feedback accepted", status == 200, f"status={status} {feedback if status != 200 else ''}")
    return feedback["session"]


def next_slot(c):
    _, view = c.get("/api/study")
    return view["study"]["next"]


def case_validity_boundaries():
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)

        section("44 min 59 s with 9 qualifying listens: one short on both clauses")
        first = start_session(c)
        for _ in range(9):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        fx.clock.advance(2699 - 1800)
        ended = end_session(c)
        validity = ended["validity"]
        check("9 qualifying listens counted", validity["qualifying_listened"] == 9, str(validity["qualifying_listened"]))
        check("duration is 2699 seconds", validity["duration_seconds"] == 2699, str(validity["duration_seconds"]))
        check("neither clause is met", validity["meets_duration"] is False
              and validity["meets_listens"] is False and validity["meets_rule"] is False
              and validity["basis"] is None)
        check("the session is invalid", ended["status"] == "invalid", ended["status"])
        check("an invalid session is replaced in the same slot",
              next_slot(c)["slot_id"] == first["slot_id"] and next_slot(c)["attempt"] == 2,
              str(next_slot(c)))

        section("exactly 45 min with no qualifying listens: valid by duration")
        second = start_session(c)
        fx.clock.advance(2700)
        ended = end_session(c)
        validity = ended["validity"]
        check("duration is exactly 2700 seconds", validity["duration_seconds"] == 2700,
              str(validity["duration_seconds"]))
        check("the duration clause is met at the boundary",
              validity["meets_duration"] is True and validity["meets_listens"] is False
              and validity["basis"] == "duration", str(validity["basis"]))
        check("the session awaits feedback", ended["status"] == "awaiting_feedback", ended["status"])
        rate(c, ended)
        check("the replacement completes slot 1 and the study moves to slot 2",
              next_slot(c)["slot_id"] == "b01s2" and next_slot(c)["attempt"] == 1, str(next_slot(c)))

        section("33 min 20 s with 10 qualifying listens: valid by listens")
        start_session(c)
        for _ in range(10):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        ended = end_session(c)
        validity = ended["validity"]
        check("10 qualifying listens is exactly the listens clause",
              validity["qualifying_listened"] == 10 and validity["meets_listens"] is True
              and validity["meets_duration"] is False
              and validity["basis"] == "qualifying_listens", str(validity["basis"]))
        rate(c, ended)

        section("46 min with 10 qualifying listens: valid on both clauses")
        start_session(c)
        for _ in range(10):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        fx.clock.advance(760)
        ended = end_session(c)
        validity = ended["validity"]
        check("both clauses are met",
              validity["duration_seconds"] == 2760 and validity["basis"] == "both",
              str(validity["basis"]))
        rate(c, ended)

        section("a session that did not meet the rule cannot be rated into validity")
        start_session(c)
        fx.clock.advance(600)
        ended = end_session(c)
        check("a 10-minute session with no listens is invalid", ended["status"] == "invalid")
        rated = rate(c, ended, dict(ANSWERS, note="too short to judge"))
        check("rating an invalid session leaves it invalid and unscored",
              rated["status"] == "invalid" and rated["feedback"]["submitted"] is True,
              rated["status"])
        _, view = c.get("/api/study")
        check("it still does not count as a valid session", view["study"]["counts"]["valid"] == 3,
              str(view["study"]["counts"]))
    finally:
        support.shutdown_fixture_server(fx)


def case_interruptions():
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)

        section("an invalidating interruption must be decided before rating")
        start_session(c)
        for _ in range(10):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        status, marked = c.post("/api/study/sessions/interruption",
                                {"kind": "unavoidable_interruption", "note": "someone at the door"})
        check("interruption recorded", status == 200 and marked["session"]["needs_decision"] is True,
              f"status={status}")
        check("interruption carries its kind, note, and time in the session",
              marked["session"]["interruptions"][0]["kind"] == "unavoidable_interruption"
              and marked["session"]["interruptions"][0]["note"] == "someone at the door"
              and marked["session"]["interruptions"][0]["elapsed_seconds"] == 2000,
              str(marked["session"]["interruptions"]))
        ended = end_session(c)
        check("the session meets the rule but awaits a decision",
              ended["status"] == "awaiting_feedback" and ended["needs_decision"] is True)
        status, refused = c.post("/api/study/sessions/feedback",
                                 {"session_id": ended["session_id"], "answers": ANSWERS})
        check("rating is refused until the listener excludes or keeps the session",
              status == 409 and refused.get("error") == "interruption_decision_required", str(refused))
        status, kept = c.post("/api/study/sessions/keep",
                              {"session_id": ended["session_id"], "note": "two minutes, then continued"})
        check("the listener can keep the session", status == 200
              and kept["session"]["needs_decision"] is False
              and kept["session"]["kept_despite_interruption"] is True, f"status={status}")
        rated = rate(c, ended)
        check("the kept session is rated and counts",
              rated["status"] == "complete" and rated["validity"]["interruptions"] == 1)

        section("a technical failure: exclude, then replace in the same slot")
        failed = start_session(c)
        for _ in range(10):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        c.post("/api/study/sessions/interruption", {"kind": "technical_failure"})
        ended = end_session(c)
        check("the session ends and awaits the decision", ended["status"] == "awaiting_feedback")
        status, excluded = c.post("/api/study/sessions/exclude",
                                  {"session_id": ended["session_id"], "reason": "technical_failure",
                                   "note": "audio device dropped out"})
        check("the session is excluded",
              status == 200 and excluded["session"]["status"] == "excluded"
              and excluded["session"]["exclusion"]["reason"] == "technical_failure", str(excluded)[:200])
        check("the slot needs a replacement",
              next_slot(c)["slot_id"] == failed["slot_id"] and next_slot(c)["attempt"] == 2,
              str(next_slot(c)))
        status, refused = c.post("/api/study/sessions/feedback",
                                 {"session_id": ended["session_id"], "answers": ANSWERS})
        check("an excluded session is never rated",
              status == 409 and refused.get("error") == "session_excluded", str(refused))
        start_session(c)
        for _ in range(10):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        rate(c, end_session(c))

        section("an ordinary pause-like interruption needs no decision")
        third_slot = start_session(c)
        c.post("/api/study/sessions/interruption", {"kind": "other", "note": "quick break"})
        for _ in range(10):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        ended = end_session(c)
        check("no decision is required for an ordinary interruption",
              ended["needs_decision"] is False and ended["validity"]["interruptions"] == 1)
        rate(c, ended)

        section("reveal: the replacement ran the same behavior as the attempt it replaced")
        _, view = c.get("/api/study")
        block = view["study"]["blocks"][0]
        c.post("/api/study/blocks/choice", {"block": 1, "chosen_session_id": third_slot["session_id"]})
        _, revealed = c.post("/api/study/blocks/reveal", {"block": 1})
        by_slot = {}
        for s in revealed["block"]["sessions"]:
            by_slot.setdefault(s["slot_id"], []).append(s["algorithm"])
        replaced = by_slot[failed["slot_id"]]
        check("the excluded attempt and its replacement used the same behavior",
              len(replaced) == 2 and replaced[0] == replaced[1], str(by_slot))
        check("the block still holds each behavior exactly once",
              sorted({s["algorithm"] for s in revealed["block"]["sessions"]})
              == sorted(["candidate_b", "weights_only", "fresh_uniform"]), str(by_slot))
    finally:
        support.shutdown_fixture_server(fx)


def case_exclusions_corrections_and_reveal_ordering():
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)
        mark = len(c.history)
        s1 = run_valid_session(fx, c, dict(ANSWERS, felt_fresh=4), check_start=False)
        s2 = run_valid_session(fx, c, dict(ANSWERS, felt_fresh=5), check_start=False)
        s3 = run_valid_session(fx, c, dict(ANSWERS, felt_fresh=6), check_start=False)

        section("corrections link to the original and never rewrite it")
        status, again = c.post("/api/study/sessions/feedback", {"session_id": s1["session_id"], "answers": ANSWERS})
        check("a second submission is refused", status == 409
              and again.get("error") == "feedback_already_submitted", str(again))
        status, bad = c.post("/api/study/sessions/feedback/correct",
                             {"session_id": s1["session_id"], "answers": dict(ANSWERS, felt_fresh=3), "reason": "  "})
        check("a correction needs a reason", status == 400
              and bad.get("error") == "correction_reason_required", str(bad))
        status, bad = c.post("/api/study/sessions/feedback/correct",
                             {"session_id": s1["session_id"], "answers": dict(ANSWERS, felt_fresh=9), "reason": "typo"})
        check("a correction is validated like a submission", status == 400
              and bad.get("error") == "invalid_answers", str(bad))
        status, corrected = c.post("/api/study/sessions/feedback/correct",
                                   {"session_id": s1["session_id"],
                                    "answers": dict(ANSWERS, felt_fresh=3, note="pressed the wrong button"),
                                    "reason": "misclick"})
        check("correction accepted", status == 200, f"status={status}")
        feedback = corrected["session"]["feedback"]
        check("the current answer is the corrected one", feedback["answers"]["felt_fresh"] == 3)
        check("the original answer is preserved", feedback["original_answers"]["felt_fresh"] == 4)
        check("the correction links to the original submission",
              len(feedback["corrections"]) == 1 and feedback["corrections"][0]["reason"] == "misclick"
              and feedback["corrections"][0]["corrects"] == feedback["event_id"]
              and feedback["corrections"][0]["answers"]["felt_fresh"] == 3, str(feedback)[:300])
        status, corrected = c.post("/api/study/sessions/feedback/correct",
                                   {"session_id": s1["session_id"], "answers": dict(ANSWERS, felt_fresh=2), "reason": "second look"})
        feedback = corrected["session"]["feedback"]
        check("a second correction still links to the original",
              feedback["answers"]["felt_fresh"] == 2 and len(feedback["corrections"]) == 2
              and all(corr["corrects"] == feedback["event_id"] for corr in feedback["corrections"]))
        unrated = start_session(c)
        fx.clock.advance(300)
        unrated = end_session(c)
        status, bad = c.post("/api/study/sessions/feedback/correct",
                             {"session_id": unrated["session_id"], "answers": ANSWERS, "reason": "x"})
        check("nothing can be corrected before a rating exists", status == 409
              and bad.get("error") == "feedback_not_submitted", str(bad))

        section("excluding a completed session reopens its slot")
        status, excluded = c.post("/api/study/sessions/exclude",
                                  {"session_id": s3["session_id"], "reason": "unavoidable_interruption"})
        check("a completed session can still be excluded while blinded", status == 200
              and excluded["session"]["status"] == "excluded", f"status={status}")
        check("an excluded session offers no correction",
              excluded["session"]["can_correct"] is False, str(excluded["session"]["can_correct"]))
        status, bad = c.post("/api/study/sessions/feedback/correct",
                             {"session_id": s3["session_id"], "answers": dict(ANSWERS, felt_fresh=1), "reason": "x"})
        check("correcting an excluded session's answers is refused", status == 409
              and bad.get("error") == "session_excluded", str(bad))
        status, bad = c.post("/api/study/sessions/exclude",
                             {"session_id": s3["session_id"], "reason": "other"})
        check("an excluded session cannot be excluded twice", status == 409, str(bad))
        _, view = c.get("/api/study")
        check("the block is no longer complete and offers no choice yet",
              view["study"]["blocks"][0]["complete"] is False
              and view["study"]["pending"]["block_choice"] == []
              and view["study"]["counts"]["valid"] == 2, str(view["study"]["pending"]))
        status, refused = c.post("/api/study/blocks/choice", {"block": 1, "chosen_session_id": s2["session_id"]})
        check("the block choice is refused until every slot holds a rated valid session",
              status == 409 and refused.get("error") == "block_not_complete", str(refused))
        check("the reopened slot is offered as a second attempt",
              next_slot(c)["slot_id"] == s3["slot_id"] and next_slot(c)["attempt"] == 2, str(next_slot(c)))
        s3b = run_valid_session(fx, c, dict(ANSWERS, felt_fresh=6), check_start=False)

        section("the label-hidden block choice seals the block")
        status, refused = c.post("/api/study/blocks/reveal", {"block": 1})
        check("reveal is still refused before the choice", status == 409
              and refused.get("error") == "block_choice_required")
        status, bad = c.post("/api/study/blocks/choice", {"block": 1, "chosen_session_id": s3["session_id"]})
        check("an excluded session cannot be chosen", status == 400 and bad.get("error") == "invalid_choice")
        status, choice = c.post("/api/study/blocks/choice", {"block": 1, "chosen_session_id": s2["session_id"]})
        check("block choice accepted and seals the block",
              status == 200 and choice["block"]["sealed"] is True
              and choice["block"]["choice"]["blind_code"] == s2["blind_code"], str(choice)[:200])
        status, refused = c.post("/api/study/sessions/exclude", {"session_id": s1["session_id"], "reason": "other"})
        check("no exclusion after the choice is recorded", status == 409 and refused.get("error") == "block_sealed")
        status, refused = c.post("/api/study/sessions/feedback/correct",
                                 {"session_id": s1["session_id"], "answers": ANSWERS, "reason": "late"})
        check("no correction after the choice is recorded", status == 409 and refused.get("error") == "block_sealed")
        status, refused = c.post("/api/study/blocks/choice", {"block": 1, "chosen_session_id": s1["session_id"]})
        check("the choice cannot be submitted twice", status == 409
              and refused.get("error") == "block_choice_submitted")
        status, recorrected = c.post("/api/study/blocks/choice/correct",
                                     {"block": 1, "chosen_session_id": s3b["session_id"], "reason": "on reflection"})
        check("the choice itself can be corrected while still label-hidden",
              status == 200 and recorrected["block"]["choice"]["blind_code"] == s3b["blind_code"]
              and recorrected["block"]["choice"]["corrections"] == 1, str(recorrected)[:200])
        found = leaks_in(c.history[mark:])
        check("none of this named any behavior", not found, "; ".join(found[:4]))

        section("after the reveal nothing in the block can change")
        status, revealed = c.post("/api/study/blocks/reveal", {"block": 1})
        check("block revealed", status == 200 and revealed["block"]["revealed"] is True)
        status, refused = c.post("/api/study/sessions/exclude", {"session_id": s1["session_id"], "reason": "other"})
        check("no exclusion after reveal", status == 409 and refused.get("error") == "session_revealed")
        status, refused = c.post("/api/study/sessions/feedback/correct",
                                 {"session_id": s1["session_id"], "answers": ANSWERS, "reason": "after seeing it"})
        check("no correction after reveal", status == 409 and refused.get("error") == "session_revealed")
        status, refused = c.post("/api/study/blocks/choice/correct",
                                 {"block": 1, "chosen_session_id": s1["session_id"], "reason": "after seeing it"})
        check("no change to the choice after reveal", status == 409
              and refused.get("error") == "session_revealed")

        section("the audit trail records the order and every refused attempt")
        import io
        import zipfile
        import study_export
        _, blob, _headers = c.get("/api/study/export", raw=True)
        report = study_export.verify_package(blob)
        check("the package still verifies", report.ok, "; ".join(l for l in report.lines if "FAIL" in l))
        lines = zipfile.ZipFile(io.BytesIO(blob)).read("study/events.ndjson").decode().splitlines()
        events = [json.loads(line) for line in lines]

        def sequences(kind, block=1):
            return [e["sequence_number"] for e in events if e["event_type"] == kind
                    and (e["event_type"] == "block_choice_submitted" and e["payload"]["block"] == block
                         or e["event_type"] != "block_choice_submitted"
                         and next((s["block"] for s in view["study"]["blocks"][0]["sessions"]
                                   if s["session_id"] == e["session_id"]), None) == block)]
        last_change = max(sequences("session_excluded") + sequences("feedback_submitted")
                          + sequences("feedback_corrected") + sequences("block_choice_corrected")
                          + sequences("block_choice_submitted"))
        first_reveal = min(sequences("algorithm_revealed"))
        check("every exclusion, answer, and choice precedes the reveal", last_change < first_reveal,
              f"last change at {last_change}, first reveal at {first_reveal}")
        check("exclusion of the replaced attempt precedes the block choice",
              max(sequences("session_excluded")) < min(sequences("block_choice_submitted")))
        rejected = [e["payload"]["reason"] for e in events if e["event_type"] == "study_operation_rejected"]
        check("refused late changes are on record",
              rejected.count("session_revealed") == 3 and rejected.count("block_sealed") == 2, str(rejected))
        _, card = c.get("/api/study/scorecard")
        check("the scorecard shows the corrected answer and what it replaced",
              "| 2 (corrected from 4) |" in card["markdown"], card["markdown"][:0])
    finally:
        support.shutdown_fixture_server(fx)


def case_early_reveal_withholds_future_assignments():
    """Revealing one block publishes that block only: not the seed, not the
    schedule, not the assignment of any slot in a still-blinded block."""
    import study_export
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)
        authoritative = fx.state.study.store.meta_get("authoritative")
        seed, schedule = authoritative["seed"], authoritative["schedule"]
        arms = [arm["algorithm"] for arm in authoritative["arms"]]
        extension = None

        def restart():
            nonlocal fx, c
            fx = support.restart_fixture_server(fx)
            c = fx.client

        def finish_block(block, restart_first=False):
            sessions = [run_valid_session(fx, c, check_start=False) for _ in range(3)]
            c.post("/api/study/blocks/choice",
                   {"block": block, "chosen_session_id": sessions[0]["session_id"]})
            if restart_first:
                restart()
            status, revealed = c.post("/api/study/blocks/reveal", {"block": block})
            check(f"block {block} revealed", status == 200 and revealed["block"]["revealed"],
                  f"status={status}")

        def exported():
            """The package as (bytes, blinding summary, design, {file: text})."""
            _, blob, _headers = c.get("/api/study/export", raw=True)
            archive = zipfile.ZipFile(io.BytesIO(blob))
            texts = {name: archive.read(name).decode("utf-8") for name in archive.namelist()}
            design = json.loads(texts["study/design.json"])
            return blob, json.loads(texts["manifest.json"])["blinding"], design, texts

        def links_blinded_slot(document, blinded):
            """True when one object names a still-blinded slot and an arm together."""
            if isinstance(document, dict):
                if document.get("slot_id") in blinded:
                    text = json.dumps(document)
                    return any(arm in text for arm in arms)
                document = list(document.values())
            if isinstance(document, list):
                return any(links_blinded_slot(item, blinded) for item in document)
            return False

        captured = {}

        def withheld(label, blinded_blocks, released=()):
            """No assignment, and no seed, for a block in ``blinded_blocks``.
            ``released`` names the assignment records the package may hold."""
            blob, blinding, design, texts = exported()
            captured[label] = blob
            allowed = {"main": authoritative}
            if extension is not None:
                allowed["extension"] = extension
            held_seeds = [allowed[name]["seed"] for name in allowed if name not in released]
            records = {name: record for name, record in (design["authoritative"] or {}).items()
                       if record is not None}
            blinded = {entry["slot_id"] for entry in schedule if entry["block"] in blinded_blocks}
            documents = [
                json.loads(line)
                for name, text in texts.items() if name.endswith((".json", ".ndjson"))
                for line in (text.splitlines() if name.endswith(".ndjson") else [text])]
            check(f"{label}: the package holds only released assignment records",
                  sorted(records) == sorted(released)
                  and blinding["assignments_included"] is bool(released)
                  and all(records[name] == allowed[name] for name in released),
                  f"records={sorted(records)}")
            scheduled = [entry["block"] for record in records.values()
                         for entry in record["schedule"]]
            check(f"{label}: no released schedule names a still-blinded block",
                  not set(scheduled) & blinded_blocks, str(sorted(set(scheduled) & blinded_blocks)))
            # The seed is matched inside its JSON key, so a seed that happens
            # to be a short number cannot be confused with another value.
            check(f"{label}: the seed of every unreleased schedule appears nowhere in the package",
                  all(f'"seed": {held_seed}' not in text and f'"seed":{held_seed}' not in text
                      for held_seed in held_seeds for text in texts.values()))
            check(f"{label}: no object ties a still-blinded slot to a behavior",
                  not any(links_blinded_slot(document, blinded) for document in documents),
                  f"{len(blinded)} blinded slots")
            _, card = c.get("/api/study/scorecard")
            card_text = json.dumps(card)
            check(f"{label}: the scorecard holds neither the seed nor the schedule",
                  f"{seed}" not in card_text and '"schedule"' not in card_text)
            report = study_export.verify_package(blob)
            deferral = [line for line in report.lines
                        if "withheld while a preregistered block is unrevealed" in line]
            extension_note = [line for line in report.lines
                              if "extension's assignment record is withheld" in line]
            check(f"{label}: the verifier accepts the package and says what it cannot check",
                  report.ok and (bool(deferral) if not released else bool(extension_note)),
                  "; ".join(line for line in report.lines if "FAIL" in line)[:300])

        section("block 1 revealed while five blocks are still blinded")
        finish_block(1)
        _, view = c.get("/api/study")
        check("the study is still in progress, not main-complete",
              view["study"]["status"] == "in_progress"
              and view["study"]["counts"]["revealed"] == 3, view["study"]["status"])
        withheld("after the first reveal", {2, 3, 4, 5, 6})
        restart()
        _, view = c.get("/api/study")
        check("a cold restart keeps the study in progress",
              view["study"]["status"] == "in_progress", view["study"]["status"])
        withheld("after the first reveal and a cold restart", {2, 3, 4, 5, 6})

        section("the main study finishes block by block")
        for block in range(2, 7):
            finish_block(block, restart_first=block % 2 == 0)
            _, view = c.get("/api/study")
            check(f"after block {block}: the status follows the revealed blocks",
                  view["study"]["status"] == ("main_complete" if block == 6 else "in_progress"),
                  view["study"]["status"])
            if block < 6:
                withheld(f"after block {block}", set(range(block + 1, 7)))
        blob, blinding, design, texts = exported()
        check("the manifest names which assignment records are released and which are held",
              blinding["assignments_released"] == ["main"]
              and blinding["assignments_withheld"] == ["extension"], str(blinding))
        check("a fully revealed main study exports its own assignments and nothing more",
              design["authoritative"] == {"main": authoritative, "extension": None}
              and blinding["assignments_included"] is True
              and f"{seed}" in texts["study/design.json"], str(sorted(design["authoritative"])))
        report = study_export.verify_package(blob)
        check("the verifier confirms the main study's balance", report.ok,
              "; ".join(line for line in report.lines if "FAIL" in line))

        section("the extension is withheld until its own blocks are revealed")
        restart()
        status, extended = c.post("/api/study/extend", {})
        check("extension added", status == 200 and extended["study"]["blocks_total"] == 8,
              f"status={status}")
        extension = fx.state.study.store.meta_get("authoritative_extension")
        check("the extension has its own seed, unknown to the main schedule",
              str(extension["seed"]) != str(seed)
              and f"{extension['seed']}" not in json.dumps(authoritative))
        finish_block(7)
        withheld("after the main study and block 7", {8}, released=("main",))
        blob, _blinding, design, texts = exported()
        block7 = blob
        check("block 7 revealed, block 8 blinded: main assignments out, extension held",
              design["authoritative"]["main"] == authoritative
              and design["authoritative"]["extension"] is None
              and str(extension["seed"]) not in "".join(texts.values()),
              str(sorted(design["authoritative"])))
        finish_block(8)
        _, view = c.get("/api/study")
        check("every registered block revealed: the study is complete",
              view["study"]["status"] == "complete", view["study"]["status"])
        blob, _blinding, design, texts = exported()
        check("the complete study exports both assignment records",
              design["authoritative"] == {"main": authoritative, "extension": extension}
              and str(extension["seed"]) in texts["study/design.json"])
        report = study_export.verify_package(blob)
        check("the verifier confirms the balance of all eight blocks", report.ok,
              "; ".join(line for line in report.lines if "FAIL" in line))

        section("a package with every block revealed cannot drop a schedule")
        from study_store import GENESIS_HASH, event_hash

        def rewritten(source, edit_design=None, edit_events=None, edit_manifest=None):
            """Change only what no hash covers (the design file), or the chain
            itself with the chain rebuilt, then reseal the package."""
            files = {name: data for name, data in zip(
                (n for n in zipfile.ZipFile(io.BytesIO(source)).namelist()),
                (zipfile.ZipFile(io.BytesIO(source)).read(n)
                 for n in zipfile.ZipFile(io.BytesIO(source)).namelist()))}
            if edit_design is not None:
                design = json.loads(files["study/design.json"])
                edit_design(design)
                files["study/design.json"] = json.dumps(design).encode("utf-8")
            if edit_events is not None:
                events = [json.loads(line) for line in
                          files["study/events.ndjson"].decode().splitlines()]
                events = edit_events(events)
                manifest = json.loads(files["manifest.json"])
                prev = GENESIS_HASH
                for event in events:
                    event["payload"] = json.loads(event["payload_text"])
                    event["prev_hash"] = prev
                    prev = event_hash(
                        event["sequence_number"], event["event_id"], event["occurred_at_utc"],
                        event["monotonic_time_ms"], event["app_run_id"], event["session_id"],
                        event["event_type"], event["event_version"], event["payload_text"], prev)
                    event["event_hash"] = prev
                manifest["chain"]["head_hash"] = prev
                files["manifest.json"] = json.dumps(manifest).encode("utf-8")
                files["study/events.ndjson"] = study_export._ndjson(events)
            if edit_manifest is not None:
                changed = json.loads(files["manifest.json"])
                edit_manifest(changed)
                files["manifest.json"] = json.dumps(changed).encode("utf-8")
            manifest = json.loads(files["manifest.json"])
            digests = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()
                       if name not in ("manifest.json", "checksums.sha256")}
            for component in manifest["components"]:
                component["sha256"] = digests[component["path"]]
            files["manifest.json"] = json.dumps(manifest).encode("utf-8")
            files["checksums.sha256"] = "".join(
                f"{digest}  {name}\n" for name, digest in sorted(digests.items())).encode("utf-8")
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w") as archive:
                for name, data in files.items():
                    archive.writestr(name, data)
            return out.getvalue()

        def fails(source, needle):
            report = study_export.verify_package(source)
            failed = [line for line in report.lines if "FAIL" in line]
            return (not report.ok and any(needle in line for line in failed)
                    and not any("not compared" in line for line in report.lines),
                    "; ".join(line for line in report.lines
                              if "FAIL" in line or "not compared" in line)[:300])

        check("the extension schedule cannot be dropped from a complete package",
              *fails(rewritten(blob, lambda d: d["authoritative"].__setitem__("extension", None)),
                     "revealed behaviors match"))
        check("the main schedule cannot be dropped from a complete package",
              *fails(rewritten(blob, lambda d: d["authoritative"].__setitem__("main", None)),
                     "revealed behaviors match"))
        def cleared(source, drop=("main", "extension")):
            """The named assignment records removed, and the manifest flag
            cleared with them."""
            return rewritten(
                source, lambda d: d["authoritative"].update({name: None for name in drop}),
                edit_manifest=lambda m: m["blinding"].__setitem__("assignments_included", False))

        check("a complete package cannot drop every schedule and clear the flag with it",
              *fails(cleared(blob), "may be withheld"))
        check("the seven-block package cannot drop the main schedule, though block 8 is still "
              "unrevealed and excuses the extension",
              *fails(cleared(block7, drop=("main",)), "may be withheld"))
        early_report = study_export.verify_package(captured["after the first reveal"])
        check("a package with one revealed block may still hold no assignment record",
              early_report.ok and any("withheld while a preregistered block is unrevealed" in line
                                      for line in early_report.lines),
              "; ".join(line for line in early_report.lines if "FAIL" in line))
        check("the flag and the design file may not disagree",
              *fails(rewritten(blob, edit_manifest=lambda m: m["blinding"].__setitem__(
                  "assignments_included", False)), "flag matches the design file"))
        for payload, label in (({"first_block": 7}, "a missing last block"),
                               ({"first_block": "seven", "last_block": 8}, "a word for a number"),
                               ({"first_block": 7, "last_block": 6}, "an empty range"),
                               ({"first_block": 1, "last_block": 8}, "a range over the main study")):
            source = rewritten(block7, edit_events=lambda events, p=payload: [
                dict(e, payload_text=json.dumps(p)) if e["event_type"] == "study_extended" else e
                for e in events])
            report = study_export.verify_package(source)
            check(f"an extension record with {label} is reported, not raised and not accepted",
                  not report.ok and any("extension record" in line and "FAIL" in line
                                        for line in report.lines),
                  "; ".join(line for line in report.lines
                            if "FAIL" in line or "extension" in line or "not compared" in line)[:400])
    finally:
        support.shutdown_fixture_server(fx)


def case_schedule_balance_and_randomization():
    import study_protocol as protocol

    balanced = True
    six_each = True
    first_block_orders: dict[tuple, int] = {}
    position_spread: dict[tuple[str, int], int] = {}
    for seed in range(1, 301):
        schedule = protocol.generate_schedule(seed)
        blocks: dict[int, list[str]] = {}
        per_arm: dict[str, int] = {}
        for entry in schedule:
            blocks.setdefault(entry["block"], []).append(entry["algorithm"])
            position_spread[(entry["algorithm"], entry["position"])] = position_spread.get(
                (entry["algorithm"], entry["position"]), 0) + 1
            per_arm[entry["algorithm"]] = per_arm.get(entry["algorithm"], 0) + 1
        balanced &= len(blocks) == 6 and len(schedule) == 18 and all(
            sorted(arms) == sorted(protocol.ARMS) for arms in blocks.values())
        six_each &= sorted(per_arm.values()) == [6, 6, 6]
        first_block_orders[tuple(blocks[1])] = first_block_orders.get(tuple(blocks[1]), 0) + 1
    check("every seed yields 18 sessions in six blocks that each contain each behavior exactly once",
          balanced)
    check("every seed gives each behavior exactly six sessions", six_each)
    check("all six within-block orders occur, so the order is randomized rather than fixed",
          len(first_block_orders) == 6 and min(first_block_orders.values()) >= 20,
          str(sorted(first_block_orders.values())))
    check("each behavior appears in every block position across seeds",
          min(position_spread.values()) >= 20, str(sorted(position_spread.values())))
    check("the schedule is a pure function of its seed",
          protocol.generate_schedule(7) == protocol.generate_schedule(7)
          and protocol.generate_schedule(7) != protocol.generate_schedule(8))
    extension = protocol.generate_schedule(99, first_block=7, blocks=protocol.EXTENSION_BLOCKS)
    check("the extension is two further balanced blocks",
          {e["block"] for e in extension} == {7, 8}
          and all(sorted(e["algorithm"] for e in extension if e["block"] == b) == sorted(protocol.ARMS)
                  for b in (7, 8)))


def case_full_study_persistence_and_extension():
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)
        _, view = c.get("/api/study")
        study_id = view["study"]["study_id"]
        schedule_before = fx.state.study.store.meta_get("authoritative")
        status, refused = c.post("/api/study/extend", {})
        check("the extension is refused before the main study is complete",
              status == 409 and refused.get("error") == "main_study_incomplete", str(refused))

        def complete_block(block, restart_before_reveal):
            sessions = [run_valid_session(fx, c, check_start=False) for _ in range(3)]
            c.post("/api/study/blocks/choice", {"block": block, "chosen_session_id": sessions[0]["session_id"]})
            if restart_before_reveal:
                restart()
            status, revealed = c.post("/api/study/blocks/reveal", {"block": block})
            check(f"block {block} revealed", status == 200 and revealed["block"]["revealed"],
                  f"status={status}")
            return revealed["block"]

        def restart():
            nonlocal fx, c
            fx = support.restart_fixture_server(fx)
            c = fx.client

        section("six main blocks, with a restart between every block")
        arms_per_block = []
        for block in range(1, 7):
            revealed_block = complete_block(block, restart_before_reveal=block < 6)
            arms = sorted(s["algorithm"] for s in revealed_block["sessions"])
            arms_per_block.append(arms)
            check(f"block {block} used each behavior exactly once",
                  arms == sorted(["candidate_b", "weights_only", "fresh_uniform"]), str(arms))
            _, view = c.get("/api/study")
            check(f"after block {block}: {3 * block} rated valid sessions, study id unchanged",
                  view["study"]["counts"]["valid"] == 3 * block
                  and view["study"]["study_id"] == study_id, str(view["study"]["counts"]))
        per_arm: dict[str, int] = {}
        for arms in arms_per_block:
            for arm in arms:
                per_arm[arm] = per_arm.get(arm, 0) + 1
        check("18 valid sessions, six per behavior", per_arm == {
            "candidate_b": 6, "weights_only": 6, "fresh_uniform": 6}, str(per_arm))
        check("the preregistered schedule is byte-identical after six restarts",
              fx.state.study.store.meta_get("authoritative") == schedule_before)

        section("a fully revealed study exports its assignments")
        import study_export
        _, blob, _headers = c.get("/api/study/export", raw=True)
        manifest = json.loads(zipfile.ZipFile(io.BytesIO(blob)).read("manifest.json"))
        check("assignments are included once everything is revealed",
              manifest["blinding"]["assignments_included"] is True
              and manifest["blinding"]["withheld_sessions"] == 0, str(manifest["blinding"]))
        report = study_export.verify_package(blob)
        check("the verifier confirms balance and that reveals match the assignment", report.ok,
              "; ".join(l for l in report.lines if "FAIL" in l))
        _, view = c.get("/api/study")
        check("main study complete, extension offered",
              view["study"]["status"] == "main_complete" and view["study"]["extension_available"] is True,
              view["study"]["status"])

        section("the preregistered extension: two more blocks, two more sessions per behavior")
        restart()
        status, extended = c.post("/api/study/extend", {})
        check("extension added", status == 200 and extended["study"]["blocks_total"] == 8, f"status={status}")
        for block in (7, 8):
            complete_block(block, restart_before_reveal=False)
        status, refused = c.post("/api/study/extend", {})
        check("the extension cannot be added twice", status == 409 and refused.get("error") == "already_extended")
        _, view = c.get("/api/study")
        final = [s for b in view["study"]["blocks"] for s in b["sessions"]]
        per_arm = {}
        for s in final:
            per_arm[s["algorithm"]] = per_arm.get(s["algorithm"], 0) + 1
        check("24 valid sessions, eight per behavior, study complete",
              per_arm == {"candidate_b": 8, "weights_only": 8, "fresh_uniform": 8}
              and view["study"]["status"] == "complete", str(per_arm))
        _, blob, _headers = c.get("/api/study/export", raw=True)
        report = study_export.verify_package(blob)
        check("the final package verifies, extension included", report.ok,
              "; ".join(l for l in report.lines if "FAIL" in l))
        status, refused = c.post("/api/study/sessions/start", {"context": "x", "output": "headphones"})
        check("no further session can start", status == 409 and refused.get("error") == "study_complete")
    finally:
        support.shutdown_fixture_server(fx)


def package_of(c):
    """Export via HTTP and return (manifest, study events, {session_id: usage rows})."""
    _, blob, _headers = c.get("/api/study/export", raw=True)
    archive = zipfile.ZipFile(io.BytesIO(blob))
    manifest = json.loads(archive.read("manifest.json"))
    events = [json.loads(line) for line in archive.read("study/events.ndjson").decode().splitlines()]
    usage = {
        entry["session_id"]: [json.loads(line) for line in
                              archive.read(entry["event_file"]).decode().splitlines()]
        for entry in manifest["sessions"]
    }
    return blob, manifest, events, usage


# ---------------------------------------------------------------------------
# Slice 3c: linkage, restart recovery, and evidence-integrity failures
# ---------------------------------------------------------------------------

def case_session_playback_linkage():
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)
        started = start_session(c)
        sid = started["session_id"]
        fully_listened: list[str] = []  # the test's own tally of distinct tracks

        def listen():
            _, now = c.get("/api/queue")
            fully_listened.append(now["now_playing"]["track_id"])
            qualifying_listen(c, 200.0)

        _, queue = c.get("/api/queue")
        shuffles = [queue["now_playing"]["session_id"]]
        listen()

        section("an early reshuffle stays inside the session with the same behavior")
        status, shuffled = c.post("/api/shuffle", {})
        _, queue = c.get("/api/queue")
        shuffles.append(queue["now_playing"]["session_id"])
        check("a shuffle inside the session is logged as part of it",
              status == 200 and shuffled.get("scored_session_id") == sid
              and shuffled.get("blind_code") == started["blind_code"],
              f"status={status} {str(shuffled)[:120]}")
        check("it creates a new queue that still shows only the blind code",
              shuffles[1] != shuffles[0] and queue["now_playing"]["active_algorithm"] == started["blind_code"])
        listen()

        section("queue edits and manual selections are part of the session")
        brief_skip(c)  # leave the current track after 8 seconds, unheard
        next_track(c)
        heard_again = queue["queue"][0]["track_id"]  # an entry now behind the position
        c.post("/api/queue/play_next", {"track_id": heard_again})
        c.post("/api/queue/goto", {"index": 4})
        support.start_encounter(c)
        support.checkpoint(c, 12.0)
        status, shuffled = c.post("/api/shuffle", {})  # playback still open on the old queue
        _, queue = c.get("/api/queue")
        shuffles.append(queue["now_playing"]["session_id"])
        check("a third queue is generated for the session", status == 200 and len(set(shuffles)) == 3)
        for _ in range(12):
            listen()
        ended = end_session(c)
        distinct = len(set(fully_listened))
        check("the harness counts exactly the distinct tracks the test fully listened to",
              ended["validity"]["qualifying_listened"] == distinct and distinct >= 10,
              f"harness={ended['validity']['qualifying_listened']} test tally={distinct}")
        check("the session is valid after two early reshuffles",
              ended["status"] == "awaiting_feedback" and ended["validity"]["reshuffles"] == 2
              and ended["validity"]["queue_edits"] == 1 and ended["validity"]["manual_selections"] == 1,
              str({k: ended["validity"].get(k) for k in ("reshuffles", "queue_edits", "manual_selections")}))
        check("no playback attempt was left open",
              ended["validity"]["unterminated_encounters"] == 0
              and ended["validity"]["end_reasons"].get("queue_replacement", 0) == 1,
              str(ended["validity"]["end_reasons"]))

        section("playback after the session ends is not part of it")
        support.qualifying_listen(c, 200.0)
        _, view = c.get("/api/journal/events")
        post = [e for e in view["events"] if e["event_type"] == "playback_started"][-1]
        check("a playback attempt started after the end carries no scored session",
              post["scored_session_id"] is None, str(post["scored_session_id"]))

        rate(c, ended)
        run_valid_session(fx, c, check_start=False)
        run_valid_session(fx, c, check_start=False)
        _, view = c.get("/api/study")
        c.post("/api/study/blocks/choice", {"block": 1, "chosen_session_id": view["study"]["blocks"][0]["sessions"][1]["session_id"]})
        _, revealed = c.post("/api/study/blocks/reveal", {"block": 1})
        behavior = next(s["algorithm"] for s in revealed["block"]["sessions"] if s["session_id"] == sid)

        section("every applicable journal event is linked to both sessions")
        blob, manifest, events, usage = package_of(c)
        rows = usage[sid]
        playback = [r for r in rows if r["event_type"] in (
            "playback_started", "playback_checkpoint", "playback_state", "playback_transition", "playback_ended")]
        check("the session's journal window is exported", len(rows) > 60, f"{len(rows)} events")
        check("every exported journal event names the scored session",
              all(r["scored_session_id"] == sid for r in rows))
        check("every playback event also names a shuffle session of this session and a queue revision",
              playback and all(r["shuffle_session_id"] in shuffles and r["queue_revision"] is not None
                               for r in playback), f"{len(playback)} playback events")
        check("each queue's own events name that queue",
              all(r["shuffle_session_id"] in shuffles for r in rows if r["shuffle_session_id"]))
        generations = [r["payload"] for r in rows if r["event_type"] == "queue_generated"]
        check("all three queues were generated with the behavior the reveal later names",
              len(generations) == 3 and all(g["algorithm"] == behavior for g in generations)
              and all(g["blind_code"] == started["blind_code"] for g in generations),
              str([g.get("algorithm") for g in generations]))
        check("every journal event of the session has a chain anchor",
              sum(1 for e in events if e["event_type"] == "usage_event_anchored" and e["session_id"] == sid)
              >= len(rows), "")
        import study_export
        report = study_export.verify_package(blob)
        check("the package verifies", report.ok, "; ".join(l for l in report.lines if "FAIL" in l))
    finally:
        support.shutdown_fixture_server(fx)


def case_restart_recovery():
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)

        section("restart in the middle of a session")
        started = start_session(c)
        sid = started["session_id"]
        _, queue = c.get("/api/queue")
        shuffle_id = queue["now_playing"]["session_id"]
        order = [entry["track_id"] for entry in queue["queue"]]
        for _ in range(4):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        fx.clock.advance(1200)  # the app is down for twenty minutes
        fx = support.restart_fixture_server(fx)
        c = fx.client
        _, view = c.get("/api/study")
        active = view["study"]["active"]
        check("the same session is still active", active is not None
              and active["session_id"] == sid and active["status"] == "active"
              and active["blind_code"] == started["blind_code"])
        check("the qualifying listens heard before the restart are preserved",
              active["validity"]["qualifying_listened"] == 4, str(active["validity"]["qualifying_listened"]))
        check("the session still runs on its original clock",
              active["validity"]["duration_seconds"] == 2000.0, str(active["validity"]["duration_seconds"]))
        check("the restart is recorded and must be decided on",
              active["restarts"] == 1 and active["needs_decision"] is True)
        _, queue = c.get("/api/queue")
        check("the stable queue survived the restart, in order",
              queue["now_playing"]["session_id"] == shuffle_id
              and [entry["track_id"] for entry in queue["queue"]] == order)
        check("it still shows only the blind code",
              queue["now_playing"]["active_algorithm"] == started["blind_code"])
        resumed = [e["payload"] for e in fx.state.study.store.events() if e["event_type"] == "session_resumed"]
        # Last event at 600 s (fourth listen), then that listen's 200 s and 1200 s of downtime.
        check("the downtime is on record", len(resumed) == 1 and resumed[0]["gap_seconds"] == 1400.0
              and resumed[0]["recovery_shuffle"] is False, str(resumed))

        for _ in range(6):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        ended = end_session(c)
        check("listening continues to add to the same session",
              ended["validity"]["qualifying_listened"] == 10
              and ended["status"] == "awaiting_feedback", str(ended["validity"]["qualifying_listened"]))
        status, refused = c.post("/api/study/sessions/feedback", {"session_id": sid, "answers": ANSWERS})
        check("the restart must be decided on before rating",
              status == 409 and refused.get("error") == "interruption_decision_required")
        c.post("/api/study/sessions/keep", {"session_id": sid, "note": "restarted the app on purpose"})
        rated = rate(c, ended)
        blob, _manifest, _events, usage = package_of(c)
        runs = {r["app_run_id"] for r in usage[sid]}
        linked_after = [r for r in usage[sid] if r["app_run_id"] == fx.state.journal.app_run_id]
        check("journal events from both app runs are linked to the one session",
              len(runs) == 2 and linked_after and all(r["scored_session_id"] == sid for r in linked_after),
              f"{len(runs)} app runs, {len(linked_after)} events after the restart")
        import study_export
        report = study_export.verify_package(blob)
        check("the package of a session that spanned a restart verifies", report.ok,
              "; ".join(l for l in report.lines if "FAIL" in l))

        section("restart when the queue cache was lost")
        second = start_session(c)
        for _ in range(2):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)

        def drop_queue_cache(data_dir):
            path = os.path.join(data_dir, "app_state.json")
            state = json.load(open(path, encoding="utf-8"))
            state["active_session"] = None
            json.dump(state, open(path, "w", encoding="utf-8"))

        _, queue = c.get("/api/queue")
        old_shuffle = queue["now_playing"]["session_id"]
        fx = support.restart_fixture_server(fx, before_boot=drop_queue_cache)
        c = fx.client
        _, view = c.get("/api/study")
        _, queue = c.get("/api/queue")
        check("the session survives even though its queue did not",
              view["study"]["active"]["session_id"] == second["session_id"]
              and queue["now_playing"]["session_id"] != old_shuffle
              and queue["now_playing"]["active_algorithm"] == second["blind_code"])
        recovered = [e["payload"] for e in fx.state.study.store.events()
                     if e["event_type"] == "session_resumed"][-1]
        check("the recovery is recorded as such", recovered["recovery_shuffle"] is True, str(recovered))
        # A recovered queue depends on the session's assigned behavior, which
        # follows the randomized schedule, and may offer tracks this session
        # already qualified. Listen until ten distinct ones are heard.
        listens = 0
        while listens < 40 and c.get("/api/study")[1]["study"]["active"]["validity"][
                "qualifying_listened"] < 10:
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
            listens += 1
        check("ten distinct qualifying tracks are heard after the recovery", listens < 40,
              f"listens={listens}")
        ended = end_session(c)
        status, kept = c.post("/api/study/sessions/keep", {"session_id": second["session_id"]})
        check("the restarted session is kept", status == 200, f"status={status} {kept}")
        rate(c, ended)
        run_valid_session(fx, c, check_start=False)
        _, view = c.get("/api/study")
        sessions = view["study"]["blocks"][0]["sessions"]
        check("the block holds three rated valid sessions",
              [s["status"] for s in sessions] == ["complete"] * 3,
              str([(s["blind_code"], s["status"]) for s in sessions]))
        status, chosen = c.post("/api/study/blocks/choice",
                                {"block": 1, "chosen_session_id": sessions[2]["session_id"]})
        check("the block choice is accepted", status == 200, f"status={status} {chosen}")
        status, revealed = c.post("/api/study/blocks/reveal", {"block": 1})
        check("the block is revealed", status == 200 and revealed["block"]["revealed"],
              f"status={status} {revealed}")
        _, _m, _e, usage = package_of(c)
        generations = [r["payload"]["algorithm"] for r in usage[second["session_id"]]
                       if r["event_type"] == "queue_generated"]
        check("the recovered queue was generated with the session's assigned behavior",
              len(generations) == 2 and generations[0] == generations[1], str(generations))

        section("restart with nothing active records nothing")
        count = fx.state.study.store.event_count()
        fx = support.restart_fixture_server(fx)
        c = fx.client
        _, view = c.get("/api/study")
        check("no active session after restart", view["study"]["active"] is None)
        check("no spurious resume event", fx.state.study.store.event_count() == count)
        check("completed ratings and reveals survived the restart",
              view["study"]["counts"]["valid"] == 3 and view["study"]["counts"]["revealed"] == 3
              and view["study"]["blocks"][0]["sessions"][0]["feedback"]["answers"] == ANSWERS,
              str(view["study"]["counts"]))
    finally:
        support.shutdown_fixture_server(fx)


def case_integrity_failures():
    import sqlite3
    import study_export
    import shuffle as shuffle_module

    # --- A failed required journal write -----------------------------------
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)
        failed = start_session(c)
        real_connection = fx.state.journal._conn

        class FlakyConnection:
            """Wraps the journal's database connection and fails one write."""

            armed = True

            def execute(self, sql, *args):
                if (self.armed and sql.startswith("INSERT INTO events") and args
                        and args[0][2] == "playback_checkpoint"):
                    self.armed = False
                    raise sqlite3.OperationalError("disk I/O error")
                return real_connection.execute(sql, *args)

            def __getattr__(self, name):
                return getattr(real_connection, name)

        fx.state.journal._conn = FlakyConnection()
        support.start_encounter(c)
        try:
            status, body = c.post("/api/encounter/checkpoint", {"position": 30.0, "playing": True})
        finally:
            fx.state.journal._conn = real_connection
        check("a failed journal write is answered with an error, not a dropped connection",
              status == 500 and body.get("error") == "internal_error", f"status={status} {body}")
        check("playback carries on after the failed write",
              c.post("/api/encounter/checkpoint", {"position": 60.0, "playing": True})[0] == 200)
        for _ in range(10):
            qualifying_listen(c, 200.0)
        ended = end_session(c)
        check("the session is marked unscorable",
              ended["status"] == "unscorable"
              and "required_write_failed" in ended["validity"]["integrity_problems"],
              str(ended["validity"]["integrity_problems"]))
        status, refused = c.post("/api/study/sessions/exclude", {"session_id": failed["session_id"], "reason": "other"})
        check("an unscorable session cannot be excluded into a different state",
              status == 409 and refused.get("error") == "not_excludable", str(refused))
        check("its slot is offered again",
              next_slot(c)["slot_id"] == failed["slot_id"] and next_slot(c)["attempt"] == 2, str(next_slot(c)))
        _, card = c.get("/api/study/scorecard")
        check("the scorecard reports the failed write",
              "Failed journal writes: 1" in card["markdown"] and "required_write_failed" in card["markdown"])
    finally:
        support.shutdown_fixture_server(fx)

    # --- A clock anomaly ---------------------------------------------------
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)
        start_session(c)
        fx.clock.advance_wall(2700)
        fx.clock.advance_mono(600)
        ended = end_session(c)
        check("a duration the app's own clock cannot confirm is not accepted",
              ended["status"] == "unscorable" and "clock_anomaly" in ended["validity"]["integrity_problems"]
              and ended["validity"]["clock_check"] == "anomaly",
              str({k: ended["validity"].get(k) for k in ("status", "clock_check", "integrity_problems")}))
        check("the unscorable session is replaced", next_slot(c)["attempt"] == 2)
        start_session(c)
        for _ in range(10):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        fx.clock.advance_wall(700)  # the wall clock runs on; the app's own clock does not
        ended = end_session(c)
        check("the qualifying-listen clause does not depend on the clock",
              ended["status"] == "awaiting_feedback" and ended["validity"]["meets_listens"] is True
              and ended["validity"]["clock_check"] == "anomaly", str(ended["status"]))
    finally:
        support.shutdown_fixture_server(fx)

    # --- A preregistered behavior changed version --------------------------
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)
        schedule = fx.state.study.store.meta_get("authoritative")["schedule"]
        changed = schedule[0]["algorithm"]
        saved_version = shuffle_module.ALGORITHMS[changed]["version"]
        shuffle_module.ALGORITHMS[changed]["version"] = saved_version + "-retuned"
        try:
            mark = len(c.history)
            status, refused = c.post("/api/study/sessions/start", {"context": "x", "output": "headphones"})
        finally:
            shuffle_module.ALGORITHMS[changed]["version"] = saved_version
        check("a session cannot start on a behavior that changed since preregistration",
              status == 409 and refused.get("error") == "preregistered_version_changed", str(refused))
        found = leaks_in(c.history[mark:])
        check("the refusal names no behavior", not found, "; ".join(found[:4]))
        check("no session was recorded", c.get("/api/study")[1]["study"]["active"] is None)
        status, started = c.post("/api/study/sessions/start", {"context": "x", "output": "headphones"})
        check("the session starts once the preregistered version is back",
              status == 200 and started["session"]["status"] == "active")
    finally:
        support.shutdown_fixture_server(fx)

    # --- Tampering with the study store ------------------------------------
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)
        rated = run_valid_session(fx, c, check_start=False)
        run_valid_session(fx, c, check_start=False)
        tmp = fx.data_dir
        support.shutdown_fixture_server(fx, remove=False)
        con = sqlite3.connect(os.path.join(tmp, "scored_study.db"))
        for trigger in ("study_events_no_update", "study_events_no_delete"):
            con.execute(f"DROP TRIGGER {trigger}")
        con.execute("UPDATE study_events SET payload = ? WHERE event_type = 'feedback_submitted'",
                    (json.dumps({"answers": dict(ANSWERS, overall_enjoyment=7), "protocol_version": 1},
                                sort_keys=True),))
        con.commit()
        con.close()
        fx = support.boot_fixture_server(data_dir=tmp)
        c = fx.client
        _, view = c.get("/api/study")
        tampered = next(s for s in view["study"]["blocks"][0]["sessions"] if s["number"] == rated["number"])
        check("an edited rating is detected and the session becomes unscorable",
              tampered["status"] == "unscorable"
              and "study_chain_broken" in tampered["validity"]["integrity_problems"],
              str(tampered["status"]))
        check("the study refuses further changes", view["readonly_reason"] == "evidence_chain_broken")
        status, refused = c.post("/api/study/sessions/start", {"context": "x", "output": "headphones"})
        check("no new session can be added on top of broken evidence",
              status == 409 and refused.get("error") == "evidence_chain_broken", str(refused))
        _, card = c.get("/api/study/scorecard")
        check("the scorecard says the chain is broken", "BROKEN" in card["markdown"])
        blob, _m, _e, _u = package_of(c)
        report = study_export.verify_package(blob)
        check("the verifier rejects the tampered package", not report.ok
              and any("chain" in line and "FAIL" in line for line in report.lines),
              "; ".join(l for l in report.lines if "FAIL" in l))
    finally:
        support.shutdown_fixture_server(fx, remove=True)

    # --- Tampering with the usage journal ----------------------------------
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        setup_study(c)
        run_valid_session(fx, c, check_start=False)
        tmp = fx.data_dir
        support.shutdown_fixture_server(fx, remove=False)
        con = sqlite3.connect(os.path.join(tmp, "usage_journal.db"))
        con.execute("UPDATE events SET payload = ? WHERE event_type = 'playback_checkpoint' "
                    "AND scored_session_id IS NOT NULL AND sequence_number = "
                    "(SELECT MIN(sequence_number) FROM events WHERE event_type = 'playback_checkpoint' "
                    "AND scored_session_id IS NOT NULL)",
                    (json.dumps({"position": 9999.0, "countable_seconds": 9999.0}),))
        con.commit()
        con.close()
        fx = support.boot_fixture_server(data_dir=tmp)
        c = fx.client
        blob, _m, _e, _u = package_of(c)
        report = study_export.verify_package(blob)
        check("the verifier rejects a package whose journal evidence was edited",
              not report.ok and any("chain anchor" in line and "FAIL" in line for line in report.lines),
              "; ".join(l for l in report.lines if "FAIL" in l))
    finally:
        support.shutdown_fixture_server(fx, remove=True)


def case_synthetic_marking_and_live_guards():
    import study as study_module

    section("an isolated instance is synthetic by construction")
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        _, view = c.get("/api/study")
        check("a temp data dir is classified synthetic with a test origin",
              view["evidence_class"] == "synthetic" and view["origin"] == "test", str(view)[:120])
        setup_study(c)
        run_valid_session(fx, c, check_start=False)
        blob, manifest, _events, _usage = package_of(c)
        check("the export manifest is stamped synthetic",
              manifest["evidence_class"] == "synthetic" and manifest["origin"] == "test"
              and "SYNTHETIC" in manifest["statement"], manifest["statement"])
        _, card = c.get("/api/study/scorecard")
        check("the scorecard leads with a synthetic warning",
              card["markdown"].splitlines()[2].startswith("> **SYNTHETIC EVIDENCE.**"))
        design = json.loads(zipfile.ZipFile(io.BytesIO(blob)).read("study/design.json"))
        check("the study record itself carries the evidence class",
              design["study"]["evidence_class"] == "synthetic" and design["study"]["origin"] == "test")
        mark = len(c.history)
        tmp = fx.data_dir
        support.shutdown_fixture_server(fx, remove=False)
        fx = support.boot_fixture_server(data_dir=tmp, evidence_class="genuine")
        c = fx.client
        _, view = c.get("/api/study")
        check("a synthetic store can never be reopened as genuine",
              view["readonly_reason"] == "store_is_synthetic"
              and view["evidence_class"] == "synthetic",
              f"reason={view['readonly_reason']} class={view['evidence_class']}")
        status, refused = c.post("/api/study/sessions/start", {"context": "x", "output": "headphones"})
        check("it refuses to record a genuine session", status == 409
              and refused.get("error") == "store_is_synthetic", str(refused))
        _, card = c.get("/api/study/scorecard")
        check("its evidence is still reported as synthetic, whatever the process asks for",
              "**SYNTHETIC EVIDENCE.**" in card["markdown"])
    finally:
        support.shutdown_fixture_server(fx, remove=True)

    section("a genuine store cannot be written by a practice instance")
    tmp = tempfile.mkdtemp(prefix="shuffle_study_genuine_")
    try:
        tracks = support.fixture_tracks()
        st = support.make_state(tmp, tracks=tracks, evidence_class="genuine")
        st.start()
        pool = st.create_pool("P", list(st.tracks.keys()))
        st.study.preregister(pool.pool_id)
        st.close()
        st = support.make_state(tmp, tracks=tracks, evidence_class="synthetic")
        view_local = st.study.public_view()
        check("a genuine store opened by a synthetic process is read-only",
              view_local["readonly_reason"] == "store_is_genuine", str(view_local["readonly_reason"]))
        st.close()
        st = support.make_state(tmp, tracks=tracks, evidence_class="genuine")
        check("it reopens normally for a genuine process",
              st.study.public_view()["readonly_reason"] is None)
        st.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    section("evidence class defaults and hard guards")
    check("only the live data directory defaults to genuine",
          study_module.resolve_evidence_class(study_module.LIVE_DATA_DIR) == "genuine"
          and study_module.resolve_evidence_class(tempfile.mkdtemp(prefix="shuffle_probe_")) == "synthetic"
          and study_module.resolve_evidence_class(tempfile.mkdtemp(prefix="shuffle_probe_"), "genuine") == "genuine")
    before = live_data_fingerprint()
    try:
        support.make_state(support.LIVE_DATA_DIR)
        opened = True
    except RuntimeError:
        opened = False
    check("a test process cannot open the live data directory at all", opened is False)
    check("the refused attempt left the live directory untouched", live_data_fingerprint() == before)
    probe = support.boot_fixture_server()
    try:
        port = int(probe.client.base.rsplit(":", 1)[1])
        check("an isolated server binds an ephemeral port, never the live one",
              port != support.LIVE_PORT and port >= 49152, f"port={port}")
        check("its data dir is a temp dir, not the live one",
              os.path.realpath(probe.data_dir) != os.path.realpath(support.LIVE_DATA_DIR))
    finally:
        support.shutdown_fixture_server(probe)
    import test_harness
    check("the shared test harness never hands out the live port",
          all(test_harness.pick_free_port(port) != support.LIVE_PORT for port in (8765, 8766, 8770)))


CASES = [
    ("one complete session and export", case_one_complete_session_and_export),
    ("no disclosure before reveal", case_no_disclosure_before_reveal),
    ("validity boundaries", case_validity_boundaries),
    ("interruptions", case_interruptions),
    ("exclusions, corrections, and reveal ordering", case_exclusions_corrections_and_reveal_ordering),
    ("early reveal withholds future assignments", case_early_reveal_withholds_future_assignments),
    ("schedule balance and randomization", case_schedule_balance_and_randomization),
    ("full study persistence and extension", case_full_study_persistence_and_extension),
    ("session and playback linkage", case_session_playback_linkage),
    ("restart recovery", case_restart_recovery),
    ("integrity failures", case_integrity_failures),
    ("synthetic marking and live guards", case_synthetic_marking_and_live_guards),
]


def main() -> int:
    live_before = live_data_fingerprint()
    section("Live data before the suite")
    for name, (digest, size, mtime) in live_before.items():
        print(f"  {name}: sha256={digest[:16]}… size={size} mtime_ns={mtime}")

    support.run_cases(CASES)

    section("Live data after the suite")
    live_after = live_data_fingerprint()
    check("live data dir holds the same files", sorted(live_before) == sorted(live_after),
          f"before={sorted(live_before)} after={sorted(live_after)}")
    for name, before in live_before.items():
        after = live_after.get(name)
        check(f"live {name} is byte-for-byte unchanged", before == after,
              f"before={before} after={after}")
    return support.summary("study_harness_test")


if __name__ == "__main__":
    sys.exit(main())
