"""Headless browser check of the participant screens (ticket 16).

Boots an isolated fixture server, then drives the real Study view in a
headless Edge window (no visible browser) through ``study_ui_check.mjs``:
the whole participant flow is clicked through, and after every step before a
reveal the rendered page is scanned for anything that could unblind a session.

Needs Node 22+ (for the built-in WebSocket) and Microsoft Edge. If either is
missing the check reports that it was skipped rather than pretending to pass.

Run:  python study_ui_check.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

import study_test_support as support
from study_test_support import check, live_data_fingerprint, section

HERE = os.path.dirname(os.path.abspath(__file__))
EDGE_CANDIDATES = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)


def find_edge() -> str | None:
    for candidate in EDGE_CANDIDATES:
        if os.path.isfile(candidate):
            return candidate
    return shutil.which("msedge") or shutil.which("msedge.exe")


def main() -> int:
    before = live_data_fingerprint()
    node = shutil.which("node")
    edge = find_edge()
    if not node or not edge:
        print("SKIPPED: this check needs Node and Microsoft Edge "
              f"(node={'found' if node else 'missing'}, edge={'found' if edge else 'missing'}). "
              "The participant screens were NOT exercised in a browser.")
        return 0

    fx = support.boot_fixture_server()
    try:
        # The set-up form offers existing pools; the participant creates it in
        # the Pools tab, which is outside what this check drives.
        status, _pool = fx.client.post("/api/pool", {"name": "UI Check Pool"})
        check("fixture pool created", status == 200)
        result = subprocess.run(
            [node, os.path.join(HERE, "study_ui_check.mjs"), fx.base, edge],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
        )
        print(result.stdout.rstrip())
        if result.stderr.strip():
            print(result.stderr.rstrip())
        check("browser check process succeeded", result.returncode == 0,
              f"exit code {result.returncode}")
    finally:
        support.shutdown_fixture_server(fx)

    section("Live data after the browser check")
    after = live_data_fingerprint()
    check("live data is byte-for-byte unchanged", before == after)
    return support.summary("study_ui_check")


if __name__ == "__main__":
    sys.exit(main())
