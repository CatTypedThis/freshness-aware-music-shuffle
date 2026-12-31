"""Participant-path check of the Study view without a browser (ticket 16).

Boots an isolated fixture server, then loads the real ``static/study.js`` in
Node over a minimal stand-in for the page and drives its own click and submit
handlers through ``study_ui_shim_check.mjs``: reviewing, correcting and
excluding a rated session, before and after a block is sealed. Needs Node 22+;
without it the check reports that it was skipped rather than passing.

This proves the handlers and the rendered controls. It does not prove layout
or a real browser's form behaviour; ``study_ui_check.py`` is the browser run.

Run:  python study_ui_shim_check.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

import study_test_support as support
from study_test_support import check, section

HERE = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    node = shutil.which("node")
    if not node:
        print("SKIPPED: this check needs Node 22+. The Study view's handlers were NOT driven.")
        return 0
    fx = support.boot_fixture_server()
    try:
        # The set-up form offers existing pools, so the check starts from a
        # study that is already preregistered on one.
        status, pool = fx.client.post("/api/pool", {"name": "Shim Check Pool"})
        check("fixture pool created", status == 200, f"status={status}")
        status, view = fx.client.post("/api/study/preregister", {"pool_id": pool["pool_id"]})
        check("study preregistered", status == 200, f"status={status}")
        result = subprocess.run(
            [node, os.path.join(HERE, "study_ui_shim_check.mjs"), fx.base,
             os.path.join(HERE, "app", "static", "study.js")],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
        )
        print(result.stdout.rstrip())
        if result.stderr.strip():
            print(result.stderr.rstrip())
        check("handler check process succeeded", result.returncode == 0,
              f"exit code {result.returncode}")
    finally:
        support.shutdown_fixture_server(fx)
    return support.summary("study_ui_shim_check")


if __name__ == "__main__":
    sys.exit(main())
