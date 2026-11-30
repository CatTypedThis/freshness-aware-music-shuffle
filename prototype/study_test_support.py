"""Isolated, disposable fixtures for the scored-session harness tests (ticket 16).

Everything here is built so a test can never touch the user's real evidence:

- servers boot on an OS-assigned ephemeral port, so port 8765 (live) is never a
  candidate and the live server is never a target;
- every server owns a fresh temp data dir (journal, state file, study store);
- the library is an in-memory fixture of fake tracks whose file paths do not
  exist, so no music file is read, copied, or modified;
- importing this module marks the process as a test process, which makes
  AppState refuse to open the live data directory at all; and
- ``live_data_fingerprint`` hashes the real data files so a suite can prove
  they were byte-for-byte untouched before and after it ran.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(HERE, "app")
LIVE_DATA_DIR = os.path.normcase(os.path.realpath(os.path.join(HERE, "data")))
LIVE_PORT = 8765

# Mark this process as a test process before any app module is imported.
os.environ["MUSIC_SHUFFLE_TEST_PROCESS"] = "1"
sys.path.insert(0, APP_DIR)

_passed = 0
_failed = 0
_failures: list[str] = []


# --- Time -------------------------------------------------------------------

class FakeClock:
    """Deterministic replacement for the wall clock and monotonic clock.

    ``advance`` moves both together (normal time passing). ``advance_wall`` and
    ``advance_mono`` move one side only, to reproduce a clock anomaly.
    """

    def __init__(self, start: datetime | None = None) -> None:
        self.wall = start or datetime(2026, 11, 2, 9, 0, 0, tzinfo=timezone.utc)
        self.mono = 10_000.0

    def utc_now(self) -> datetime:
        return self.wall

    def monotonic(self) -> float:
        return self.mono

    def advance(self, seconds: float) -> None:
        self.wall = self.wall + timedelta(seconds=seconds)
        self.mono += seconds

    def advance_wall(self, seconds: float) -> None:
        self.wall = self.wall + timedelta(seconds=seconds)

    def advance_mono(self, seconds: float) -> None:
        self.mono += seconds


# --- Library fixture --------------------------------------------------------

def fixture_tracks(n: int = 60):
    """Fake tracks with varied durations; the first two are shorter than 30s.

    No file at ``file_path`` exists, so nothing can ever be read from disk.
    """
    from library import ScannedTrack

    tracks = []
    for i in range(n):
        if i < 2:
            duration = 12.0 + 5.0 * i  # below the 30s minimum
        else:
            duration = 150.0 + 20.0 * (i % 8)  # 150s .. 290s
        tracks.append(ScannedTrack(
            track_id=f"t_fix_{i:04d}",
            file_signature=f"fixture-signature-{i:04d}",
            container="mp3",
            duration_seconds=duration,
            title=f"Fixture Track {i:03d}",
            artist=f"Artist {i % 12:02d}",
            album=f"Album {i % 30:02d}",
            track_number=i + 1,
            disc_number=1,
            has_artwork=False,
            byte_size=1_000_000 + i,
            file_path=f"X:/nonexistent-fixture/track_{i:04d}.mp3",
        ))
    return tracks


# --- HTTP client ------------------------------------------------------------

class Client:
    """Minimal JSON client that records every response body for leak scans."""

    def __init__(self, base: str) -> None:
        self.base = base
        self.history: list[tuple[str, str, int, str]] = []

    def call(self, path: str, method: str = "GET", body: dict | None = None,
             raw: bool = False, timeout: int = 120):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"{self.base}{path}", data=data, method=method,
            headers={"Content-Type": "application/json"} if data else {},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status, payload, headers = resp.status, resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as err:
            status, payload, headers = err.code, err.read(), dict(err.headers)
        text = payload.decode("utf-8", errors="replace")
        self.history.append((method, path.split("?")[0], status, text))
        if raw:
            return status, payload, headers
        try:
            return status, json.loads(text) if text else None
        except json.JSONDecodeError:
            return status, text

    def get(self, path: str, **kw):
        return self.call(path, "GET", None, **kw)

    def post(self, path: str, body: dict | None = None, **kw):
        return self.call(path, "POST", body or {}, **kw)

    def response_text(self) -> str:
        return "\n".join(entry[3] for entry in self.history)


# --- Isolated server --------------------------------------------------------

class FixtureServer:
    def __init__(self, base, srv, state, tmp, clock) -> None:
        self.base = base
        self.srv = srv
        self.state = state
        self.tmp = tmp
        self.clock = clock
        self.client = Client(base)

    @property
    def data_dir(self) -> str:
        return self.tmp


def make_state(data_dir: str, clock=None, tracks=None, evidence_class: str = "synthetic"):
    """Build an AppState on ``data_dir`` with the fixture library injected.

    No scan is performed. Passing the live data dir raises, by design.
    """
    from state import AppState

    st = AppState(data_dir=data_dir, library_root="X:/nonexistent-fixture",
                  clock=clock, evidence_class=evidence_class)
    if tracks is not None:
        st.tracks = {t.track_id: t for t in tracks}
    return st


def boot_fixture_server(clock: FakeClock | None = None, tracks=None,
                        evidence_class: str = "synthetic", data_dir: str | None = None,
                        start: bool = True) -> FixtureServer:
    """Boot an isolated server on an ephemeral port with a temp data dir."""
    from server import Handler

    clock = clock or FakeClock()
    tmp = data_dir or tempfile.mkdtemp(prefix="shuffle_study_test_")
    st = make_state(tmp, clock=clock, tracks=tracks if tracks is not None else fixture_tracks(),
                    evidence_class=evidence_class)
    if start:
        st.start()
    handler = type("FixtureHandler", (Handler,), {"state": st})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    if port == LIVE_PORT:
        srv.server_close()
        raise AssertionError("refusing to bind the live port")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    time.sleep(0.25)
    return FixtureServer(f"http://127.0.0.1:{port}", srv, st, tmp, clock)


def restart_fixture_server(fx: FixtureServer, before_boot=None) -> FixtureServer:
    """Stop the server and boot a new process-equivalent on the same data dir.

    AppState is rebuilt from disk exactly as a real restart would rebuild it;
    the fixture library is re-injected the way a cached track index would be.
    ``before_boot(data_dir)`` runs while everything is closed, to reproduce
    damage a crash could do to the on-disk cache.
    """
    tracks = list(fx.state.tracks.values())
    evidence = fx.state.evidence_class
    data_dir = fx.data_dir
    shutdown_fixture_server(fx, remove=False)
    if before_boot is not None:
        before_boot(data_dir)
    return boot_fixture_server(clock=fx.clock, tracks=tracks, evidence_class=evidence,
                               data_dir=data_dir)


def shutdown_fixture_server(fx: FixtureServer, remove: bool = True) -> None:
    fx.srv.shutdown()
    fx.srv.server_close()
    fx.state.close()
    if remove:
        shutil.rmtree(fx.tmp, ignore_errors=True)


# --- Live-state proof -------------------------------------------------------

def live_data_fingerprint() -> dict[str, tuple[str, int, int]]:
    """sha256, size and mtime of every file in the live data dir (read-only)."""
    out = {}
    if not os.path.isdir(LIVE_DATA_DIR):
        return out
    for name in sorted(os.listdir(LIVE_DATA_DIR)):
        path = os.path.join(LIVE_DATA_DIR, name)
        if not os.path.isfile(path):
            continue
        stat = os.stat(path)
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
        out[name] = (digest.hexdigest(), stat.st_size, stat.st_mtime_ns)
    return out


# --- Playback driver (mirrors the frontend's calls) -------------------------

def start_encounter(c: Client, source: str = "queue") -> str:
    status, data = c.post("/api/encounter/start", {"source": source})
    return data.get("encounter_id") if status == 200 else ""


def checkpoint(c: Client, position: float, playing: bool = True, seeked: bool = False) -> None:
    c.post("/api/encounter/checkpoint",
           {"position": position, "playing": playing, "seeked": seeked})


def end_encounter(c: Client, reason: str, position: float, natural_end: bool = False) -> None:
    c.post("/api/encounter/end", {"reason": reason, "natural_end": natural_end,
                                  "position": position})


def listen_to_current(c: Client, position: float, natural_end: bool = True) -> None:
    """Play the current queue track from 0 to ``position``, then end it."""
    start_encounter(c)
    checkpoint(c, position * 0.5)
    end_encounter(c, "natural_completion" if natural_end else "manual_change",
                  position, natural_end)


def brief_skip(c: Client, position: float = 8.0) -> None:
    start_encounter(c)
    end_encounter(c, "brief_skip", position, False)


def next_track(c: Client) -> None:
    c.post("/api/queue/next", {})


def qualifying_listen(c: Client, position: float = 200.0) -> None:
    """One full listen of the current queue track, then advance the queue."""
    listen_to_current(c, position)
    next_track(c)


# --- Checks -----------------------------------------------------------------

def check(label: str, ok: bool, detail: str = "") -> None:
    global _passed, _failed
    status = "ok" if ok else "FAIL"
    print(f"  [{status}] {label}" + (f"  ({detail})" if detail else ""))
    if ok:
        _passed += 1
    else:
        _failed += 1
        _failures.append(label)


def section(title: str) -> None:
    print(f"\n=== {title} ===")


def run_cases(cases: list[tuple[str, object]]) -> None:
    """Run each case in isolation; an exception counts as one failure."""
    global _passed, _failed
    for name, fn in cases:
        print(f"\n--- {name} ---")
        before_p, before_f = _passed, _failed
        try:
            fn()
        except Exception as err:  # noqa: BLE001 - a crashed case is a failed case
            import traceback
            traceback.print_exc()
            _failed += 1
            _failures.append(f"{name}: raised {type(err).__name__}: {err}")
        if _failed == before_f:
            print(f"--- {name}: passed ({_passed - before_p} checks) ---")
        else:
            print(f"--- {name}: FAILED ---")


def summary(suite: str) -> int:
    print(f"\n{suite}: {_passed} passed, {_failed} failed.")
    for item in _failures:
        print(f"  FAILED: {item}")
    return 1 if _failed else 0
