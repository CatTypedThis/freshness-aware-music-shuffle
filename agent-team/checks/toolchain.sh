#!/usr/bin/env bash
# Named check "toolchain": is the Android toolchain ready?
# Runs the project's read-only inventory. Reads only, though it may start the adb server.
# Seconds. Fails until issue #16 is fixed, because the setup script reports the
# installed Android SDK as missing.
set -uo pipefail
cd "$(dirname "$0")/../.."
powershell -NoProfile -ExecutionPolicy Bypass -File mobile/tools/bootstrap.ps1 -CheckOnly
