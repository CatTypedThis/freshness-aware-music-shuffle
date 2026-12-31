"""Shared helpers for the prototype's test suites.

Keeps tests ISOLATED from the live server (port 8765) and the live data dir
(prototype/data). Each test boots its own server on a separate port with a
temp data dir, but scans the SAME real library the user listens to, so the
test exercises real track metadata without ever writing to the real journal.

This module exists because the e2e and regression tests previously hit the
live server and polluted the user's real listening journal with fake playback.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer

# Nothing run through this module may open the live data directory, whatever
# test file forgot to set the marker itself.
os.environ.setdefault("MUSIC_SHUFFLE_TEST_PROCESS", "1")

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(HERE, "app")
LIVE_PORT = 8765
LIVE_STATE_FILE = os.path.join(HERE, "data", "app_state.json")


def resolve_library_root() -> str:
    """Return the real library root the user listens to.

    Reads the live app_state.json (read-only) so the test scans the same
    library without writing to it. Falls back to DEFAULT_ROOT only if the
    live state file is absent or lacks a library_root.
    """
    # An explicit root needs no read of the live state file at all.
    if os.environ.get("MUSIC_LIBRARY_ROOT"):
        return os.environ["MUSIC_LIBRARY_ROOT"]
    sys.path.insert(0, APP_DIR)
    try:
        with open(LIVE_STATE_FILE, encoding="utf-8") as f:
            data = json.load(f)
        root = data.get("library_root")
        if root and os.path.exists(root):
            return root
    except (OSError, json.JSONDecodeError):
        pass
    from state import DEFAULT_ROOT  # noqa: E402
    return DEFAULT_ROOT


def pick_free_port(preferred: int) -> int:
    """Return a free port, preferring the given one. Never returns LIVE_PORT."""
    if preferred != LIVE_PORT and _is_free(preferred):
        return preferred
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def boot_isolated_server(port: int, library_root: str | None = None):
    """Boot an isolated test server on a temp data dir.

    Returns (base_url, server, state, tmp_dir). Caller must shut the server
    down and remove tmp_dir when done.
    """
    sys.path.insert(0, APP_DIR)
    from server import Handler  # noqa: E402
    from state import AppState  # noqa: E402

    if library_root is None:
        library_root = resolve_library_root()

    tmp = tempfile.mkdtemp(prefix="prototype_test_")
    st = AppState(data_dir=tmp, library_root=library_root)
    st.start()
    t0 = time.time()
    st.scan()
    print(f"[harness] scanned {len(st.tracks)} tracks from {library_root} "
          f"in {time.time()-t0:.1f}s (temp data dir: {tmp})")

    handler = type("H", (Handler,), {"state": st})
    actual_port = pick_free_port(port)
    srv = ThreadingHTTPServer(("127.0.0.1", actual_port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    time.sleep(0.4)
    base = f"http://127.0.0.1:{actual_port}"
    return base, srv, st, tmp


def shutdown_isolated_server(srv, st, tmp) -> None:
    srv.shutdown()
    st.close()
    try:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    except Exception:
        pass
