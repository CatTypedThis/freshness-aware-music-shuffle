# 17 — Test isolation and state hygiene

Delivery lane: GLM execution
Readiness: complete; historical work, no action requested
User participation: No action requested; execution is complete

Status: resolved
Parent: 09-build-windows-validation-prototype.md

## Context

During validation of the Windows prototype (issue 09), the e2e and regression
test suites (`e2e_flow_test.py`, `ticket15_regression_test.py`) were run
against the **live** server on port 8765, which uses the real data directory
`prototype/data/`. Because they hit the live HTTP API, their fake playback
events were written into the user's real listening journal and `app_state.json`.

This corrupted validation data in three user-visible ways:

1. A pool named **"E2E Test Pool"** (all 2,429 tracks) appeared in the Pools
   view, created by the e2e test.
2. Three tracks showed **exposure/listened state the user never earned**:
   - `t_2a5caf02a8` — 50s fake exposure (test-only, never really played)
   - `t_39e9758130` — 35s fake exposure from the regression test
   - `t_3d282fc2156` — 35s fake exposure + a fake "favorite" preference
     (the user later genuinely listened to this one and reverted the pref,
     so its state was a mix of test and real data)
3. The contamination undermined trust in the freshness badges, which is the
   whole point of the validation prototype.

The root cause was not the listening logic — it was test hygiene. The e2e
test had an isolated `--start` path (temp data dir, separate port) but it
was opt-in; the default path called the live server. The regression test had
no isolation path at all.

## Resolution

- **State rebuild.** Wrote `rebuild_clean_state.py`, which replays only the
  genuine journal events (everything except the two test bursts at sequence
  numbers #47–84) through the actual listening state machine and writes the
  result back to `app_state.json`. The test-only tracks were dropped; the
  E2E Test Pool was dropped; the mixed-use tracks were reset to exactly what
  real listening produced. Backups saved as
  `data/app_state.json.bak-before-test-cleanup` and
  `data/usage_journal.db.bak-before-test-cleanup`. The journal DB itself was
  left untouched as an append-only audit log.

- **Test harness.** Added `test_harness.py` with `boot_isolated_server()` /
  `shutdown_isolated_server()`. Both test suites now ALWAYS boot an isolated
  server on a temp data dir, scanning the real library (root resolved
  read-only from the live state file) so they exercise real metadata without
  touching the real journal. Both suites refuse to run against port 8765.

- **Verification.** e2e 40/40 and regression 5/5 pass against isolated
  instances. The live journal stayed at 199 events across both test runs —
  the isolation holds.

## Lesson

Any test that exercises a stateful system must own its data directory. An
opt-in isolation flag is not enough; isolation must be the default and the
live path must be refused, not merely avoided. This applies to the Android
MVP too: instrumented tests on-device must use an isolated database, never
the user's real listening history.
