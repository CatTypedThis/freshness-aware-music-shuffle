#!/usr/bin/env bash
# Named check "core": compile and test the Kotlin core through the interim probe.
# Safe to run unattended. Writes only under mobile/.local and mobile/tools/core-probe/build.
# About a minute once the dependencies are cached.
set -euo pipefail
cd "$(dirname "$0")/../.."
powershell -NoProfile -ExecutionPolicy Bypass -File mobile/tools/core_probe.ps1
