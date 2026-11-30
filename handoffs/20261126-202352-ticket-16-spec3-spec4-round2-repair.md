# Handoff: ticket 16, SPEC-3 and SPEC-4, round-2 repair of the two remaining gaps

Written 2026-11-26 20:24 (+08:00). Repo `G:\Music Shuffle App`, branch `main`, HEAD
`ef14c0540369f618e8118e05b82a05775d99ee7b`. Nothing staged, committed or pushed. No ticket
changed. Ticket 16 is **not** complete and this handoff does not claim it. C-006 was not
modified. Work stops here for independent review.

Scope: the two findings of
`C:\Users\dream\.agents\glm-delegation\evidence\music-shuffle-ticket16-20261123\spec3-4-independent-review-20261126\review.md`
(SPEC-3 numeric disagreement, SPEC-4 unauthenticated exported study payloads). SPEC-2,
SPEC-5, SPEC-6, UI and ticket-17 work were not touched.

## 1. Status

**Both findings are repaired in the working tree and verified on disposable state.** My own
run of the two-axis review workflow passed on its fourth pass (Standards 0 blocking,
Spec PASS). That is not the independent C-006 reviewer's acceptance.

Three things the reviewer should know first:

1. Finding 2 needed four review passes. Each of the first three found a real way around my
   previous fix (section 4). The repair is therefore larger than the original finding.
2. Edits were made **after** the passing pass (advisory items only, 115-line delta,
   `EV\final\gated-state-to-final.patch`). The whole battery was re-run afterwards, but that
   delta was not reviewed again.
3. One behaviour differs from the unrepaired baseline in a case the task did not name: an
   **active** session whose lost anchor belongs to a withheld queue row is now rejected at
   export (the baseline accepted it). See limit L1.

`EV` below is
`C:\Users\dream\.agents\glm-delegation\evidence\music-shuffle-ticket16-20261123\spec3-4-round2-20261126\`.

## 2. Attributable files and exact locations

Exact diff: `EV\final\repair-vs-baseline.patch` (1080 lines), built from
`EV\baseline\source-snapshot.zip` against `EV\final\source\source-snapshot.zip`.
Summary in `EV\final\changes.txt`.

| File | Change |
|---|---|
| `prototype/app/listening.py` | +27 -3. **Live player.** Exposure banked from the cumulative counter; threshold margin. |
| `prototype/app/study_replay.py` | +19 -5. Same margin on the replay side; per-track `exposure` in the result; short-track reset; `WITHHELD_USAGE_TYPES` now lives here. |
| `prototype/app/study_export.py` | +95 -20. Verifier only. |
| `prototype/app/study.py` | +3 -3. Imports `WITHHELD_USAGE_TYPES` from `study_replay`. `server.py` and `state.py` still import it from `study`. |
| `prototype/evidence_path_test.py` | +618 -8. |

Final sha256 prefixes: listening `9786f3a276c27cef`, study_replay `d6114149f9aa7f8a`,
study_export `0e183fff03e74b5a`, study `cc5c75dcaa2da5a1`, test `c440a53198c71739`. The
five working files were checked byte-identical to the final snapshot.

`journal.py` and `journal_migration_test.py` (the accepted SPEC-1 repair) are not in the
diff. `git status` before and after is identical apart from this handoff file; nothing
staged (`EV\baseline\status.txt`, `EV\final\status.txt`, both staged diffs empty).

| | Path |
|---|---|
| Before: HEAD, status, diffs, source | `EV\baseline\` (`head.txt`, `status.txt`, `diff-unstaged.patch`, `diff-staged.patch`, `source-snapshot.zip`, `source-manifest.json`, 75 files) |
| Comparison with the independent review's pin | `EV\baseline\compare-with-pinned.txt`: all 75 hashes identical, so no intervening changes |
| After | `EV\final\` (same set, plus the diff) |
| States reviewed in passes 1 to 4 | `EV\working\`, `working2\` to `working5\`; diffs and deltas in `EV\reviewed-round2\` to `reviewed-round5\` |

Snapshots exclude `prototype\data` and every `*.log` before any file is opened.

## 3. Confirmed causes, reproduced before any change

**SPEC-3** (`EV\repro-before\precision-probe-output.txt`, `precision-probe-results.json`,
`precision-export.zip`). The reviewer's probe, pointed at the baseline snapshot: first
encounter fires `meaningful_exposure` then `listened`; the second encounter fires `listened`
live and replay reports it as extra; the session ends `unscorable` with
`[replay_mismatch]` at 11 qualifying listens and stays so after cold restart and export.

Cause: two different float sums. Live added each position interval to exposure
(`22.5`). Replay added differences of the journaled cumulative counter
(`70.0 - 47.50000000000001 = 22.499999999999993`). `22.5 + 25.0` reaches 47.5;
`22.499999999999993 + 25.0` does not.

**SPEC-4** (`EV\repro-before\export-integrity-probe.txt`). The reviewer's probe on the
baseline: a checkpoint identity changed, its anchor's parsed payload changed to match, the
anchor's `payload_text` and the chain left alone, outer checksums recomputed.
`current repair modified ok: True`.

Cause: `verify_package` hashed `payload_text` for the chain but read the separate parsed
`payload` for anchors, baselines and claims, and never compared the two.

## 4. Policies chosen

**Numeric policy (SPEC-3).** Two parts, both in the live machine and the replay.

- *Accumulation.* Live now banks exposure as the change of the cumulative countable
  counter (`listening.py:193-204`), which is the only thing the journal carries. Replay
  performs the same subtraction on the same journaled values (`study_replay.py:128-131`).
  The two sums are therefore equal by construction, not within a tolerance.
- *Threshold.* Both compare through `reaches_threshold` (`listening.py:144-149`,
  `seconds >= threshold - 1e-9`), used for the 30 s meaningful-exposure rule and the
  listened rule on both sides (`listening.py:216`, `:240`; `study_replay.py:137`, `:142`).
  The margin exists because mirroring alone landed on the wrong side: with identical
  arithmetic the player stored `22.499999999999993` and then **stopped** firing `listened`
  for a listener who had heard exactly 47.5 s. That would have removed a legitimate
  transition instead of reproducing it. Rounding is about 1e-14 per banked interval at
  exposures up to 240 s, so 1e-9 s is far above it and far below anything audible. It
  admits a listen at most 1e-9 s short and cannot hide a mismatch, because both sides
  compare transition sets under the same rule.

A stored exposure value changes in its last bits: the live tail is now
`22.499999999999993`, where it was `22.5`.

**Authentication policy (SPEC-4).** In `verify_package`:

1. Every study payload consumed below is derived from the hash-chained `payload_text`
   (`_authenticated_payload`, `study_export.py:400`). A parsed `payload` that differs from
   it fails a named check (`study_export.py:471-478`).
2. A journal row skips the anchor check only if it is *legitimately withheld*
   (`_legitimately_withheld`, `:535`): marked, its session not revealed **on the chain**,
   of a withheld type, and its chain-authenticated anchor carries the same
   `usage_event_type` and `shuffle_session_id`. Any other marked row fails a named check
   and is judged in full.
3. Revealed state comes from the chain's `algorithm_revealed` events. A manifest flag that
   disagrees fails a named check (`:577-579`).
4. Exception: a marked queue row of an unrevealed session with **no anchor**
   (`_unanchored_queue_row`, `:547`) is not counted as mislabelled. It is still judged in
   full, and the anchor check admits it only in a session whose authenticated end record
   names `usage_event_unanchored`.

Rules 2 to 4 were not in the original finding. They came out of the review passes:

| Pass | Blocking finding on my own repair | Closed by |
|---|---|---|
| 1 | The unhashed `_withheld` mark alone switched off the anchor check | Rule 2 |
| 2 | Relabelling a row's `event_type` to a withheld type reopened it | Anchor confirms type and session |
| 2 | The manifest `revealed` flag is unhashed; flipping it concealed rows | Rule 3 |
| 3 | Rule 2 falsely rejected an honest unscorable package whose lost anchor is on a withheld row | Rule 4 |
| 4 | none | |

The unrepaired baseline accepts every forgery in that table.

## 5. Acceptance check to evidence

All values below were read from the retained artifacts in `EV\final\artifacts\`, not from
pass totals. Suite output: `EV\final\evidence_path_test.txt`, 250 passed, 0 failed.

| Required | Case (`evidence_path_test.py`) | Stored and exported values |
|---|---|---|
| Reproduction through the real player, journal, separate-process restart, export | `case_tail_exposure_precision` (`:465`), 26 checks | `precision\results.json`: checkpoints as specified; live tail `22.499999999999993` equals replay tail; second encounter `['listened']`; journal: 2 transitions then 1, 12 listened events on 11 tracks; end record `awaiting_feedback`, 11 qualifying, `integrity_ok: true`, problems `[]`; cold process `awaiting_feedback`; package 35 ok, 0 FAIL; after rating 35 ok, session `complete`. Export holds 92 study events, all parsed payloads equal to their hashed text |
| At, immediately below, immediately above both thresholds | `case_threshold_boundaries` (`:369`), 29 checks | `boundaries\checkpoints.json`: 30.0 fires, 29.999999 does not, 30.0000001 fires; 47.499999 does not then 47.5 fires; 47.500001 fires; 30 + 17.5 fires; one ulp below 47.5 fires by the margin; replay exposure bit-identical to live; 6 encounters each fire once; 14 listened events on 10 tracks; cold `awaiting_feedback`; package 35 ok |
| Once per encounter, accumulated exposure, short tracks | `case_repeated_track_replay` (`:248`), 16 checks, unchanged case | `spec3\replay.json`; package 35 ok |
| Seeds 472 and 781, 100 steps; not tuned to passing seeds | `case_live_versus_replay_differential` (`:1367`) | Sweep 1000 seeds x 100 steps: 10,115 transitions, 0 mismatches (`differential\mismatches.json`); both named seeds agree. Negative control on unrepaired code: both fail. Baseline also mismatches at seeds 1001551 and 2000939 of a decimal-step generator (`EV\final\probes\`) |
| Divergent parsed anchor, baseline, validity claim; checksums recomputed, chain intact | `case_export_rejects_unauthenticated_payloads` (`:1179`), 48 checks | `tampered\anchor` 3 FAIL (diverged sequence 9, and the anchor no longer matches), `tampered\baseline` 1 FAIL (sequence 8), `tampered\claims` 1 FAIL (sequence 77); in each, chain intact, head matches, every checksum passes |
| Mismatched hashes still rejected, with missing anchors present | `case_anchor_hash_mismatch` (`:797`), `case_lost_anchor_and_hash_mismatch` (`:893`), and the `honest` package in the export case | `hash-mismatch` 34 ok, 1 FAIL; `both-defects` 34 ok, 1 FAIL; `tampered\withheld`, `withheld-relabelled-type`: rejected for the mislabelled row and the mismatched anchor |
| Healthy and honest unscorable packages still accepted | `case_healthy_control`, the three anchor cases, the two baseline cases, new `case_lost_anchor_on_withheld_row` (`:1145`) | `healthy`, `spec3`, `anchor-failure`, `baseline-late`, `baseline-missing`, `withheld-lost-anchor`: 35 ok, 0 FAIL each. The new case: 63 rows, 62 anchors, two marked queue rows of which one has no anchor, end record `unscorable` `[usage_event_unanchored]` |
| Withheld mark, row type, shuffle session, manifest reveal flag cannot be forged | sections at `:1233` and `:1271`; real revealed block built through the fixture API (`revealed_block_package`, `:1133`) | `revealed\export.zip`: 3 sessions, 3 chain reveal events, accepted. 13 tampered packages rejected (`tampered\*\verify-report.txt`) |
| Transient anchor and baseline failures, cold restart | unchanged cases | as in the previous handoff; each package 35 ok |

Retained reviewer packages under the final verifier (`EV\final\spec-agent-probes\out\pkg_out.txt`):
healthy and spec3 accepted; anchor-failure, baseline-late, baseline-missing accepted as
honest unscorable; hash-mismatch, both-defects, recovery rejected with the same failure
sets as recorded with them. The reviewer's own two probes on the final source: the
precision probe's "defect present" assertion now fails (`EV\final\reviewer-precision-probe.on-repaired.txt`);
`modified ok: False`, `original ok: True`
(`EV\final\reviewer-export-probe.on-repaired.txt`).

## 6. Commands run and results

Every run was in a disposable copy of a snapshot under `%TEMP%\shuffle_round2_*`, with no
`data` directory, `MUSIC_SHUFFLE_TEST_PROCESS=1`, and an audit hook refusing any open
under `G:\Music Shuffle App\prototype\data`. Runners: `EV\tools\run_suite.py`,
`run_probe.py`, `run_isolated.py`.

| Command (cwd = disposable copy) | Final source | Unrepaired app code |
|---|---|---|
| `python evidence_path_test.py` | 250 passed, 0 failed (`EV\final\evidence_path_test.txt`) | 202 passed, 19 failed, then the case aborts (`EV\negative-control\evidence_path_test.final.txt`) |
| `python study_harness_test.py` | 347 passed, 0 failed | not run |
| `python journal_migration_test.py` | 36 passed, 0 failed | not run |
| `python persistence_test.py` | 20 passed, 0 failed | not run |
| `python layout_regression_test.py` | 7 passed, 0 failed | not run |
| Decimal-step differential, seeds 1000000+2000 x 200 steps and 2000000+2000 x 300 | 0 mismatches in 186,381 transitions | 1 mismatch in each (1001551, 2000939) |
| Full-precision differential, seeds 3000000+1000 x 150 | 0 in 22,826 | 0 as well: this generator cannot reach the defect and proves nothing by itself |
| Attack probes `x_probe2`, `x_probe3b`, `withheld_row_probe` | accepted 12, 3, 6 | accepted 17, 13, 18 |
| Genuine-package probe `p5` (revealed block, mixed, lost anchor on a withheld row before and after a later reveal) | all accepted | not run |

Every attack still accepted after the repair is one of: the package as exported; a no-op
control; or a rewrite of columns the exporter strips from a genuinely withheld row
(limit L3). The negative control aborts because the unrepaired replay module has no
`WITHHELD_USAGE_TYPES`; for the attacks after that point the before-evidence is the
probe column on the right.

Outputs: `EV\final\regressions\`, `EV\final\probes\`, `EV\final\spec-agent-probes\out\`,
`EV\negative-control\`, `EV\repro-before\`, `EV\repro-after\`.

## 7. Review workflow record

The `code-review` skill was run four times, each with two independent read-only
sub-agents on the pinned diff. Their probes are kept under
`EV\reviewed-round2\spec-agent-probes\`, `reviewed-round4\spec-agent-probes\`,
`reviewed-round5\spec-agent-probes\` and `EV\final\spec-agent-probes\pass4\`.

| Pass | Standards | Spec |
|---|---|---|
| 1 | 0 blocking, 8 advisory | 1 blocking (withheld mark), Finding 1 sound |
| 2 | 0 blocking, 7 advisory | 2 blocking (row type relabel; manifest reveal flag), Finding 1 sound |
| 3 | 0 blocking, 6 advisory | 1 blocking (false rejection of an honest package), Finding 1 sound |
| 4 | 0 blocking, 4 advisory | PASS. 23 genuine packages compared with the baseline; 222 forged variants: the repair rejects 118 the baseline accepted and accepts none the baseline rejected |

Taken after pass 4: STD-21 (one label), STD-22, STD-23 (test hook reuses `inject_once`),
STD-24 (named predicate, comment and check label). Left open on purpose: STD-14 (the
named-seed loop re-runs two seeds of the sweep so that each is on record by name).

Finding 1 was confirmed independently in each pass. The pass-4 Spec agent's own targeted
differential: baseline 11 mismatching seeds of 7,000, repaired 0 of 7,000 (252,109
transitions, per-track exposure bit-identical).

## 8. Failed attempts and my own mistakes

- **First Finding-1 attempt was wrong.** Mirroring the arithmetic alone made live and replay
  agree but stopped the player firing `listened` in the reproduction (10 qualifying
  listens instead of 11). Caught by my own test run before any review; led to the margin.
- **Three fixes of mine for Finding 2 were each incomplete** (section 4).
- My first version of the boundary test used encounter positions as if they were absolute
  exposure, and expected a distinct-track count that the data did not support.
- Two new cases compared a snapshot taken before ten ordinary listens with the whole
  session; three forgery assertions had wrong count needles, one case was a no-op, one
  relabelled a row type that these sessions never contain.
- I mislabelled two differential result files as "baseline" after running them on repaired
  source. Corrected; the present files are from baseline runs.
- I reran three of the pass-3 agent's probes with the wrong argument order and invalid
  results. Those outputs were deleted; `p7`, `p11`, `p13` were rerun only by the pass-4
  agent.
- Several patch scripts failed on quoting or on text that did not match. None wrote
  anything when they failed.
- A reviewer probe (`x_probe2.py`, variants U2, U2b, U2c) never writes its edited rows
  back, so its "ACCEPTED" lines are the untouched package. The pass-4 agent reached the
  same conclusion. `EV\final\spec-agent-probes\withheld_row_probe.py` is the corrected
  version.

## 9. Remaining limits and open risks

None of these is a route to a scored result, as far as I and the review axes traced.

1. **L1, behaviour change outside the named cases.** An active, not-ended session with a
   lost anchor on a withheld queue row is now rejected at export; the baseline accepted it.
   A lost anchor on an ordinary row of an active session was already rejected, so the
   verifier is now consistent. It clears when the session ends unscorable. The pass-4 Spec
   agent expects this to be seen if anyone exports mid-session after a transient write
   failure, and suggests a small verifier-robustness ticket together with L2 and L6. No
   ticket was created.
2. **L2, pre-existing.** A session excused for a lost anchor accepts extra unanchored rows
   of inert types, and inert rewrites of the lost row itself. The baseline accepts the
   unmarked form. Anything that changes a count or a transition is rejected.
3. **L3, inherent to blinding.** The exporter strips the hashed payload of a withheld row,
   so its `queue_revision`, timestamp, `payload_text` and parsed payload cannot be checked.
4. **L4, outside both findings.** `design.json` and manifest fields other than the reveal
   flag are not chain-anchored.
5. **L5, pre-existing.** `summarize` reads 30 s strictly for `brief_skips`, while both
   threshold checks use the margin. Live and verifier share the function, so they agree.
6. **L6, pre-existing.** The verifier raises instead of reporting on some malformed rows
   (for example an appended `playback_ended` row without an encounter id). Fewer inputs
   than at baseline.
7. **L7, pre-existing.** Live reads the track duration at each checkpoint; replay uses the
   baseline duration. A duration change inside a session could make them disagree. Not
   reproduced.
8. `Encounter.paused` is never set by the app; the pure-module divergence noted by the
   reviewer stands as a boundary.
9. **Not run, by the safety rules:** `server_smoke.py`, `e2e_flow_test.py`,
   `ticket15_regression_test.py` (all resolve or target live state), any browser check, any
   foreground application. The live-player change is covered by the synthetic suite, the
   differentials and the API cases only.
10. No genuine listening, no algorithm result, no claim about live files. Live-file
    fingerprint checks in the isolated copies cover zero files.
11. The post-gate delta (item 2 of section 1) is tested but not reviewed.

Observations versus hypotheses, per the delegation README: L1 to L3 and L5 are observed
on synthetic packages. L4 and L6 were observed by the review agents, not by me. L7 is a
hypothesis from reading code.

## 10. Independent review guide

Start with `EV\final\repair-vs-baseline.patch`, then `EV\final\gated-state-to-final.patch`
for what changed after the passing pass. Line numbers are the final files.

1. `prototype/app/listening.py:138-149` and `:185-204`, `:216`, `:240`. The whole live
   change. Check that nothing is banked when `countable_seconds` does not move, and that
   the margin is the only change to the two comparisons.
2. `prototype/app/study_replay.py:128-150` against the above. The two sides must perform
   the same subtraction and call the same helper. `:178-185` short-track reset, `:207`
   the new `exposure` field.
3. `prototype/app/study_export.py:400-478`. Payload derivation and the divergence check.
   `:535-562` the two withheld predicates. `:566-640` the session loop: reveal state from
   the chain, the `judged` set, the mislabelled condition, the anchor check.
4. `prototype/app/study.py:49`, `:63`. The constant move.
5. `prototype/evidence_path_test.py`: `case_threshold_boundaries` (`:369`),
   `case_tail_exposure_precision` (`:465`), `case_lost_anchor_on_withheld_row` (`:1145`),
   `case_export_rejects_unauthenticated_payloads` (`:1179`), forgery helpers `:952-1143`,
   differential (`:1367`). To re-run: `python EV\tools\run_suite.py EV\final\source\source-snapshot.zip evidence_path_test.py <out.txt>`.

Suggested independent checks: rebuild the reproduction and read the tail values; run the
differential on new seeds with decimal step sizes (full-precision steps do not reach the
defect); forge a package with a relabelled row type or a flipped manifest reveal flag and
confirm rejection; build an honest package with a lost anchor on a withheld row and
confirm acceptance; decide whether L1 is acceptable before genuine sessions.

## 11. Next action

Independent review of this slice against section 10. I have not created any ticket; L1,
L2 and L6 are candidates if the reviewer agrees.

Suggested skills for the receiving agent: `code-review` (two-axis, on
`EV\final\repair-vs-baseline.patch`), then the SPEC-2 block-completion repair as its own
bounded slice if this one is accepted.
