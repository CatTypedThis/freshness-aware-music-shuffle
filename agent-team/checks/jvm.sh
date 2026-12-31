#!/usr/bin/env bash
# Named check "jvm": the unit tests of the :core and :sharedUi modules.
# Safe to run unattended. Writes only inside the repo. Minutes.
# Needs the Android SDK prepared (mobile/.local/env.json). Until then it exits with code 2.
set -euo pipefail
cd "$(dirname "$0")/../.."
powershell -NoProfile -ExecutionPolicy Bypass -Command "& ./mobile/tools/build.ps1 -Tasks @(':core:jvmTest',':sharedUi:jvmTest')"
