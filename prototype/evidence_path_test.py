"""Scored-session evidence path: repeated-track replay and fail-closed integrity.

Covers the SPEC-3 and SPEC-4 repair inside ticket 16. Every case drives the real
player API (encounter start/checkpoint/end, queue moves) of an isolated server on
a disposable data directory with the fixture library, then reads what was
actually stored (usage journal, study store) and exported (package). No check
stops at an ``agrees`` flag: transition identities and counts are compared.

Run from an isolated source copy: this file does not hash or read live data.
"""

from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import math
import os
import random
import sqlite3
import subprocess
import sys
import zipfile

import study_test_support as support  # marks the test process and adds app/ to the path
import study_export
import study_harness_test as harness
import study_replay
from journal import row_hash
from listening import (
    EXPOSURE_TOLERANCE_SECONDS, Encounter, LibraryListening, apply_checkpoint,
    end_encounter as live_end,
)
from study_store import GENESIS_HASH, event_hash
from study_test_support import (
    checkpoint, end_encounter, next_track, qualifying_listen,
    section, shutdown_fixture_server, start_encounter,
)

EVIDENCE_DIR = os.environ.get("MUSIC_SHUFFLE_EVIDENCE_DIR")

# Integrity problem names this file asserts on (stable categories).
UNANCHORED = "usage_event_unanchored"
HASH_MISMATCH = "anchor_hash_mismatch"
BASELINE_MISSING = "track_baseline_missing"
BASELINE_LATE = "track_baseline_late"
REPLAY_MISMATCH = "replay_mismatch"
POLICY_UNSUPPORTED = "numeric_policy_unsupported"

COLD_WORKER = r'''
import json, os, pathlib, sys
base = pathlib.Path(sys.argv[1]).resolve()
sys.path[:0] = [sys.argv[2], sys.argv[3]]
os.environ["MUSIC_SHUFFLE_TEST_PROCESS"] = "1"
def audit(event, args):
    if event == "sqlite3.connect":
        target = pathlib.Path(args[0]).resolve()
        if not target.is_relative_to(base):
            raise RuntimeError("SQLite access outside the disposable directory refused: " + str(target))
sys.addaudithook(audit)
import study_test_support as support
st = support.make_state(str(base), clock=support.FakeClock(), tracks=support.fixture_tracks())
st.start()
view = st.study.public_view()
out = {
    "readonly_reason": view["readonly_reason"],
    "sessions": {
        s["session_id"]: {"status": s["status"], "integrity_ok": s["validity"].get("integrity_ok"),
                          "problems": s["validity"].get("integrity_problems")}
        for b in view["study"]["blocks"] for s in b["sessions"]},
    "stored": {
        e["session_id"]: {"status": e["payload"]["status"],
                          "integrity_ok": e["payload"]["validity"]["integrity_ok"],
                          "problems": e["payload"]["validity"]["integrity_problems"]}
        for e in st.study.store.events() if e["event_type"] == "session_ended"},
}
st.close()
print(json.dumps(out))
'''


# --- Helpers -----------------------------------------------------------------

def keep(name: str, data) -> None:
    if EVIDENCE_DIR:
        path = os.path.join(EVIDENCE_DIR, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data if isinstance(data, bytes) else json.dumps(data, indent=1, default=str).encode())


def current_track(c) -> tuple[str, float]:
    _, queue = c.get("/api/queue")
    now = queue["now_playing"]
    return now["track_id"], float(now["duration"])


def recorded_transitions(usage: list[dict]) -> dict[str, list[tuple[str, str]]]:
    """Encounter id -> the transitions the live state machine journaled, in order."""
    out: dict[str, list[tuple[str, str]]] = {}
    for event in usage:
        if event["event_type"] == "playback_started":
            out.setdefault(event["playback_encounter_id"], [])
        elif event["event_type"] == "playback_transition":
            out.setdefault(event["playback_encounter_id"], []).append(
                (event["track_id"], event["payload"]["transition"]))
    return out


def transition_diff(recorded: dict, usage: list[dict]) -> str:
    """Count of journal and exported transition encounters, with both when they differ."""
    exported_rows = recorded_transitions(usage)
    detail = f" journal={len(recorded)} exported={len(exported_rows)} encounters"
    if exported_rows == recorded:
        return detail
    return detail + " journal=" + json.dumps(recorded) + " exported=" + json.dumps(exported_rows)


def usage_of(fx, sid: str) -> list[dict]:
    return fx.state.journal.events_for_scored_session(sid)


def replay_of(fx, sid: str) -> dict:
    session = fx.state.study.sessions[sid]
    return study_replay.replay_transitions(
        usage_of(fx, sid), session.baselines, session.numeric_policy)


def stored_events(fx, sid: str, kind: str) -> list[dict]:
    return [e for e in fx.state.study.store.events()
            if e["event_type"] == kind and e["session_id"] == sid]


def session_state(fx, sid: str) -> dict:
    """In-memory status next to the immutable session_ended record."""
    ended = stored_events(fx, sid, "session_ended")
    claims = ended[-1]["payload"] if ended else {}
    return {
        "status": fx.state.study.sessions[sid].status,
        "stored_status": claims.get("status"),
        "stored_integrity_ok": claims.get("validity", {}).get("integrity_ok"),
        "stored_problems": claims.get("validity", {}).get("integrity_problems"),
    }


def cold_restart(data_dir: str, prototype_dir: str, app_dir: str) -> dict:
    """Start the app on ``data_dir`` in a separate OS process and report the
    study state it rebuilt from disk, exactly as a real launch would."""
    env = dict(os.environ, MUSIC_SHUFFLE_TEST_PROCESS="1", PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run([sys.executable, "-c", COLD_WORKER, data_dir, prototype_dir, app_dir],
                            capture_output=True, text=True, env=env, cwd=data_dir, timeout=120)
    if result.returncode != 0:
        raise AssertionError(f"cold restart failed: {result.stderr[-1500:]}")
    return json.loads(result.stdout.strip().splitlines()[-1])


def cold_restart_server(fx, tag: str):
    """Stop the server, start cold in another process, then boot the fixture
    server again on the same data directory so the case can continue."""
    tracks, evidence, data_dir = list(fx.state.tracks.values()), fx.state.evidence_class, fx.data_dir
    shutdown_fixture_server(fx, remove=False)
    state = cold_restart(data_dir, support.HERE, support.APP_DIR)
    keep(f"{tag}/cold-restart.json", state)
    fresh = support.boot_fixture_server(clock=fx.clock, tracks=tracks, evidence_class=evidence,
                                        data_dir=data_dir)
    return fresh, state


def exported(fx, sid: str, tag: str) -> tuple[dict, object, list[dict], list[dict]]:
    """Export through HTTP, verify the package on its own. Returns the package's
    session_ended claims, the verifier report, its usage rows and study events."""
    blob, _manifest, events, usage = harness.package_of(fx.client)
    report = study_export.verify_package(blob)
    keep(f"{tag}/export.zip", blob)
    keep(f"{tag}/verify-report.txt", "\n".join(report.lines).encode())
    ended = [e["payload"] for e in events
             if e["event_type"] == "session_ended" and e["session_id"] == sid]
    return (ended[-1] if ended else {}), report, usage[sid], events


def assert_unscorable(label: str, state: dict, problem: str) -> None:
    support.check(f"{label}: stored status is unscorable",
                  state["stored_status"] == "unscorable" and state["status"] == "unscorable",
                  json.dumps(state))
    support.check(f"{label}: stored integrity_ok is False and names the problem",
                  state["stored_integrity_ok"] is False and problem in (state["stored_problems"] or []),
                  json.dumps(state))


def assert_stays_unscorable(fx, c, sid: str, label: str, *, rated: bool = False) -> None:
    """Feedback, skipping and export must not turn the session into a result."""
    status, body = c.post("/api/study/sessions/feedback", {"session_id": sid, "answers": harness.ANSWERS})
    expected = (409, "feedback_already_submitted") if rated else (200, None)
    support.check(f"{label}: submitting answers does not change the unscorable status",
                  (status, body.get("error")) == expected
                  and session_state(fx, sid)["status"] == "unscorable",
                  f"http={status} {body.get('error') if isinstance(body, dict) else body}")
    status, body = c.post("/api/study/sessions/feedback/skip", {"session_id": sid})
    support.check(f"{label}: skipping after a rating is refused, status unchanged",
                  status == 409 and body.get("error") == "feedback_not_skippable"
                  and session_state(fx, sid)["status"] == "unscorable", f"http={status} {body}")
    status, body = c.post("/api/study/sessions/exclude", {"session_id": sid, "reason": "other"})
    support.check(f"{label}: it cannot be excluded into another state",
                  status == 409 and body.get("error") == "not_excludable", f"http={status} {body}")
    _, view = c.get("/api/study")
    block = view["study"]["blocks"][0]
    support.check(f"{label}: it never counts as a rated valid session or a completed slot",
                  view["study"]["counts"]["valid"] == 0 and view["study"]["counts"]["unscorable"] == 1
                  and block["complete"] is False and block["slots"][0]["complete"] is False,
                  json.dumps(view["study"]["counts"]))
    support.check(f"{label}: its slot is offered again as a replacement attempt",
                  view["study"]["next"]["slot_id"] == "b01s1" and view["study"]["next"]["attempt"] == 2,
                  str(view["study"]["next"]))


def inject_once(fx, event_type: str, *, corrupt_hash: bool = False,
                usage_event_type: str | None = None) -> list:
    """Make the study store fail (or mis-record) exactly one write of
    ``event_type``; every later write uses the real store again. With
    ``usage_event_type`` the one write is the anchor of that journal row type."""
    store = fx.state.study.store
    real_append = store.append
    hits: list[str] = []

    def append(kind, payload, **kw):
        if (kind == event_type and not hits
                and (usage_event_type is None or payload.get("usage_event_type") == usage_event_type)):
            hits.append(kind)
            if corrupt_hash:
                return real_append(kind, dict(payload, usage_event_sha256="0" * 64), **kw)
            raise OSError("injected transient write failure")
        return real_append(kind, payload, **kw)

    store.append = append
    return hits


def restore(fx) -> None:
    del fx.state.study.store.append


def listen_and_end(fx, c, listens: int) -> dict:
    for _ in range(listens):
        qualifying_listen(c, 200.0)
        fx.clock.advance(200)
    return harness.end_session(c)


# ---------------------------------------------------------------------------
# SPEC-3: replay must match the real listening state machine
# ---------------------------------------------------------------------------

def case_repeated_track_replay():
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        harness.setup_study(c)
        sid = harness.start_session(c)["session_id"]

        section("a full-track tail, then a new encounter replaying the same track")
        track, _ = current_track(c)
        # The queue a session opens on follows the randomized schedule, so
        # the track and its length differ between runs. Half of a track
        # shorter than 60 s is not a meaningful exposure, which is what the
        # first encounter here must be.
        duration = 200.0
        set_duration(fx, track, duration)
        # One encounter heard to its natural end (no leading empty encounter).
        first = start_encounter(c)
        checkpoint(c, duration * 0.5)
        _, _ = c.post("/api/encounter/end", {"reason": "natural_completion", "natural_end": True,
                                             "position": duration})
        second = start_encounter(c, "replay")
        status, body = c.post("/api/encounter/checkpoint", {"position": 1.0, "playing": True})
        live_replay_transitions = body["transitions"]
        end_encounter(c, "manual_change", 1.0, False)
        zero_progress = start_encounter(c, "replay")
        status, _ = c.post("/api/encounter/end", {"reason": "manual_change"})  # no position
        support.check("a replay encounter ended with nothing heard fires nothing in the player",
                      status == 200, f"http={status}")
        support.check("the real player fires listened again on the 1s replay (tail exposure is kept)",
                      status == 200 and live_replay_transitions == ["listened"],
                      str(live_replay_transitions))

        section("accumulated exposure below the threshold does not fire")
        next_track(c)
        start_encounter(c)
        _, partial = c.post("/api/encounter/checkpoint", {"position": 8.0, "playing": True})
        end_encounter(c, "manual_change", 8.0, False)
        start_encounter(c, "replay")
        _, again = c.post("/api/encounter/checkpoint", {"position": 1.0, "playing": True})
        end_encounter(c, "manual_change", 1.0, False)
        support.check("8s then 1s of a track needing more than half its duration fires nothing",
                      partial["transitions"] == [] and again["transitions"] == [],
                      f"{partial['transitions']} {again['transitions']}")

        section("short tracks qualify at each natural end")
        short = sorted(fx.state.tracks.values(), key=lambda t: t.duration_seconds)[0]
        c.post("/api/queue/play_next", {"track_id": short.track_id})
        next_track(c)
        short_ids = [start_encounter(c)]
        checkpoint(c, short.duration_seconds * 0.5)
        end_encounter(c, "natural_completion", short.duration_seconds, True)
        short_ids.append(start_encounter(c, "replay"))
        checkpoint(c, short.duration_seconds * 0.5)
        end_encounter(c, "natural_completion", short.duration_seconds, True)

        section("ordinary qualifying listens to a scoreable session")
        next_track(c)
        for _ in range(10):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        ended = harness.end_session(c)
        recorded = recorded_transitions(usage_of(fx, sid))
        replay = replay_of(fx, sid)
        support.check("the first encounter fired meaningful_exposure then listened exactly once",
                      recorded[first] == [(track, "meaningful_exposure"), (track, "listened")],
                      str(recorded[first]))
        support.check("the replay encounter fired listened exactly once",
                      recorded[second] == [(track, "listened")], str(recorded[second]))
        support.check("the zero-progress replay encounter recorded no transition",
                      recorded[zero_progress] == [], str(recorded[zero_progress]))
        support.check("replay expects exactly the transitions the live machine recorded",
                      replay["expected"] == replay["recorded"] and replay["missing"] == []
                      and replay["extra"] == [],
                      json.dumps({"missing": sorted(replay["missing"]), "extra": sorted(replay["extra"])}))
        support.check("the repeated-track session is scoreable with no replay_mismatch",
                      ended["status"] == "awaiting_feedback"
                      and ended["validity"]["integrity_ok"] is True
                      and REPLAY_MISMATCH not in ended["validity"]["integrity_problems"],
                      json.dumps({k: ended["validity"].get(k) for k in
                                  ("status", "integrity_ok", "integrity_problems")}))
        expected_listens = sum(1 for t in replay["expected"] if t[2] == "listened")
        support.check("live machine, journal and replay agree on the qualifying-listen count",
                      fx.state.listening.total_qualifying_listens == expected_listens
                      == sum(1 for v in recorded.values() for t in v if t[1] == "listened"),
                      f"live={fx.state.listening.total_qualifying_listens} replay={expected_listens}")
        short_fires = [recorded[k] for k in short_ids]
        support.check("each natural end of the short track is one listened transition",
                      len(short_fires) == 2 and all(v == [(short.track_id, "listened")] for v in short_fires),
                      str(short_fires))
        fx, cold = cold_restart_server(fx, "spec3")
        support.check("the repeated-track session is still scoreable after a cold restart",
                      cold["sessions"][sid]["status"] == "awaiting_feedback"
                      and cold["sessions"][sid]["problems"] == [], str(cold["sessions"][sid]))
        claims, report, usage, _events = exported(fx, sid, "spec3")
        support.check("its package verifies on its own", report.ok,
                      "; ".join(l for l in report.lines if "FAIL" in l))
        support.check("the exported evidence replays to the same transition identities and is scoreable",
                      recorded_transitions(usage) == recorded and claims["status"] == "awaiting_feedback"
                      and claims["validity"]["integrity_problems"] == []
                      and claims["validity"]["qualifying_listened"] == ended["validity"]["qualifying_listened"],
                      json.dumps(claims.get("validity", {}).get("integrity_problems")))
        keep("spec3/replay.json", {
            "track": track, "duration": duration, "recorded": recorded, "cold": cold,
            "expected": sorted(replay["expected"]), "missing": sorted(replay["missing"]),
            "extra": sorted(replay["extra"]), "qualifying_listened": ended["validity"]["qualifying_listened"],
        })
    finally:
        shutdown_fixture_server(fx)


def set_duration(fx, track: str, seconds: float) -> None:
    fx.state.tracks[track] = dataclasses.replace(
        fx.state.tracks[track], duration_seconds=seconds)


def player_checkpoint(fx, c, position: float, seeked: bool = False) -> dict:
    """One checkpoint through the player API, with the exposure the live
    machine holds immediately afterwards."""
    track, _ = current_track(c)
    status, body = c.post("/api/encounter/checkpoint",
                          {"position": position, "playing": True, "seeked": seeked})
    support.check(f"checkpoint at {position!r} accepted", status == 200, f"http={status} {body}")
    return {"position": position, "transitions": body["transitions"],
            "live_exposure": fx.state.listening.get(track).accumulated_exposure_seconds,
            "countable": fx.state.current_encounter.countable_seconds}


def case_threshold_boundaries():
    """At, just below and just above both thresholds, on decimal positions."""
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        harness.setup_study(c)
        sid = harness.start_session(c)["session_id"]
        track, _ = current_track(c)
        set_duration(fx, track, 95.0)  # listened at 47.5s of accumulated exposure
        # Positions are within the encounter; exposure carries over between
        # encounters until a listen resets it. "Below" is 1e-6s short, which is
        # outside the player's 1e-9s rounding margin; e6 is one ulp short,
        # inside it.
        # encounter, positions, transitions expected at each checkpoint in turn
        plan = [
            ("e1", [30.0], [["meaningful_exposure"]]),                    # at meaningful
            ("e2", [17.5 - 1e-6, 17.5], [[], ["listened"]]),              # below, then at
            ("e3", [30.0000001, 47.5 + 1e-6],                            # above both
             [["meaningful_exposure"], ["listened"]]),
            ("e4", [30.0 - 1e-6, 30.0], [[], ["meaningful_exposure"]]),   # below, then at
            ("e5", [17.5], [["listened"]]),                              # 30 + 17.5, at
            ("e6", [math.nextafter(47.5, 0.0), 47.5],                    # one ulp short
             [["meaningful_exposure", "listened"], []]),
        ]
        section("both thresholds at, just below and just above, through the real player")
        recorded: dict[str, list[tuple[str, str]]] = {}
        seen: dict[str, list[dict]] = {}
        for name, positions, expected in plan:
            encounter = start_encounter(c, name)
            seen[name] = [player_checkpoint(fx, c, p) for p in positions]
            fired = [t for s in seen[name] for t in s["transitions"]]
            support.check(f"{name}: each checkpoint fired exactly {expected} at {positions}",
                          [s["transitions"] for s in seen[name]] == expected, json.dumps(seen[name]))
            end_encounter(c, "manual_change", positions[-1], False)
            recorded[encounter] = [(track, t) for t in fired]
        e6 = seen["e6"]
        support.check("one ulp short of the threshold sums below 47.5 and still qualifies; "
                      "the next checkpoint fires nothing more",
                      e6[0]["live_exposure"] < 47.5
                      and e6[0]["transitions"] == ["meaningful_exposure", "listened"]
                      and e6[1]["transitions"] == [],
                      json.dumps(e6))

        section("replay of the stored evidence")
        replay = replay_of(fx, sid)
        support.check("replay reconstructs the live exposure exactly, threshold by threshold",
                      replay["exposure"].get(track) == fx.state.listening.get(track).accumulated_exposure_seconds,
                      f"replay={replay['exposure'].get(track)!r} live={fx.state.listening.get(track).accumulated_exposure_seconds!r}")
        support.check("replay expects exactly the transitions the player fired",
                      sorted(replay["expected"]) == sorted(replay["recorded"])
                      and replay["missing"] == [] and replay["extra"] == [], json.dumps(
                          {"missing": sorted(replay["missing"]), "extra": sorted(replay["extra"])}))
        support.check("each encounter's transitions were journaled once, in the order fired",
                      all(v.count(item) == 1 for v in recorded.values() for item in v),
                      str(recorded))
        support.check("four qualifying listens on this track so far, one per boundary encounter",
                      sum(1 for v in recorded.values() for _t, kind in v if kind == "listened") == 4
                      and sum(1 for x in replay["expected"] if x[2] == "listened") == 4,
                      str(recorded))

        section("the session stays scoreable through end, cold restart and export")
        for _ in range(10):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        ended = harness.end_session(c)
        whole = recorded_transitions(usage_of(fx, sid))
        distinct = len({track for v in whole.values() for track, kind in v if kind == "listened"})
        support.check("the ten ordinary listens left the boundary encounters' transitions untouched",
                      {k: whole[k] for k in recorded} == recorded and len(whole) == len(recorded) + 10,
                      transition_diff(recorded, usage_of(fx, sid)))
        replay = replay_of(fx, sid)
        support.check("replay still expects exactly the transitions the player fired, whole session",
                      replay["missing"] == [] and replay["extra"] == []
                      and sum(1 for x in replay["expected"] if x[2] == "listened") == 14,
                      json.dumps({"missing": sorted(replay["missing"]), "extra": sorted(replay["extra"])}))
        support.check("the boundary session ends scoreable with no replay_mismatch",
                      ended["status"] == "awaiting_feedback" and ended["validity"]["integrity_ok"] is True
                      and ended["validity"]["integrity_problems"] == []
                      and ended["validity"]["qualifying_listened"] == distinct,
                      json.dumps(ended["validity"]))
        fx, cold = cold_restart_server(fx, "boundaries")
        support.check("still scoreable after a cold restart", cold["sessions"][sid]["status"] == "awaiting_feedback"
                      and cold["sessions"][sid]["problems"] == [], str(cold["sessions"][sid]))
        claims, report, usage, _events = exported(fx, sid, "boundaries")
        support.check("its package verifies and replays to the same transitions",
                      report.ok and recorded_transitions(usage) == whole
                      and claims["validity"]["qualifying_listened"] == distinct,
                      "; ".join(l for l in report.lines if "FAIL" in l) + transition_diff(whole, usage))
        keep("boundaries/checkpoints.json", {
            "track": track, "duration": 95.0, "checkpoints": seen, "recorded": recorded,
            "replay_exposure": replay["exposure"].get(track), "distinct_tracks": distinct,
            "ended": ended["validity"]})
    finally:
        shutdown_fixture_server(fx)


def case_tail_exposure_precision():
    """The independent review's reproduction: a 95s track whose tail leaves
    22.5s of exposure, then a new encounter heard to 25s."""
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        harness.setup_study(c)
        sid = harness.start_session(c)["session_id"]
        track, _ = current_track(c)
        set_duration(fx, track, 95.0)
        section("decimal checkpoints, tail exposure, then a replay encounter")
        first = start_encounter(c)
        positions = [17.83307443402355, 25.33307443402355, 65.33307443402356,
                     72.83307443402356, 87.83307443402356]
        seen = [player_checkpoint(fx, c, p, seeked=(i == 0)) for i, p in enumerate(positions)]
        support.check("the first encounter fired meaningful_exposure then listened, once each",
                      [t for s in seen for t in s["transitions"]] == ["meaningful_exposure", "listened"],
                      json.dumps(seen))
        end_encounter(c, "manual_change", positions[-1], False)
        live_tail = fx.state.listening.get(track).accumulated_exposure_seconds
        replay = replay_of(fx, sid)
        replay_tail = replay["exposure"].get(track)
        support.check("the live machine retains the 22.5s tail to within rounding",
                      abs(live_tail - 22.5) < 1e-9, repr(live_tail))
        support.check("replay reconstructs the same tail bit for bit (before the repair: live "
                      "22.5 against replay 22.499999999999993)",
                      replay_tail == live_tail, f"replay={replay_tail!r} live={live_tail!r}")
        second = start_encounter(c, "replay")
        hit = player_checkpoint(fx, c, 25.0)
        support.check("the second encounter reaches the 47.5s threshold in the player",
                      hit["transitions"] == ["listened"], json.dumps(hit))
        end_encounter(c, "manual_change", 25.0, False)
        support.check("the second encounter fires listened once, as the player did",
                      recorded_transitions(usage_of(fx, sid))[second] == [(track, "listened")])
        recorded = recorded_transitions(usage_of(fx, sid))
        replay = replay_of(fx, sid)
        support.check("replay expects exactly what the player fired: nothing missing, nothing extra",
                      sorted(replay["expected"]) == sorted(replay["recorded"]) and replay["missing"] == []
                      and replay["extra"] == [], json.dumps(
                          {"missing": sorted(replay["missing"]), "extra": sorted(replay["extra"])}))
        support.check("the player fired listened exactly once in each of the two encounters",
                      recorded[first] == [(track, "meaningful_exposure"), (track, "listened")]
                      and recorded[second] == [(track, "listened")], json.dumps(recorded))

        section("eleven qualifying listens stay scoreable through end, restart and export")
        next_track(c)
        for _ in range(10):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        ended = harness.end_session(c)
        support.check("the session ends scoreable with eleven qualifying listens",
                      ended["status"] == "awaiting_feedback" and ended["validity"]["integrity_ok"] is True
                      and ended["validity"]["integrity_problems"] == []
                      and ended["validity"]["qualifying_listened"] == 11 and ended["validity"]["meets_rule"],
                      json.dumps(ended["validity"]))
        whole = recorded_transitions(usage_of(fx, sid))
        replay = replay_of(fx, sid)
        listened_events = sum(1 for x in replay["expected"] if x[2] == "listened")
        support.check("the ten ordinary listens left the two encounters' transitions untouched",
                      {k: whole[k] for k in recorded} == recorded and len(whole) == 12,
                      transition_diff(recorded, usage_of(fx, sid)))
        support.check("live machine, journal and replay agree: 12 listened events on 11 distinct tracks",
                      fx.state.listening.total_qualifying_listens == listened_events == 12
                      == sum(1 for v in whole.values() for kind in [b for _a, b in v] if kind == "listened")
                      and len({x[1] for x in replay["expected"] if x[2] == "listened"})
                      == ended["validity"]["qualifying_listened"] == 11
                      and replay["missing"] == [] and replay["extra"] == [],
                      f"live={fx.state.listening.total_qualifying_listens} replay={listened_events} "
                      f"missing={replay['missing']} extra={replay['extra']}")
        fx, cold = cold_restart_server(fx, "precision")
        support.check("still scoreable after a separate-process restart",
                      cold["sessions"][sid]["status"] == "awaiting_feedback"
                      and cold["sessions"][sid]["problems"] == [], str(cold["sessions"][sid]))
        c = fx.client
        claims, report, usage, _events = exported(fx, sid, "precision")
        support.check("its package verifies on its own", report.ok,
                      "; ".join(l for l in report.lines if "FAIL" in l))
        support.check("the exported evidence replays to the same transitions and scoreability",
                      recorded_transitions(usage) == whole and claims["status"] == "awaiting_feedback"
                      and claims["validity"]["integrity_problems"] == []
                      and claims["validity"]["qualifying_listened"] == 11,
                      str(claims.get("status")) + transition_diff(whole, usage))
        support.check("the cold process re-derives the same transitions from disk",
                      replay_of(fx, sid)["expected"] == replay["expected"]
                      and replay_of(fx, sid)["extra"] == [], "")
        support.check("rating it completes the session", harness.rate(c, {"session_id": sid})["status"] == "complete", "")
        claims, report, _usage, _events = exported(fx, sid, "precision-rated")
        _, view = c.get("/api/study")
        rated = {s["session_id"]: s["status"] for b in view["study"]["blocks"] for s in b["sessions"]}
        support.check("the rated package verifies; the session reads complete beside its untouched end record",
                      report.ok and rated[sid] == "complete" and claims["status"] == "awaiting_feedback",
                      f"status={claims.get('status')} " + "; ".join(l for l in report.lines if "FAIL" in l))
        keep("precision/results.json", {
            "track": track, "checkpoints": seen, "live_tail": live_tail, "replay_tail": replay_tail,
            "second": hit, "recorded": recorded, "cold": cold, "ended": ended["validity"]})
    finally:
        shutdown_fixture_server(fx)


# ---------------------------------------------------------------------------
# SPEC-4: incomplete required evidence fails closed
# ---------------------------------------------------------------------------

def case_healthy_control():
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        harness.setup_study(c)
        sid = harness.start_session(c)["session_id"]
        ended = listen_and_end(fx, c, 10)
        support.check("healthy session ends awaiting feedback with intact integrity",
                      ended["status"] == "awaiting_feedback" and ended["validity"]["integrity_ok"] is True
                      and ended["validity"]["integrity_problems"] == [],
                      str(ended["validity"]["integrity_problems"]))
        session = fx.state.study.sessions[sid]
        support.check("healthy session has one anchor per journal event and a baseline per played track",
                      len(session.anchors) == len(usage_of(fx, sid)) and len(session.baselines) == 10
                      and replay_of(fx, sid)["agrees"],
                      f"usage={len(usage_of(fx, sid))} anchors={len(session.anchors)} "
                      f"baselines={len(session.baselines)}")
        harness.rate(c, ended)
        fx, cold = cold_restart_server(fx, "healthy")
        _, view = fx.client.get("/api/study")
        support.check("healthy session stays complete after a cold restart",
                      view["study"]["blocks"][0]["sessions"][0]["status"] == "complete"
                      and cold["sessions"][sid]["status"] == "complete", str(cold["sessions"][sid]))
        claims, report, usage, events = exported(fx, sid, "healthy")
        support.check("the exported healthy package verifies on its own",
                      report.ok, "; ".join(l for l in report.lines if "FAIL" in l))
        support.check("the export carries one anchor per exported usage event and the intact outcome",
                      claims["status"] == "awaiting_feedback" and claims["validity"]["integrity_ok"] is True
                      and claims["usage_window"]["events"] == len(usage)
                      and sum(1 for e in events if e["event_type"] == "usage_event_anchored"
                              and e["session_id"] == sid) == len(usage),
                      f"usage={len(usage)}")
        keep("healthy/state.json", {"ended": ended["validity"], "cold": cold})
    finally:
        shutdown_fixture_server(fx)


def case_transient_anchor_failure():
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        harness.setup_study(c)
        sid = harness.start_session(c)["session_id"]
        hits = inject_once(fx, "usage_event_anchored")
        start_encounter(c)
        checkpoint(c, 20.0)  # the anchor of this checkpoint fails to write
        checkpoint(c, 40.0)  # store writes are restored from here on
        restore(fx)
        support.check("the injection fired once and the anchor was never written",
                      len(hits) == 1 and len(usage_of(fx, sid)) - len(fx.state.study.sessions[sid].anchors) == 1,
                      f"hits={len(hits)}")
        ended = listen_and_end(fx, c, 10)
        state = session_state(fx, sid)
        assert_unscorable("anchor failure", state, UNANCHORED)
        keep("anchor-failure/state.json", {"state": state, "validity": ended["validity"]})
        support.check("playback carried on: the session ran to ten qualifying listens",
                      ended["validity"]["qualifying_listened"] == 10,
                      str(ended["validity"].get("qualifying_listened")))
        support.check("exactly one journal event of the session has no anchor",
                      len(usage_of(fx, sid)) - len(fx.state.study.sessions[sid].anchors) == 1
                      and state["stored_problems"] == [UNANCHORED], json.dumps(state))
        assert_stays_unscorable(fx, c, sid, "anchor failure")
        fx, cold = cold_restart_server(fx, "anchor-failure")
        assert_unscorable("anchor failure after cold restart", session_state(fx, sid), UNANCHORED)
        support.check("the cold process rebuilt the session as unscorable",
                      cold["sessions"][sid]["status"] == "unscorable"
                      and cold["sessions"][sid]["integrity_ok"] is False, str(cold["sessions"][sid]))
        assert_stays_unscorable(fx, fx.client, sid, "anchor failure after restart", rated=True)
        claims, report, usage, events = exported(fx, sid, "anchor-failure")
        support.check("the export carries the unscorable outcome and the specific problem",
                      claims["status"] == "unscorable" and claims["validity"]["integrity_ok"] is False
                      and claims["validity"]["integrity_problems"] == [UNANCHORED]
                      and claims["validity"]["qualifying_listened"] == 10,
                      json.dumps(claims.get("validity", {}).get("integrity_problems")))
        anchors = [e for e in events if e["event_type"] == "usage_event_anchored" and e["session_id"] == sid]
        support.check("the package holds every usage event, all but one anchor, and the window claim",
                      claims["usage_window"]["events"] == len(usage) and len(anchors) == len(usage) - 1
                      and claims["usage_window"]["last_sequence"] - claims["usage_window"]["first_sequence"] + 1
                      == len(usage),
                      f"usage={len(usage)} anchors={len(anchors)} window={claims['usage_window']}")
        support.check("the verifier confirms the recorded outcome follows the package's evidence",
                      any(l.startswith("[ok]") and "recorded integrity outcome" in l for l in report.lines),
                      "; ".join(l for l in report.lines if "FAIL" in l))
        support.check("an honest unscorable package is not reported as inconsistent",
                      report.ok, "; ".join(l for l in report.lines if "FAIL" in l))
        keep("anchor-failure/after-restart.json", {"state": session_state(fx, sid), "cold": cold})
    finally:
        shutdown_fixture_server(fx)


def case_anchor_never_attempted():
    """The journal committed an event but the anchor hook never ran: the state
    a crash between the journal commit and the anchor write leaves behind."""
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        harness.setup_study(c)
        sid = harness.start_session(c)["session_id"]
        journal, harness_hook = fx.state.journal, fx.state.study.on_usage_event
        dropped: list[str] = []

        def drop_one(row):
            if row["event_type"] == "playback_checkpoint" and not dropped:
                dropped.append(row["event_id"])
                raise RuntimeError("simulated crash before the anchor write")
            harness_hook(row)

        journal.on_append = drop_one
        start_encounter(c)
        checkpoint(c, 20.0)
        journal.on_append = harness_hook
        listen_and_end(fx, c, 10)
        assert_unscorable("lost anchor", session_state(fx, sid), UNANCHORED)
        support.check("exactly one journal event of the session has no anchor",
                      len(dropped) == 1 and len(usage_of(fx, sid)) - len(fx.state.study.sessions[sid].anchors) == 1,
                      f"dropped={len(dropped)}")
        _, card = fx.client.get("/api/study/scorecard")
        support.check("the scorecard reports the event without an anchor and the unscorable session",
                      "Journal events without a chain anchor: 1" in card["markdown"]
                      and UNANCHORED in card["markdown"], card["markdown"][-900:])
        keep("lost-anchor/state.json", session_state(fx, sid))
    finally:
        shutdown_fixture_server(fx)


def _baseline_failure(retry_same_track: bool, restart_midway: bool, tag: str, problem: str) -> None:
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        harness.setup_study(c)
        sid = harness.start_session(c)["session_id"]
        track, duration = current_track(c)
        hits = inject_once(fx, "session_track_baseline")
        start_encounter(c)  # its baseline write fails
        checkpoint(c, duration * 0.5)
        end_encounter(c, "natural_completion", duration, True)
        restore(fx)
        support.check(f"{tag}: the injection fired once and later store writes succeed",
                      len(hits) == 1 and stored_events(fx, sid, "session_track_baseline") == []
                      and len(fx.state.study.sessions[sid].anchors) >= 3,
                      f"hits={len(hits)}")
        if restart_midway:
            fx, cold = cold_restart_server(fx, tag)
            c = fx.client
            support.check(f"{tag}: the session is still active across the cold restart",
                          cold["sessions"][sid]["status"] == "active", str(cold["sessions"][sid]))
        if retry_same_track:
            second = start_encounter(c, "replay")
            checkpoint(c, 1.0)
            end_encounter(c, "manual_change", 1.0, False)
            support.check(f"{tag}: the second encounter of the same track wrote a baseline afterwards",
                          len(stored_events(fx, sid, "session_track_baseline")) == 1
                          and track in fx.state.study.sessions[sid].baselines,
                          str(len(stored_events(fx, sid, "session_track_baseline"))))
        next_track(c)
        listen_and_end(fx, c, 10)
        assert_unscorable(tag, session_state(fx, sid), problem)
        support.check(f"{tag}: the stored problems name the baseline defect",
                      session_state(fx, sid)["stored_problems"]
                      and session_state(fx, sid)["stored_problems"][0] == problem
                      and set(session_state(fx, sid)["stored_problems"]) <= {problem, REPLAY_MISMATCH},
                      json.dumps(session_state(fx, sid)))
        if restart_midway:
            # The restart itself needs a decision before answers are accepted.
            status, body = c.post("/api/study/sessions/keep", {"session_id": sid, "note": "restarted"})
            support.check(f"{tag}: the restart decision is recorded and leaves it unscorable",
                          status == 200 and session_state(fx, sid)["status"] == "unscorable",
                          f"http={status} {body.get('error') if isinstance(body, dict) else body}")
        assert_stays_unscorable(fx, c, sid, tag)
        fx, cold = cold_restart_server(fx, tag)
        assert_unscorable(f"{tag} after cold restart", session_state(fx, sid), problem)
        claims, report, usage, events = exported(fx, sid, tag)
        support.check(f"{tag}: the export carries the unscorable outcome and the specific problem",
                      claims["status"] == "unscorable" and claims["validity"]["integrity_ok"] is False
                      and claims["validity"]["integrity_problems"][0] == problem
                      and claims["usage_window"]["events"] == len(usage),
                      json.dumps(claims.get("validity", {}).get("integrity_problems")))
        baselines = [e for e in events
                     if e["event_type"] == "session_track_baseline" and e["session_id"] == sid]
        anchors = [e for e in events if e["event_type"] == "usage_event_anchored" and e["session_id"] == sid]
        support.check(f"{tag}: the package holds the raw evidence the outcome rests on",
                      len(anchors_in(events, usage, "playback_started", track)) >= 1
                      and sum(1 for b in baselines if b["payload"]["track_id"] == track)
                      == (1 if retry_same_track else 0)
                      and len(anchors) == len(usage),
                      f"baselines={len(baselines)} anchors={len(anchors)} usage={len(usage)}")
        if retry_same_track:
            # The retried baseline sits after the first encounter's own evidence.
            late = [b for b in baselines if b["payload"]["track_id"] == track][0]
            heard = anchors_in(events, usage, "playback_checkpoint", track)[0]
            support.check(f"{tag}: the retried baseline is stored after the track was first heard",
                          late["sequence_number"] > heard["sequence_number"],
                          f"baseline={late['sequence_number']} first checkpoint anchor={heard['sequence_number']}")
        else:
            support.check(f"{tag}: no baseline for the track exists anywhere in the package",
                          not any(b["payload"]["track_id"] == track for b in baselines))
        support.check(f"{tag}: the verifier confirms the recorded outcome follows the package's evidence",
                      any(l.startswith("[ok]") and "recorded integrity outcome" in l for l in report.lines),
                      "; ".join(l for l in report.lines if "FAIL" in l))
        support.check(f"{tag}: an honest unscorable package is not reported as inconsistent",
                      report.ok, "; ".join(l for l in report.lines if "FAIL" in l))
        keep(f"{tag}/state.json", {"problem": problem, "retry": retry_same_track,
                                   "restart": restart_midway, "cold": cold,
                                   "stored": session_state(fx, sid)})
    finally:
        shutdown_fixture_server(fx)


def anchors_in(events, usage, kind, track):
    """Anchors of the usage events of ``kind`` on ``track``."""
    return [e for e in events if e["event_type"] == "usage_event_anchored"
            and e["payload"]["usage_event_type"] == kind and _track_of(e, usage) == track]


def _track_of(anchor, usage):
    by_seq = {r["sequence_number"]: r for r in usage}
    return by_seq.get(anchor["payload"]["usage_sequence_number"], {}).get("track_id")


def case_baseline_failure_late_retry_after_restart():
    _baseline_failure(retry_same_track=True, restart_midway=True, tag="baseline-late",
                      problem=BASELINE_LATE)


def case_baseline_failure_missing():
    _baseline_failure(retry_same_track=False, restart_midway=False, tag="baseline-missing",
                      problem=BASELINE_MISSING)


def case_anchor_hash_mismatch():
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        harness.setup_study(c)
        sid = harness.start_session(c)["session_id"]
        hits = inject_once(fx, "usage_event_anchored", corrupt_hash=True)
        start_encounter(c)
        checkpoint(c, 20.0)
        restore(fx)
        listen_and_end(fx, c, 10)
        assert_unscorable("hash mismatch", session_state(fx, sid), HASH_MISMATCH)
        support.check("hash mismatch: the session is otherwise complete (every event has an anchor)",
                      len(hits) == 1 and len(usage_of(fx, sid)) == len(fx.state.study.sessions[sid].anchors),
                      f"hits={len(hits)}")
        fx, cold = cold_restart_server(fx, "hash-mismatch")
        assert_unscorable("hash mismatch after cold restart", session_state(fx, sid), HASH_MISMATCH)
        claims, report, usage, _events = exported(fx, sid, "hash-mismatch")
        support.check("the export carries the unscorable outcome and names the hash mismatch",
                      claims["status"] == "unscorable" and claims["validity"]["integrity_problems"] == [HASH_MISMATCH]
                      and claims["usage_window"]["events"] == len(usage),
                      json.dumps(claims.get("validity", {}).get("integrity_problems")))
        support.check("the verifier confirms the recorded outcome follows the package's evidence",
                      any(l.startswith("[ok]") and "recorded integrity outcome" in l for l in report.lines),
                      "; ".join(l for l in report.lines if "FAIL" in l))
        support.check("the verifier still rejects the package: an anchor that does not match its "
                      "journal event is never an accepted result",
                      not report.ok and any("chain anchor" in l and "FAIL" in l for l in report.lines),
                      "; ".join(l for l in report.lines if "FAIL" in l))
    finally:
        shutdown_fixture_server(fx)


def case_recovery_detects_edited_journal():
    """A session that ended intact is re-judged at startup from its evidence."""
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        harness.setup_study(c)
        sid = harness.start_session(c)["session_id"]
        listen_and_end(fx, c, 10)
        support.check("the session ended intact before the journal was edited",
                      session_state(fx, sid)["stored_status"] == "awaiting_feedback",
                      json.dumps(session_state(fx, sid)))
        data_dir = fx.data_dir
        shutdown_fixture_server(fx, remove=False)
        con = sqlite3.connect(os.path.join(data_dir, "usage_journal.db"))
        row = con.execute(
            "SELECT sequence_number, payload FROM events WHERE event_type = 'playback_checkpoint' "
            "AND scored_session_id = ? ORDER BY sequence_number LIMIT 1", (sid,)).fetchone()
        con.execute("UPDATE events SET payload = ? WHERE sequence_number = ?",
                    (json.dumps({"position": 9999.0, "countable_seconds": 9999.0}), row[0]))
        con.commit()
        con.close()
        fx = support.boot_fixture_server(data_dir=data_dir)
        c = fx.client
        state = session_state(fx, sid)
        support.check("startup re-judges the ended session and marks it unscorable",
                      state["status"] == "unscorable", json.dumps(state))
        support.check("the detection is on record in the study store, the original end record untouched",
                      any(e["payload"].get("category") == "evidence_incomplete"
                          and HASH_MISMATCH in (e["payload"].get("problems") or [])
                          for e in stored_events(fx, sid, "session_unscorable"))
                      and state["stored_status"] == "awaiting_feedback", json.dumps(state))
        _, view = c.get("/api/study")
        session = view["study"]["blocks"][0]["sessions"][0]
        support.check("the participant view reports the unscorable outcome and the problem",
                      session["status"] == "unscorable" and session["validity"]["integrity_ok"] is False
                      and HASH_MISMATCH in session["validity"]["integrity_problems"],
                      json.dumps(session["validity"].get("integrity_problems")))
        assert_stays_unscorable(fx, c, sid, "recovery")
        claims, report, usage, events = exported(fx, sid, "recovery")
        support.check("the export keeps the original end record and the later unscorable record",
                      claims["status"] == "awaiting_feedback"
                      and any(e["event_type"] == "session_unscorable" and e["session_id"] == sid
                              and e["payload"].get("category") == "evidence_incomplete" for e in events)
                      and claims["usage_window"]["events"] == len(usage), str(len(usage)))
        support.check("the verifier rejects the package: its end record is contradicted by its evidence",
                      not report.ok and any("recorded integrity outcome" in l and "FAIL" in l for l in report.lines),
                      "; ".join(l for l in report.lines if "FAIL" in l))
        recorded = [e for e in stored_events(fx, sid, "session_unscorable")
                    if e["payload"].get("category") == "evidence_incomplete"]
        support.check("the startup judgement is on record exactly once", len(recorded) == 1, str(len(recorded)))
        for _ in range(2):
            fx, cold = cold_restart_server(fx, "recovery")
        recorded = [e for e in stored_events(fx, sid, "session_unscorable")
                    if e["payload"].get("category") == "evidence_incomplete"]
        support.check("two further cold restarts add no further record and keep it unscorable",
                      len(recorded) == 1 and cold["sessions"][sid]["status"] == "unscorable"
                      and cold["stored"][sid]["status"] == "awaiting_feedback",
                      f"records={len(recorded)} {cold['sessions'][sid]}")
        keep("recovery/state.json", state)
    finally:
        shutdown_fixture_server(fx)


def case_lost_anchor_and_hash_mismatch():
    """The unscorable record names a lost anchor, so only that defect is
    expected in the package; an anchor that does not match its journal event
    still makes the verifier reject it."""
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        harness.setup_study(c)
        sid = harness.start_session(c)["session_id"]
        store = fx.state.study.store
        real_append = store.append
        seen: list[str] = []

        def append(kind, payload, **kw):
            if kind == "usage_event_anchored":
                seen.append(kind)
                if len(seen) == 1:
                    raise OSError("injected transient write failure")
                if len(seen) == 3:
                    return real_append(kind, dict(payload, usage_event_sha256="0" * 64), **kw)
            return real_append(kind, payload, **kw)

        store.append = append
        start_encounter(c)
        checkpoint(c, 20.0)
        checkpoint(c, 40.0)
        del store.append
        listen_and_end(fx, c, 10)
        assert_unscorable("both defects", session_state(fx, sid), UNANCHORED)
        support.check("both defects: the stored problems name the lost anchor and the hash mismatch",
                      session_state(fx, sid)["stored_problems"] == [UNANCHORED, HASH_MISMATCH],
                      json.dumps(session_state(fx, sid)))
        claims, report, _usage, _events = exported(fx, sid, "both-defects")
        support.check("both defects: the export records both problems as unscorable",
                      claims["status"] == "unscorable"
                      and claims["validity"]["integrity_problems"] == [UNANCHORED, HASH_MISMATCH],
                      json.dumps(claims.get("validity", {}).get("integrity_problems")))
        support.check("both defects: the verifier confirms the recorded outcome",
                      any(l.startswith("[ok]") and "recorded integrity outcome" in l for l in report.lines),
                      "; ".join(l for l in report.lines if "FAIL" in l))
        support.check("both defects: the verifier still rejects the package for the mismatched anchor",
                      not report.ok and any("chain anchor" in l and "FAIL" in l and "1 not matching" in l
                                            for l in report.lines),
                      "; ".join(l for l in report.lines if "FAIL" in l))
    finally:
        shutdown_fixture_server(fx)


# --- Exported package: payloads the chain did not authenticate -----------------

ENVELOPE = {"manifest.json", "checksums.sha256"}
PAYLOAD_CHECK = "every study event payload is its hashed payload_text"


def package_files(blob: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def reseal(files: dict[str, bytes]) -> bytes:
    """Rewrite the outer envelope, so only the study chain could object."""
    manifest = json.loads(files["manifest.json"])
    digests = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()
               if name not in ENVELOPE}
    for component in manifest["components"]:
        component["sha256"] = digests[component["path"]]
    files["manifest.json"] = study_export._json_bytes(manifest)
    files["checksums.sha256"] = "".join(f"{d}  {n}\n" for n, d in sorted(digests.items())).encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def tampered_package(blob: bytes, edit, edit_manifest=None) -> bytes:
    """Change a package's parsed representations only: ``edit(rows, events)``
    may alter journal rows and the parsed ``payload`` of study events, and
    ``edit_manifest(manifest)`` the manifest's session entries. ``payload_text``
    and every hash are left as exported."""
    files = package_files(blob)
    manifest = json.loads(files["manifest.json"])
    if edit_manifest is not None:
        edit_manifest(manifest)
        files["manifest.json"] = study_export._json_bytes(manifest)
    events = [json.loads(line) for line in files["study/events.ndjson"].decode().splitlines()]
    before = [(e["sequence_number"], e["payload_text"]) for e in events]
    for entry in manifest["sessions"]:
        rows = [json.loads(line) for line in files[entry["event_file"]].decode().splitlines()]
        edit(rows, events)
        files[entry["event_file"]] = study_export._ndjson(rows)
    if [(e["sequence_number"], e["payload_text"]) for e in events] != before:
        raise AssertionError("the tampering edited payload_text, which the cases must leave alone")
    files["study/events.ndjson"] = study_export._ndjson(events)
    return reseal(files)


def package_rows(blob: bytes) -> list[dict]:
    files = package_files(blob)
    manifest = json.loads(files["manifest.json"])
    return [json.loads(line) for entry in manifest["sessions"]
            for line in files[entry["event_file"]].decode().splitlines()]


def diverged_sequences(blob: bytes) -> list[int]:
    """Study events whose parsed payload differs from the text the chain hashed."""
    out = []
    for line in package_files(blob)["study/events.ndjson"].decode().splitlines():
        event = json.loads(line)
        if json.loads(event["payload_text"]) != event["payload"]:
            out.append(event["sequence_number"])
    return out


def assert_rejected_for_divergence(label: str, original: bytes, forged: bytes, report) -> None:
    lines = report.lines
    bad = diverged_sequences(forged)
    support.check(f"{label}: the parsed payloads really diverge from the hashed payload_text",
                  diverged_sequences(original) == [] and len(bad) >= 1, str(bad))
    support.check(f"{label}: the outer checksums and manifest were recomputed and now pass",
                  not any("[FAIL] checksum" in l for l in lines)
                  and any("manifest components match the checksums" in l for l in lines if l.startswith("[ok]")),
                  "; ".join(l for l in lines if "FAIL" in l))
    support.check(f"{label}: the study chain is still intact and its head unchanged",
                  any(l.startswith("[ok] study event chain intact") for l in lines)
                  and any(l.startswith("[ok] manifest chain head matches") for l in lines))
    support.check(f"{label}: the verifier rejects the package",
                  not report.ok and any(PAYLOAD_CHECK in l and "FAIL" in l for l in lines),
                  "; ".join(l for l in lines if "FAIL" in l))
    keep(f"tampered/{label}/verify-report.txt", "\n".join(lines).encode())


def diverge_anchor(rows: list[dict], events: list[dict]) -> None:
    """The review's falsification: one checkpoint gets a new identity and its
    anchor's parsed payload is made to describe that new identity."""
    row = next(r for r in rows if r["event_type"] == "playback_checkpoint" and not r.get("_withheld"))
    row["event_id"] = "altered-checkpoint-identity"
    anchor = next(e for e in events if e["event_type"] == "usage_event_anchored"
                  and e["payload"]["usage_sequence_number"] == row["sequence_number"])
    anchor["payload"]["usage_event_sha256"] = row_hash(row)
    anchor["payload"]["usage_event_id"] = row["event_id"]


def diverge_baseline(rows: list[dict], events: list[dict]) -> None:
    """A track's baseline claims exposure it never recorded."""
    baseline = next(e for e in events if e["event_type"] == "session_track_baseline")
    baseline["payload"]["accumulated_exposure_seconds"] = (
        baseline["payload"]["accumulated_exposure_seconds"] + 1e-9)


def diverge_claims(rows: list[dict], events: list[dict]) -> None:
    """The end record's validity claims are rewritten in the parsed copy only."""
    ended = next(e for e in events if e["event_type"] == "session_ended")
    validity = ended["payload"]["validity"]
    validity["integrity_ok"] = not validity["integrity_ok"]
    validity["duration_seconds"] = validity["duration_seconds"] - 0.5


CORRUPT_HASH = "0" * 64  # how inject_once(..., corrupt_hash=True) marks a bad anchor


def mark_withheld(row: dict) -> None:
    """Present a row the way the exporter presents a withheld one."""
    row["_withheld"] = True
    row.pop("payload_text", None)
    row["payload"] = {"withheld": "x"}


def row_with_bad_anchor(rows: list[dict], events: list[dict]) -> dict:
    bad = {e["payload"]["usage_sequence_number"] for e in events
           if e["event_type"] == "usage_event_anchored"
           and e["payload"].get("usage_event_sha256") == CORRUPT_HASH}
    return next(r for r in rows if r["sequence_number"] in bad)


def hide_mismatch(rows: list[dict], events: list[dict]) -> None:
    """Mark the row whose anchor does not match as withheld and drop its text."""
    mark_withheld(row_with_bad_anchor(rows, events))


def hide_mismatch_as_queue_row(rows: list[dict], events: list[dict]) -> None:
    """The same, with the row's own type relabelled to a withheld type."""
    row = row_with_bad_anchor(rows, events)
    row["event_type"] = "algorithm_armed"
    mark_withheld(row)


def hide_relabelled_checkpoint(rows: list[dict], events: list[dict]) -> None:
    """An intact checkpoint row relabelled and marked, in a package with no defect."""
    row = next(r for r in rows if r["event_type"] == "playback_checkpoint")
    row["event_type"] = "algorithm_armed"
    mark_withheld(row)


def queue_row_type_relabelled(rows: list[dict], events: list[dict]) -> None:
    """A genuinely withheld row whose own type is changed to another withheld type."""
    next(r for r in rows if r["event_type"] == "shuffle_requested")["event_type"] = "algorithm_armed"


def queue_row_session_forged(rows: list[dict], events: list[dict]) -> None:
    """A genuinely withheld row naming another shuffle session."""
    next(r for r in rows if r["event_type"] == "queue_generated")["shuffle_session_id"] = "FORGED"


def conceal_sessions(manifest: dict) -> None:
    """Say in the manifest that no session was revealed."""
    for session in manifest["sessions"]:
        session["revealed"] = False


def reveal_sessions(manifest: dict) -> None:
    """Say in the manifest that every session was revealed."""
    for session in manifest["sessions"]:
        session["revealed"] = True


def queue_rows_marked(rows: list[dict], events: list[dict]) -> None:
    """Both queue rows of a revealed session, marked as if still blinded."""
    for row in rows:
        if row["event_type"] in study_replay.WITHHELD_USAGE_TYPES:
            mark_withheld(row)


def garbled_queue_row_marked(rows: list[dict], events: list[dict]) -> None:
    """A queue row of a revealed session, marked as if its block were still blinded."""
    for row in rows:
        if row["event_type"] == "shuffle_requested":
            mark_withheld(row)


def assert_rejected(label: str, blob: bytes, *needles: str) -> None:
    """The package is rejected, and each named check is among its failures."""
    report = study_export.verify_package(blob)
    failed = [l for l in report.lines if l.startswith("[FAIL]")]
    support.check(label, not report.ok and all(any(n in l for l in failed) for n in needles),
                  "; ".join(failed))
    keep(f"tampered/{label}/export.zip", blob)
    keep(f"tampered/{label}/verify-report.txt", "\n".join(report.lines).encode())


def revealed_block_package(fx) -> bytes:
    """Three rated sessions, the block choice and the reveal, then export."""
    c = fx.client
    sessions = [harness.run_valid_session(fx, c, check_start=False) for _ in range(3)]
    status, body = c.post("/api/study/blocks/choice",
                          {"block": 1, "chosen_session_id": sessions[0]["session_id"]})
    support.check("block choice accepted", status == 200, f"http={status} {body if status != 200 else ''}")
    status, body = c.post("/api/study/blocks/reveal", {"block": 1})
    support.check("block reveal accepted", status == 200, f"http={status} {body if status != 200 else ''}")
    return harness.package_of(c)[0]


def case_lost_anchor_on_withheld_row():
    """An honest unscorable session whose lost anchor belongs to a queue row
    the exporter withholds. Its package must verify as an honest record."""
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        harness.setup_study(c)
        hits = inject_once(fx, "usage_event_anchored", usage_event_type="shuffle_requested")
        sid = harness.start_session(c)["session_id"]
        restore(fx)
        support.check("the shuffle_requested row's anchor is the one write that failed",
                      len(hits) == 1, f"hits={len(hits)}")
        listen_and_end(fx, c, 10)
        assert_unscorable("lost anchor on a withheld row", session_state(fx, sid), UNANCHORED)
        status, _body = c.post("/api/study/sessions/feedback",
                               {"session_id": sid, "answers": harness.ANSWERS})
        support.check("its answers are recorded and it stays unscorable",
                      status == 200 and session_state(fx, sid)["status"] == "unscorable",
                      f"http={status}")
        claims, report, usage, events = exported(fx, sid, "withheld-lost-anchor")
        anchored = {e["payload"]["usage_sequence_number"] for e in events
                    if e["event_type"] == "usage_event_anchored"}
        marked = [r for r in usage if r.get("_withheld")]
        support.check("the package marks two queue rows withheld, one with an anchor and one without",
                      len(marked) == 2 and sum(1 for r in marked if r["sequence_number"] in anchored) == 1,
                      str([(r["event_type"], r["sequence_number"] in anchored) for r in marked]))
        support.check("the verifier accepts it as an honest unscorable package",
                      report.ok and claims["status"] == "unscorable"
                      and claims["validity"]["integrity_problems"] == [UNANCHORED],
                      "; ".join(l for l in report.lines if "FAIL" in l))
    finally:
        shutdown_fixture_server(fx)


def case_export_rejects_unauthenticated_payloads():
    """Only ``payload_text`` is hashed. A parsed payload that differs from it
    must fail the package even when the outer checksums are recomputed."""
    fx = support.boot_fixture_server()
    try:
        harness.setup_study(fx.client)
        harness.start_session(fx.client)
        listen_and_end(fx, fx.client, 10)
        healthy = harness.package_of(fx.client)[0]
        support.check("the healthy package verifies before any change",
                      study_export.verify_package(healthy).ok, "")
    finally:
        shutdown_fixture_server(fx)

    section("parsed anchors, baselines and validity claims diverging from the hashed text")
    for label, edit in (("anchor", diverge_anchor), ("baseline", diverge_baseline),
                        ("claims", diverge_claims)):
        forged = tampered_package(healthy, edit)
        assert_rejected_for_divergence(label, healthy, forged, study_export.verify_package(forged))
        keep(f"tampered/{label}/export.zip", forged)

    section("an honest unscorable package, and a mismatched hash beside a lost anchor")
    fx = support.boot_fixture_server()
    c = fx.client
    try:
        harness.setup_study(c)
        sid = harness.start_session(c)["session_id"]
        inject_once(fx, "usage_event_anchored", corrupt_hash=True)
        start_encounter(c)
        checkpoint(c, 20.0)
        restore(fx)
        listen_and_end(fx, c, 10)
        assert_unscorable("mismatched hash", session_state(fx, sid), HASH_MISMATCH)
        honest = harness.package_of(c)[0]
    finally:
        shutdown_fixture_server(fx)
    report = study_export.verify_package(honest)
    support.check("the verifier rejects the honest mismatched-hash package, and its parsed "
                  "payloads agree with the hashed text", not report.ok
                  and diverged_sequences(honest) == []
                  and any("chain anchor" in l and "FAIL" in l for l in report.lines),
                  "; ".join(l for l in report.lines if "FAIL" in l))
    forged = tampered_package(honest, lambda rows, events: None)
    report = study_export.verify_package(forged)
    support.check("merely recomputing the outer checksums changes nothing",
                  not report.ok and any("chain anchor" in l and "FAIL" in l for l in report.lines)
                  and diverged_sequences(forged) == [],
                  "; ".join(l for l in report.lines if "FAIL" in l))
    forged = tampered_package(honest, lambda rows, events: diverge_claims(rows, events))
    report = study_export.verify_package(forged)
    support.check("a diverged claim in an unscorable package is rejected for the divergence too",
                  not report.ok and any(PAYLOAD_CHECK in l and "FAIL" in l for l in report.lines),
                  "; ".join(l for l in report.lines if "FAIL" in l))

    section("a mismatched hash cannot hide behind the withheld mark")
    withheld_rows = sum(1 for r in package_rows(healthy) if r.get("_withheld"))
    report = study_export.verify_package(healthy)
    support.check("the healthy package's genuinely withheld queue rows are still accepted",
                  report.ok and any("payload(s) withheld" in l for l in report.lines),
                  f"withheld rows={withheld_rows} " + "; ".join(l for l in report.lines if "FAIL" in l))

    forged = tampered_package(honest, hide_mismatch)
    report = study_export.verify_package(forged)
    lines = report.lines
    support.check("the package with the mismatched row hidden keeps its chain, its head and "
                  "its agreement with payload_text, and recomputes its checksums",
                  diverged_sequences(forged) == []
                  and any(l.startswith("[ok] study event chain intact") for l in lines)
                  and any(l.startswith("[ok] manifest chain head matches") for l in lines)
                  and not any("[FAIL] checksum" in l for l in lines))
    support.check("the verifier rejects it for the mislabelled row and the mismatched anchor",
                  not report.ok
                  and any("marked withheld" in l and "FAIL" in l for l in lines)
                  and any("chain anchor" in l and "FAIL" in l and "1 not matching" in l for l in lines),
                  "; ".join(l for l in lines if "FAIL" in l))
    keep("tampered/withheld/export.zip", forged)
    keep("tampered/withheld/verify-report.txt", "\n".join(lines).encode())
    assert_rejected("withheld-relabelled-type",
                    tampered_package(honest, hide_mismatch_as_queue_row), "marked withheld",
                    "1 not matching")
    assert_rejected("withheld-relabelled-row-in-healthy",
                    tampered_package(healthy, hide_relabelled_checkpoint), "marked withheld",
                    "1 not matching")
    # A row the exporter really withheld: its type and shuffle session are
    # still confirmed by its chain anchor, so neither can be rewritten.
    assert_rejected("withheld-queue-row-type-rewritten",
                    tampered_package(healthy, queue_row_type_relabelled), "marked withheld",
                    "1 not matching")
    assert_rejected("withheld-queue-row-session-forged",
                    tampered_package(healthy, queue_row_session_forged), "marked withheld",
                    "1 not matching")

    section("the manifest alone cannot reveal or conceal a session")
    assert_rejected("manifest-reveals-healthy",
                    tampered_package(healthy, lambda rows, events: None, reveal_sessions),
                    "manifest reveal state")
    fx = support.boot_fixture_server()
    try:
        harness.setup_study(fx.client)
        revealed = revealed_block_package(fx)
    finally:
        shutdown_fixture_server(fx)
    files = package_files(revealed)
    manifest = json.loads(files["manifest.json"])
    events = [json.loads(line) for line in files["study/events.ndjson"].decode().splitlines()]
    support.check("the revealed package has every session revealed and one chain reveal event each",
                  all(s["revealed"] for s in manifest["sessions"]) and len(manifest["sessions"]) == 3
                  and sum(1 for e in events if e["event_type"] == "algorithm_revealed") == 3
                  and not any(r.get("_withheld") for r in package_rows(revealed)),
                  str([(s["number"], s["revealed"]) for s in manifest["sessions"]]))
    support.check("the revealed package verifies as exported",
                  study_export.verify_package(revealed).ok, "")
    keep("revealed/export.zip", revealed)
    assert_rejected("revealed-manifest-conceals", tampered_package(
        revealed, lambda rows, events: None, conceal_sessions), "manifest reveal state")
    assert_rejected("revealed-concealed-queue-rows-hidden", tampered_package(
        revealed, queue_rows_marked, conceal_sessions), "manifest reveal state", "marked withheld",
        "not matching their anchor")
    assert_rejected("revealed-garbled-queue-row-hidden", tampered_package(
        revealed, garbled_queue_row_marked), "marked withheld", "1 not matching")
    support.check("a session's rows carry no playback_state events here, so the relabelling "
                  "attack is made on a checkpoint row instead",
                  not any(r["event_type"] == "playback_state" for r in package_rows(revealed)), "")
    assert_rejected("revealed-relabelled-checkpoint", tampered_package(
        revealed, hide_relabelled_checkpoint), "marked withheld", "1 not matching")


# --- SPEC-3: the numeric policy of historical and new sessions ----------------
#
# The comparison a session's thresholds are read under changed once: strictly
# at first, then inside the player's rounding margin. Each session names its
# policy in its hash-chained start record; a record without the marker was
# written by the previous source and is read strictly.

# The keys of a session_started payload as the previous source wrote it.
HISTORICAL_START_KEYS = [
    "attempt", "blind_code", "block", "context", "evidence_class", "number", "origin",
    "output", "output_detail", "position", "protocol_version", "slot_id", "usage_first_sequence"]
STRICT = study_replay.STRICT_NUMERIC_POLICY
TOLERANT = study_replay.TOLERANT_NUMERIC_POLICY
UNKNOWN_POLICY = "tolerant-thresholds/2"
BASE = {"t": {"duration_seconds": 95.0, "accumulated_exposure_seconds": 0.0}}


def previous_start_record(payload: dict) -> dict:
    """The previous source's start record: the same keys without the marker."""
    payload.pop(study_replay.NUMERIC_POLICY_KEY, None)
    return payload


def unknown_start_record(payload: dict) -> dict:
    payload[study_replay.NUMERIC_POLICY_KEY] = UNKNOWN_POLICY
    return payload


def start_record_hook(fx, mutate) -> None:
    """Rewrite the session_started payload just before it is stored, so the
    chain hashes the rewritten record exactly as another build would have
    written it."""
    store = fx.state.study.store
    real_append = store.append

    def append(kind, payload, **kw):
        return real_append(kind, mutate(dict(payload)) if kind == "session_started" else payload, **kw)

    store.append = append


def policy_rows(encounters: list[list[float]]) -> list[dict]:
    """Journal-shaped rows: one 95s track, one encounter per list of cumulative
    countable checkpoints."""
    rows: list[dict] = []
    for index, cumulative in enumerate(encounters):
        encounter = f"p{index}"
        rows.append({"event_type": "playback_started", "playback_encounter_id": encounter,
                     "track_id": "t", "payload": {}})
        for seconds in cumulative:
            rows.append({"event_type": "playback_checkpoint", "playback_encounter_id": encounter,
                         "track_id": "t", "payload": {"countable_seconds": seconds}})
    return rows


def transition_rows(fired: set[tuple[str, str]]) -> list[dict]:
    return [{"event_type": "playback_transition", "playback_encounter_id": encounter,
             "track_id": "t", "payload": {"transition": kind}} for encounter, kind in sorted(fired)]


def oracle(rows: list[dict], margin: float) -> set[tuple[str, str]]:
    """The contract rule written out once more for this file: a transition
    fires when the summed time reaches the threshold less ``margin``."""
    exposure = 0.0
    cumulative = 0.0
    fired: set[tuple[str, str]] = set()
    for row in rows:
        if row["event_type"] == "playback_started":
            cumulative = 0.0
        elif row["event_type"] == "playback_checkpoint":
            exposure += float(row["payload"]["countable_seconds"]) - cumulative
            cumulative = float(row["payload"]["countable_seconds"])
            encounter = row["playback_encounter_id"]
            if cumulative >= 30.0 - margin:
                fired.add((encounter, "meaningful_exposure"))
            if exposure >= 47.5 - margin:
                fired.add((encounter, "listened"))
                exposure = 0.0
    return fired


def rechain_package(blob: bytes, edit) -> bytes:
    """Rewrite study events' hashed ``payload_text`` and rebuild the chain and
    the envelope, so only the evidence itself can object to the edit."""
    files = package_files(blob)
    manifest = json.loads(files["manifest.json"])
    events = [json.loads(line) for line in files["study/events.ndjson"].decode().splitlines()]
    edit(events)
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
    files["manifest.json"] = study_export._json_bytes(manifest)
    files["study/events.ndjson"] = study_export._ndjson(events)
    return reseal(files)


def started_events(events: list[dict], session_id: str) -> list[dict]:
    return [e for e in events if e["event_type"] == "session_started" and e["session_id"] == session_id]


def set_marker(session_id: str, value):
    """A chain-rebuilding edit that writes ``value`` as a session's marker."""
    def edit(events: list[dict]) -> None:
        for event in started_events(events, session_id):
            payload = json.loads(event["payload_text"])
            if value is None:
                payload.pop(study_replay.NUMERIC_POLICY_KEY, None)
            else:
                payload[study_replay.NUMERIC_POLICY_KEY] = value
            event["payload_text"] = study_export._json_bytes(payload).decode()
    return edit


def failed_lines(report) -> list[str]:
    return [line for line in report.lines if line.startswith("[FAIL]")]


def case_numeric_policy_compatibility():
    section("which policy a session's start record selects")
    support.check("a start record without the marker is read under the strict policy the previous "
                  "source recorded under",
                  study_replay.session_numeric_policy({k: 1 for k in HISTORICAL_START_KEYS}) == STRICT
                  and study_replay.session_numeric_policy({}) == STRICT, "")
    support.check("each policy this build knows is selected by its own name",
                  all(study_replay.session_numeric_policy({"numeric_policy": p.name}) == p
                      for p in (STRICT, TOLERANT))
                  and STRICT.margin_seconds == 0.0
                  and TOLERANT.margin_seconds == EXPOSURE_TOLERANCE_SECONDS, "")
    support.check("a marker this build does not know is unsupported, never guessed",
                  study_replay.session_numeric_policy({"numeric_policy": UNKNOWN_POLICY}) is None
                  and study_replay.session_numeric_policy({"numeric_policy": "strict-thresholds/2"}) is None
                  and study_replay.session_numeric_policy({"numeric_policy": 2}) is None
                  and study_replay.session_numeric_policy({"numeric_policy": None}) == STRICT
                  and study_replay.session_numeric_policy(None) is None, "")
    support.check("the player records new sessions under the tolerant policy",
                  study_replay.CURRENT_NUMERIC_POLICY == TOLERANT.name, "")

    section("the same raw events under each policy: at, below and above both thresholds")
    low_meaningful = math.nextafter(30.0, 0.0)
    low_half = math.nextafter(47.5, 0.0)
    plan = [
        ("meaningful exposure at 30.0", [[30.0]], {"meaningful_exposure"}, {"meaningful_exposure"}),
        ("meaningful exposure one ulp below 30.0", [[low_meaningful]], set(), {"meaningful_exposure"}),
        ("meaningful exposure at 29.999999", [[29.999999]], set(), set()),
        ("listened at half, 47.5", [[47.5]], {"meaningful_exposure", "listened"},
         {"meaningful_exposure", "listened"}),
        ("listened one ulp below half: the historical session", [[low_half]],
         {"meaningful_exposure"}, {"meaningful_exposure", "listened"}),
        ("listened at 47.499999", [[47.499999]], {"meaningful_exposure"}, {"meaningful_exposure"}),
        ("listened above half, 47.500001", [[47.500001]], {"meaningful_exposure", "listened"},
         {"meaningful_exposure", "listened"}),
        # Each later encounter's checkpoints count from its own start.
        ("exposure accumulated across encounters: 30.0, then 17.5", [[30.0], [17.5]],
         {"meaningful_exposure", "listened"}, {"meaningful_exposure", "listened"}),
        ("exposure accumulated across encounters: 30.0, then 17.499999",
         [[30.0], [17.499999]], {"meaningful_exposure"}, {"meaningful_exposure"}),
        ("exposure accumulated across encounters: 30.0, then one ulp below 17.5",
         [[30.0], [math.nextafter(17.5, 0.0)]],
         {"meaningful_exposure", "listened"}, {"meaningful_exposure", "listened"}),
        ("exposure accumulated over three encounters: 20.0, 20.0, then 7.499999",
         [[20.0], [20.0], [7.499999]], set(), set()),
        ("exposure accumulated over three encounters: 20.0, 20.0, then 7.5",
         [[20.0], [20.0], [7.5]], {"listened"}, {"listened"}),
        ("a listen resets the cycle: 60.0, then a new encounter to 50.0", [[60.0], [50.0]],
         {"meaningful_exposure", "listened"}, {"meaningful_exposure", "listened"}),
        # After that listen 25.0 of a new encounter is not enough for another.
        ("after a listen, 25.0 of a new encounter is not enough", [[60.0], [25.0]],
         {"meaningful_exposure", "listened"}, {"meaningful_exposure", "listened"}),
    ]
    for label, encounters, strict_kinds, tolerant_kinds in plan:
        rows = policy_rows(encounters)
        strict_fired = {kind for _e, kind in oracle(rows, 0.0)}
        tolerant_fired = {kind for _e, kind in oracle(rows, EXPOSURE_TOLERANCE_SECONDS)}
        strict_replay = study_replay.replay_transitions(
            rows + transition_rows(oracle(rows, 0.0)), BASE, STRICT)
        tolerant_replay = study_replay.replay_transitions(
            rows + transition_rows(oracle(rows, EXPOSURE_TOLERANCE_SECONDS)), BASE, TOLERANT)
        support.check(f"{label}: strict {sorted(strict_fired)}, tolerant {sorted(tolerant_fired)}",
                      strict_fired == strict_kinds and tolerant_fired == tolerant_kinds
                      and {e[2] for e in strict_replay["expected"]} == strict_kinds
                      and {e[2] for e in tolerant_replay["expected"]} == tolerant_kinds
                      and strict_replay["agrees"] and tolerant_replay["agrees"],
                      json.dumps({"strict": sorted(strict_replay["expected"]),
                                  "tolerant": sorted(tolerant_replay["expected"]),
                                  "strict diff": [strict_replay["missing"], strict_replay["extra"]],
                                  "tolerant diff": [tolerant_replay["missing"], tolerant_replay["extra"]]}))
    def differs(encounters: list[list[float]]) -> bool:
        rows = policy_rows(encounters)
        return oracle(rows, 0.0) != oracle(rows, TOLERANT.margin_seconds)

    support.check("both thresholds are read differently only inside the rounding margin",
                  differs([[low_meaningful]]) and not differs([[29.999999]])
                  and differs([[low_half]]) and not differs([[47.499999]]), "")

    section("genuine disagreements are not hidden under either policy")
    for policy in (STRICT, TOLERANT):
        fired = oracle(policy_rows([[47.5]]), policy.margin_seconds)
        replay = study_replay.replay_transitions(
            policy_rows([[47.5]]) + transition_rows({item for item in fired if item[1] != "listened"}),
            BASE, policy)
        support.check(f"a missing listened transition is a mismatch under {policy.name}",
                      not replay["agrees"] and len(replay["missing"]) == 1
                      and replay["missing"][0][2] == "listened" and replay["extra"] == [],
                      json.dumps(sorted(map(list, replay["missing"]))))
        replay = study_replay.replay_transitions(
            policy_rows([[10.0]]) + transition_rows({("p0", "listened")}), BASE, policy)
        support.check(f"a listened transition after 10s is a mismatch under {policy.name}",
                      not replay["agrees"] and replay["missing"] == [] and len(replay["extra"]) == 1,
                      json.dumps(sorted(map(list, replay["extra"]))))
        # What the other policy's player wrote one ulp below half.
        other = TOLERANT if policy == STRICT else STRICT
        rows = policy_rows([[low_half]])
        replay = study_replay.replay_transitions(
            rows + transition_rows(oracle(rows, other.margin_seconds)), BASE, policy)
        differing = replay["extra"] if policy == STRICT else replay["missing"]
        support.check(f"transitions the {other.name} player wrote one ulp below half are a "
                      f"mismatch under {policy.name}, so no policy is substituted for another",
                      not replay["agrees"] and len(differing) == 1,
                      json.dumps({"missing": sorted(map(list, replay["missing"])),
                                  "extra": sorted(map(list, replay["extra"]))}))

    def recorded_session(position: float, tail: float | None = None,
                         fresh_cycle: bool = False) -> dict:
        """One encounter on a 95s track, checkpointed and ended at ``position``,
        then ten ordinary qualifying listens. The session is ended. With
        ``tail``, a second encounter on the same track follows whose whole
        interval is banked when it ends, with no checkpoint before. With
        ``fresh_cycle``, the track's accumulated exposure is set to zero
        before its encounter, and what it was is returned."""
        sid = harness.start_session(c)["session_id"]
        track, _ = current_track(c)
        set_duration(fx, track, 95.0)
        prior_exposure = 0.0
        if fresh_cycle:
            # The queue a session opens on follows the study's randomized
            # schedule, so the track differs between runs and may be one an
            # earlier session of this case already carried to 100 s of
            # accumulated exposure. Exposure accumulates across encounters
            # of one listening cycle, so the thresholds one encounter
            # reaches are only predictable from a known starting exposure.
            held = fx.state.listening.get(track)
            prior_exposure = held.accumulated_exposure_seconds
            fx.state.listening.set(
                dataclasses.replace(held, accumulated_exposure_seconds=0.0))
        encounter = start_encounter(c)
        seen = player_checkpoint(fx, c, position)["transitions"]
        end_encounter(c, "manual_change", position, False)
        if tail is not None:
            last = start_encounter(c)
            end_encounter(c, "manual_change", tail, False)
        next_track(c)
        for _ in range(10):
            qualifying_listen(c, 200.0)
            fx.clock.advance(200)
        ended = harness.end_session(c)
        start = stored_events(fx, sid, "session_started")[-1]
        journal = recorded_transitions(usage_of(fx, sid))
        return {"sid": sid, "track": track, "encounter": encounter, "seen": seen,
                "prior_exposure": prior_exposure,
                "tail": journal.get(last, []) if tail is not None else None,
                "ended": ended["validity"], "start": json.loads(start["payload_text"]),
                "policy": fx.state.study.sessions[sid].numeric_policy}

    def outcome(state: dict, session: dict) -> tuple:
        return (state["sessions"][session["sid"]]["status"],
                state["sessions"][session["sid"]]["problems"])

    fx = support.boot_fixture_server()
    c = fx.client
    try:
        harness.setup_study(c)
        section("a session whose start record has no marker, as the previous source wrote them")
        start_record_hook(fx, previous_start_record)
        legacy = recorded_session(47.5)
        restore(fx)
        support.check("its stored start record has exactly the previous source's keys, no marker",
                      sorted(legacy["start"]) == HISTORICAL_START_KEYS
                      and study_replay.NUMERIC_POLICY_KEY not in legacy["start"], json.dumps(legacy["start"]))
        support.check("the player fired both transitions at half, as the strict player also did",
                      legacy["seen"] == ["meaningful_exposure", "listened"], str(legacy["seen"]))
        support.check("the harness holds it under the strict policy and it ended scoreable",
                      legacy["policy"] == STRICT and legacy["ended"]["status"] == "awaiting_feedback"
                      and legacy["ended"]["integrity_problems"] == []
                      and legacy["ended"]["qualifying_listened"] == 11, json.dumps(legacy["ended"]))
        harness.rate(c, {"session_id": legacy["sid"]})

        section("a session recorded by this build")
        current = recorded_session(math.nextafter(47.5, 0.0), fresh_cycle=True)
        support.check("its stored start record names the tolerant policy inside the hashed text",
                      current["start"].get("numeric_policy") == TOLERANT.name
                      and sorted(current["start"]) == sorted(HISTORICAL_START_KEYS + ["numeric_policy"]),
                      json.dumps(current["start"]))
        support.check("one ulp below half, the player fired both transitions",
                      current["seen"] == ["meaningful_exposure", "listened"], str(current["seen"]))
        support.check("the harness holds it under the tolerant policy and it ended scoreable",
                      current["policy"] == TOLERANT and current["ended"]["status"] == "awaiting_feedback"
                      and current["ended"]["integrity_problems"] == []
                      and current["ended"]["qualifying_listened"] == 11, json.dumps(current["ended"]))
        harness.rate(c, {"session_id": current["sid"]})

        section("both sessions through a cold restart and one export")
        fx, cold = cold_restart_server(fx, "policy")
        c = fx.client
        support.check("each session is still held under its own policy after the restart",
                      fx.state.study.sessions[legacy["sid"]].numeric_policy == STRICT
                      and fx.state.study.sessions[current["sid"]].numeric_policy == TOLERANT, "")
        support.check("both survived the restart without a new problem",
                      [outcome(cold, legacy), outcome(cold, current)] == [("complete", []), ("complete", [])],
                      json.dumps({s["sid"]: cold["sessions"][s["sid"]] for s in (legacy, current)}))
        original_blob = harness.package_of(c)[0]
        claims, report, _usage, events = exported(fx, current["sid"], "policy")
        support.check("the package verifies on its own", report.ok, "\n".join(failed_lines(report)))
        notes = [line.strip() for line in report.lines if line.startswith("       ") and "numeric policy" in line]
        support.check("the verifier names strict for the historical session and tolerant for the new one",
                      len(notes) == 2
                      and any(line.startswith("session 1") and "strict-thresholds/1" in line for line in notes)
                      and any(line.startswith("session 2") and "tolerant-thresholds/1" in line for line in notes),
                      "\n".join(notes))
        exported_starts = {e["session_id"]: json.loads(e["payload_text"]) for e in events
                           if e["event_type"] == "session_started"}
        support.check("the exported start records are the stored ones",
                      exported_starts == {legacy["sid"]: legacy["start"], current["sid"]: current["start"]}, "")

        section("forged start records, chain rebuilt so only the evidence can object")
        forged = rechain_package(original_blob, set_marker(current["sid"], UNKNOWN_POLICY))
        assert_rejected("policy-unknown", forged, "numeric policy is supported")
        forged = rechain_package(original_blob, set_marker(current["sid"], None))
        # The player fired listened one ulp below half; the strict reading does
        # not expect it, so the recorded transition is extra.
        assert_rejected("policy-marker-removed", forged, "threshold transitions re-derived", "extra=1",
                        "recorded integrity outcome")
        forged = rechain_package(original_blob, set_marker(current["sid"], STRICT.name))
        report = study_export.verify_package(forged)
        support.check("a forged marker naming a known but wrong policy is still a mismatch",
                      not report.ok and any("extra=1" in line for line in failed_lines(report)),
                      "\n".join(failed_lines(report)))
        forged = rechain_package(original_blob, set_marker(legacy["sid"], TOLERANT.name))
        report = study_export.verify_package(forged)
        support.check("the historical session relabelled tolerant is accepted: at exactly half both "
                      "readings agree, so the label changes nothing that is scored",
                      report.ok, "\n".join(failed_lines(report)))

        section("a genuine missing transition, judged by the harness under each policy")
        for session, policy in ((legacy, STRICT), (current, TOLERANT)):
            held = fx.state.study.sessions[session["sid"]]
            dropped = [e for e in usage_of(fx, session["sid"]) if not (
                e["event_type"] == "playback_transition"
                and e["playback_encounter_id"] == session["encounter"]
                and e["payload"]["transition"] == "listened")]
            problems = fx.state.study._evidence_problems(held, dropped)
            replay = study_replay.replay_transitions(dropped, held.baselines, policy)
            support.check(f"without its listened transition the {policy.name} session is a replay mismatch",
                          REPLAY_MISMATCH in problems and len(replay["missing"]) == 1
                          and replay["extra"] == [], json.dumps(problems))

        section("a start record naming a policy this build cannot read")
        # One ulp below half, where the strict and tolerant readings differ, so
        # the check below can see whether the transitions are judged at all.
        start_record_hook(fx, unknown_start_record)
        unknown = recorded_session(math.nextafter(47.5, 0.0), fresh_cycle=True)
        restore(fx)
        support.check("the player applies its own margin and fires both transitions",
                      unknown["seen"] == ["meaningful_exposure", "listened"], str(unknown["seen"]))
        support.check("the session ends unscorable, naming the unsupported policy and no replay mismatch",
                      unknown["ended"]["status"] == "unscorable"
                      and unknown["ended"]["integrity_problems"] == [POLICY_UNSUPPORTED]
                      and unknown["policy"] is None, json.dumps(unknown["ended"]))

        section("a session still active when this build takes it over from the previous source")
        # Its start record has no marker. This build plays it under the strict
        # policy, exactly as the previous source would have, so what the player
        # writes is what the strict replay reads.
        start_record_hook(fx, previous_start_record)
        # The second encounter banks its whole interval when it ends, so it
        # exercises the player's end-of-encounter path as well as its
        # checkpoint path: exposure 47.49999999999999 plus the smallest
        # positive float stays one ulp below half.
        inflight = recorded_session(math.nextafter(47.5, 0.0), tail=5e-324, fresh_cycle=True)
        restore(fx)
        support.check("the player runs it under the strict policy at checkpoints: one ulp below "
                      "half fires meaningful_exposure only",
                      inflight["seen"] == ["meaningful_exposure"],
                      f"{inflight['seen']} track={inflight['track']} "
                      f"exposure before this session={inflight['prior_exposure']!r}")
        support.check("and at the end of an encounter: the interval banked there fires nothing more",
                      inflight["tail"] == [], str(inflight["tail"]))
        support.check("it is held under the strict policy and ends scoreable with ten qualifying listens",
                      inflight["policy"] == STRICT and inflight["ended"]["status"] == "awaiting_feedback"
                      and inflight["ended"]["integrity_problems"] == []
                      and inflight["ended"]["qualifying_listened"] == 10, json.dumps(inflight["ended"]))
        support.check("with no active session the player's margin is its own",
                      fx.state.study.threshold_margin() == TOLERANT.margin_seconds, "")

        section("four sessions after a cold restart and in one export")
        fx, cold = cold_restart_server(fx, "policy-after")
        c = fx.client
        sessions = (legacy, current, unknown, inflight)
        support.check("each keeps its policy and its outcome through the restart",
                      [(outcome(cold, s), fx.state.study.sessions[s["sid"]].numeric_policy) for s in sessions]
                      == [(("complete", []), STRICT), (("complete", []), TOLERANT),
                          (("unscorable", [POLICY_UNSUPPORTED]), None),
                          (("awaiting_feedback", []), STRICT)],
                      json.dumps({s["sid"]: cold["sessions"][s["sid"]] for s in sessions}))
        claims, report, _usage, _events = exported(fx, unknown["sid"], "policy-after")
        failures = failed_lines(report)
        # Two failures, both on that session: its policy is unsupported, and
        # its transitions are then not judged under any rule. Its end record
        # names no replay mismatch, so a third failure would mean the strict
        # or tolerant reading had been applied to it.
        support.check("the package is rejected only for the unsupported policy, by two failures on "
                      "that session; the other three sessions still verify",
                      not report.ok and len(failures) == 2
                      and all(line.startswith("[FAIL] session 3") for line in failures)
                      and "numeric policy is supported" in failures[0] and UNKNOWN_POLICY in failures[0]
                      and "threshold transitions re-derived" in failures[1],
                      "\n".join(failures))
        claims = {e["session_id"]: e["payload"] for e in _events
                  if e["event_type"] == "session_ended"}
        support.check("the session taken over in flight verifies as scoreable in the same package",
                      claims[inflight["sid"]]["status"] == "awaiting_feedback"
                      and claims[inflight["sid"]]["validity"]["qualifying_listened"] == 10,
                      str(claims[inflight["sid"]].get("status")))
        keep("policy/sessions.json", {
            "legacy": legacy, "current": current, "unknown": unknown, "inflight": inflight,
            "cold": cold})
    finally:
        shutdown_fixture_server(fx)


def live_versus_replay(steps: int, seed: int) -> tuple[dict, dict]:
    """Drive the live listening machine and journal what it fires, exactly as
    AppState does, then re-derive the transitions from those rows alone."""
    rng = random.Random(seed)
    durations = {"short": 12.0, "edge": 60.0, "a": 150.0, "b": 200.0, "c": 600.0}
    state = LibraryListening()
    rows: list[dict] = []

    def row(kind, encounter, payload):
        rows.append({"event_type": kind, "playback_encounter_id": encounter.encounter_id,
                     "track_id": encounter.track_id, "payload": payload})

    number = 0
    encounter = None
    for _ in range(steps):
        if encounter is None:
            number += 1
            track = rng.choice(list(durations))
            encounter = Encounter(f"e{number}", track, "q", 0.0, "2026-11-02T00:00:00+00:00", 0.0,
                                  rng.choice(["queue", "replay", "manual"]))
            row("playback_started", encounter, {})
        elif rng.random() < 0.55:
            seeked = rng.random() < 0.15
            position = (rng.uniform(0.0, durations[encounter.track_id]) if seeked
                        else max(0.0, encounter.last_position_seconds
                                 + rng.choice([0.0, 0.0, -3.0, 7.5, 15.0, 40.0])))
            encounter, transitions = apply_checkpoint(
                encounter, state, durations[encounter.track_id], float(number),
                position, playing=rng.random() > 0.1, seeked=seeked)
            row("playback_checkpoint", encounter, {
                "position": encounter.last_position_seconds,
                "countable_seconds": encounter.countable_seconds})
            for t in transitions:
                row("playback_transition", encounter, {"transition": t})
        else:
            natural = rng.random() < 0.25
            # No final position, the real stop, a stale position, or one behind.
            final = None if rng.random() < 0.4 else rng.choice([
                durations[encounter.track_id] if natural else encounter.last_position_seconds,
                encounter.last_position_seconds,
                max(0.0, encounter.last_position_seconds - rng.uniform(0.0, 5.0))])
            reason = ("natural_completion" if natural
                      else rng.choice(["manual_change", "app_exit", "brief_skip"]))
            encounter, transitions = live_end(
                encounter, state, durations[encounter.track_id], float(number),
                reason, natural, final_position_seconds=final)
            row("playback_ended", encounter, {
                "countable_seconds": encounter.countable_seconds, "reason": reason,
                "natural_end": natural})
            for t in transitions:
                row("playback_transition", encounter, {"transition": t})
            encounter = None
    replay = study_replay.replay_transitions(
        rows, {t: {"duration_seconds": d, "accumulated_exposure_seconds": 0.0} for t, d in durations.items()},
        study_replay.TOLERANT_NUMERIC_POLICY)
    live = {}
    for r in rows:
        if r["event_type"] == "playback_transition":
            live.setdefault(r["playback_encounter_id"], []).append((r["track_id"], r["payload"]["transition"]))
    return live, replay


def case_live_versus_replay_differential():
    """Seeded random listening, live machine against replay, must agree exactly."""
    rows = 0
    mismatches = []
    # Seeds 472 and 781 at 100 steps are the independent review's discoveries.
    # They lie inside the swept range; they are re-run only so that each one
    # is on record by name.
    for seed in range(1000):
        live, replay = live_versus_replay(steps=100, seed=seed)
        rows += sum(len(v) for v in live.values())
        if not replay["agrees"]:
            mismatches.append({"seed": seed, "missing": sorted(replay["missing"]),
                               "extra": sorted(replay["extra"])})
    keep("differential/mismatches.json", {"mismatches": mismatches[:20], "transition_rows": rows,
                                          "seeds": 1000, "steps": 100})
    support.check(f"live machine and replay agree on every transition ({rows} journaled transitions, "
                  "1000 seeded sequences of 100 steps)", not mismatches, json.dumps(mismatches[:3]))
    for seed in (472, 781):
        live, replay = live_versus_replay(steps=100, seed=seed)
        support.check(f"seed {seed}: agrees",
                      replay["agrees"] and sum(len(v) for v in live.values()) > 0, json.dumps(
                          {"missing": sorted(replay["missing"]), "extra": sorted(replay["extra"])}))
    live, replay = live_versus_replay(steps=100, seed=7)
    support.check("the differential exercises repeated tracks and fires transitions",
                  len(live) >= 2 and rows > 400, f"encounters with transitions={len(live)}")


CASES = [
    ("SPEC-3 repeated-track replay", case_repeated_track_replay),
    ("SPEC-3 thresholds at, below and above the boundary", case_threshold_boundaries),
    ("SPEC-3 tail exposure precision through the player", case_tail_exposure_precision),
    ("SPEC-3 live versus replay differential", case_live_versus_replay_differential),
    ("SPEC-3 numeric policy of historical and new sessions", case_numeric_policy_compatibility),
    ("SPEC-4 healthy control", case_healthy_control),
    ("SPEC-4 transient anchor write failure", case_transient_anchor_failure),
    ("SPEC-4 anchor never attempted", case_anchor_never_attempted),
    ("SPEC-4 transient baseline failure, late retry after restart", case_baseline_failure_late_retry_after_restart),
    ("SPEC-4 transient baseline failure, missing", case_baseline_failure_missing),
    ("SPEC-4 anchor hash mismatch", case_anchor_hash_mismatch),
    ("SPEC-4 lost anchor and hash mismatch in one session", case_lost_anchor_and_hash_mismatch),
    ("SPEC-4 recovery detects an edited journal", case_recovery_detects_edited_journal),
    ("SPEC-4 export rejects payloads the chain did not authenticate",
     case_export_rejects_unauthenticated_payloads),
    ("SPEC-4 lost anchor on a withheld row stays an honest package",
     case_lost_anchor_on_withheld_row),
]


def main() -> int:
    support.run_cases(CASES)
    return support.summary("evidence_path_test")


if __name__ == "__main__":
    sys.exit(main())
