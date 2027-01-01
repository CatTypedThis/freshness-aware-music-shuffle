#!/usr/bin/env bash
# Named check "validation": replay the saved shuffle validation fixtures and
# inspect the reviewed M1 run. Safe to run unattended. Reads only, writes nothing.
# Seconds.
set -euo pipefail
cd "$(dirname "$0")/../.."
python -m validation.replay --all
python mobile/tools/inspect_m1.py --result validation/runs/av3-m1-scoped-history/m1.json --fixtures validation/fixtures/portable-v3 --require-scoped-history
