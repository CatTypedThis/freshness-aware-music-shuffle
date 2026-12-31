#!/usr/bin/env bash
# Named check "prototype": the Windows prototype's regression and flow suites.
# Safe to run unattended. Each suite boots its own server on a temporary data folder.
# Uses a fixture library, so no real music folder is read. Seconds to a couple of minutes.
# Runs every suite and reports each one, so one failure does not hide the others.
cd "$(dirname "$0")/../.." || exit 1
suites=(
  study_harness_test
  evidence_path_test
  journal_migration_test
  persistence_test
  layout_regression_test
  ticket15_regression_test
  e2e_flow_test
)
failed=()
for suite in "${suites[@]}"; do
  echo "== prototype/${suite}.py"
  if python "prototype/${suite}.py"; then
    echo "-- passed"
  else
    echo "-- FAILED"
    failed+=("$suite")
  fi
done
echo
if (( ${#failed[@]} == 0 )); then
  echo "prototype: all ${#suites[@]} suites passed"
  exit 0
fi
echo "prototype: FAILED ${#failed[@]} of ${#suites[@]}: ${failed[*]}"
exit 1
