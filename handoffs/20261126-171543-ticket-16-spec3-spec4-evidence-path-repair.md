# Handoff: ticket 16, SPEC-3 and SPEC-4 scored-session evidence path repair

Written 2026-11-26 17:15 (+08:00). Repo `G:\Music Shuffle App`, branch `main`, HEAD
`ef14c0540369f618e8118e05b82a05775d99ee7b`. Nothing staged, committed or pushed. No
ticket changed. Ticket 16 is **not** complete and this handoff does not claim it.

Scope was SPEC-3 and SPEC-4 only, from
`C:\Users\dream\.agents\glm-delegation\evidence\music-shuffle-ticket16-20261123\spec-review.md`.
SPEC-2, SPEC-5, SPEC-6 and ticket-17 work were not touched.

## 1. Status in one paragraph

Both findings are repaired in the working tree and verified on disposable state, and
both review axes of the two-axis code review passed with zero blocking findings on
their second pass. That is my own run of the review workflow with sub-agents, not the
independent C-006 reviewer's acceptance. Four limits remain open and are listed in
section 8; none is a route to a scored result, as far as I and the review axes traced.

## 2. Files attributable to this repair

Evidence root (called `EV` below):
`C:\Users\dream\.agents\glm-delegation\evidence\music-shuffle-ticket16-20261123\spec3-4-repair-20261126\`

Exact attributable diff: `EV\repair-vs-baseline.patch` (1187 lines), built from
`EV\baseline\source-snapshot.zip` against `EV\final\source\source-snapshot.zip`. Summary
in `EV\changes.txt`.

| File | Change |
|---|---|
| `prototype/app/study_replay.py` | +68 -3. Replay fires each transition once per encounter; resets exposure only on a fired qualifying listen; advances on an end only when countable time moved; new pure `evidence_problems()`. |
| `prototype/app/study.py` | +75 -16. Anchors and baselines carry their study-chain position; integrity uses `evidence_problems()`; startup re-judgement of ended sessions; shared `_demote()`; scorecard unanchored count derived from evidence. |
| `prototype/app/study_export.py` | +42 -11. Verifier checks recorded outcome against the package's own evidence; lost anchors and replay disagreement are accepted only in a session recorded unscorable for them; a hash mismatch is never accepted. |
| `prototype/app/listening.py` | +5 -2. **Live player, one operator.** `end_encounter` evaluates thresholds only when the stop position is ahead of the last checkpoint (see section 4). |
| `prototype/evidence_path_test.py` | New, 810 lines. Lifecycle acceptance test. |

Pinned final sha256 prefixes: listening `fb944c0e9974`, study_replay `4dc617fc6c50`,
study `ae961fa9890b`, study_export `6f3a3595eb02d8b1`, test `b21f0863ef1e5ba7`.

`git status` differs from the baseline in exactly one line: the new untracked
`prototype/evidence_path_test.py`. `prototype/app/listening.py` was already modified
before this round (ticket 15/17 work); only the hunk at `listening.py:267-272` is mine.

Pre-existing uncommitted work (ticket 16 harness, ticket 17, progress meter, layout
tests, the accepted SPEC-1 migration repair in `journal.py` and
`journal_migration_test.py`) is untouched. `journal.py` is not in this diff.

**Changed after the second review pass passed:** app code changed in comments only (a
duplicated comment removed in `study_export.py`, an indentation fixed in `study.py`).
The test file changed in its differential generator and gained two restart-idempotence
assertions. The diff between the reviewed state and the final state is
`EV\reviewed-round2\repair-vs-baseline.patch` against `EV\repair-vs-baseline.patch`.

## 3. Confirmed causes (reproduced before any change)

**SPEC-3.** `study_replay.advance` fired `listened` and reset exposure every time
accumulated exposure crossed the threshold inside one encounter. The live machine
guards `became_listened` on the encounter, so time heard after a qualifying listen
stays accumulated. A 230s track heard to its end leaves 115s of exposure; a new
1s encounter on the same track then reaches the threshold again and the player fires
`listened`. Replay had wrongly reset to 0 and missed it.

Real-player reproduction on unrepaired source (`EV\repro-before`,
`EV\negative-control`): first encounter `[meaningful_exposure, listened]`, replay
encounter `[listened]`, replay reported the second as extra, the session ended
`unscorable` with `replay_mismatch`, live 14 qualifying listens against replay 13.
Pure retained probe (`EV\repro-before\retained_spec_replay_probe.txt`): `agrees False`.

A second divergence was found by the Spec review axis, not by me: the live machine
evaluated thresholds at an encounter end only when the stop position differed from
the last checkpoint, while replay always advanced. An end with no progress (the end
request carries no position on a page reload or a stale encounter) fired nothing live
but replay expected `listened`. The reviewer reproduced it with the pure modules and
counted 111 mismatches in a 6000-sequence differential.

**SPEC-4.** Two independent fail-open paths, both reproduced through the real player:

- `on_usage_event` caught a failed `usage_event_anchored` write and incremented a
  counter, and `_integrity` never read the counter nor compared anchors to events.
  Result on unrepaired source: `awaiting_feedback`, `integrity_ok: true`.
- `on_encounter_started` swallowed a failed `session_track_baseline` write. Replay
  then listed the track as unverifiable and `_integrity` tested only `agrees`.
  Result on unrepaired source: `awaiting_feedback`, `integrity_ok: true`.

Both were reached with store writes restored afterwards. Unrepaired totals for the
final test file: 75 passed, 61 failed (`EV\negative-control`), healthy control passing.

Two further defects of my own first repair attempt were caught by reading the stored
values in the test output, and are worth the reviewer knowing: my first baseline-timing
rule compared the baseline against the track's `playback_started` anchor (the baseline
is always written just after it), and the in-memory anchor table held the hash the
harness computed rather than the hash actually stored. Both are corrected.

## 4. Why the repair addresses them

**SPEC-3.** `fire()` in `study_replay.py:111` is a no-op for a transition the encounter
already fired, and exposure resets only inside a fired `listened` (`:133`). On
`playback_ended`, replay advances only when cumulative countable time moved (`:163`),
because that is exactly when the live machine evaluates thresholds. To make that
statement true in every case, `listening.end_encounter` changed `!=` to `>` at
`listening.py:272`: a stop position behind the last checkpoint banks nothing (the delta
is clamped to 0) but did evaluate thresholds. Nothing was banked there before or after;
the only behaviour change is that such an end no longer fires a transition. The
short-track natural-end rule is outside that condition and unchanged.

**SPEC-4.** Integrity is now derived from the stored records on every judgement rather
than from failure counters. `study_replay.evidence_problems()` (`study_replay.py:197`)
reports `usage_event_unanchored`, `anchor_hash_mismatch`, `anchor_without_usage_event`,
`track_baseline_missing` and `track_baseline_late`. A baseline is due before the
track's first checkpoint, end or transition, so a baseline written later, which would
describe post-listening state, cannot repair a failed one. It is used at session end
(`study.py:1127`), at startup (`study.py:310-341`) and by the export verifier
(`study_export.py:582`). Because it reads what is stored, it holds after a restart
even when the store could not record the failure.

## 5. Acceptance check to evidence

All from `EV\final\`, produced by `verify_all.sh` on a fresh isolated copy. Every case
drives the real player API on an ephemeral-port server with a disposable data directory
and the fixture library, then reads the journal, the study store, a separate-process
restart and the exported package.

| Required evidence | Case in `evidence_path_test.py` | Stored / exported values (`EV\final\artifacts\`) |
|---|---|---|
| Repeated-track replay matches recorded transitions | `case_repeated_track_replay` (`:230`), 16 checks | `spec3\replay.json`: first encounter `[meaningful_exposure, listened]`, replay encounter `[listened]`, zero-progress encounter `[]`, replay expected equals recorded, missing and extra empty; session `awaiting_feedback`; `spec3\cold-restart.json` still `awaiting_feedback`; `spec3\verify-report.txt` 32 ok, 0 FAIL |
| Live and replay agree in general | `case_live_versus_replay_differential` (`:772`) | `differential\mismatches.json`: 1541 journaled transitions over 400 seeded sequences, zero mismatches. Fails on unrepaired source. The Standards axis ran its own 7500 sequences and agreed |
| Healthy session remains scoreable | `case_healthy_control` (`:338`) | `healthy\cold-restart.json` `complete`, `integrity_ok: true`; package 32 ok, 0 FAIL |
| Transient anchor write failure, writes restored, unscorable before and after restart | `case_transient_anchor_failure` (`:375`), 25 checks | `anchor-failure\state.json` and `after-restart.json`: stored `unscorable`, `integrity_ok: false`, problems `[usage_event_unanchored]`; 68 usage rows, 67 anchors; cold process `unscorable`; package 32 ok, 0 FAIL |
| Anchor never attempted (crash between journal commit and anchor) | `case_anchor_never_attempted` (`:428`) | `lost-anchor\state.json` `unscorable`, `[usage_event_unanchored]` |
| Transient baseline write failure, writes restored, unscorable before and after restart | `_baseline_failure` (`:463`) for `baseline-late` (22 checks, restart mid-session) and `baseline-missing` (19 checks) | `baseline-late\state.json`: `[track_baseline_late]`, retried baseline at chain 17 after the first checkpoint anchor at 8; `baseline-missing\state.json`: `[track_baseline_missing, replay_mismatch]`; both `unscorable` in the cold process; both packages 32 ok, 0 FAIL |
| Missing anchors | the two anchor cases above | as above |
| Mismatched hashes | `case_anchor_hash_mismatch` (`:567`), `case_lost_anchor_and_hash_mismatch` (`:663`) | `hash-mismatch\state.json` `unscorable`, `[anchor_hash_mismatch]`; verifier 31 ok, 1 FAIL (`0 without an anchor, 1 not matching their anchor`). `both-defects`: stored `[usage_event_unanchored, anchor_hash_mismatch]`; verifier still rejects |
| Missing required baselines | `baseline-missing` | as above |
| Export retains outcome and raw evidence | every case's `export.zip` and `verify-report.txt` | Each package holds all usage rows, the anchors, the baselines and the `session_ended` claims; asserted `usage_window.events` equals exported rows |
| Feedback, skip, exclusion cannot make it a result | `assert_stays_unscorable` (`:170`) in each unscorable case | Answers accepted with status still `unscorable`; skip refused; exclusion refused `not_excludable`; counts `valid: 0`; slot offered again as attempt 2 |
| Startup re-judgement | `case_recovery_detects_edited_journal` (`:600`), 16 checks | `recovery\state.json`: edited journal found at startup, `unscorable`, `[anchor_hash_mismatch]`, original end record untouched, one record after three restarts |
| Accepted migration regression | `journal_migration_test.py` | `EV\final\regressions\journal_migration_test.txt`: 36 passed, 0 failed |

Legitimate behaviour preserved and asserted: accumulated exposure below the threshold
does not fire (8s then 1s), a short track fires `listened` at each natural end, the
restart-then-keep flow still works, healthy sessions still verify.

## 6. Commands run and results

All executed in isolated copies of the source under
`C:\Users\dream\AppData\Local\Temp\shuf_iso_*`, never from `G:\Music Shuffle App\prototype`
itself. The runner refuses to open any file under `prototype\data`. The isolated copy
has no `data` directory.

| Command (via `EV\runroot.py`, cwd = isolated copy) | Result | Output |
|---|---|---|
| `python evidence_path_test.py` on repaired source | 136 passed, 0 failed | `EV\final\evidence_path_test.txt` |
| `python study_harness_test.py` | 347 passed, 0 failed (same count as the November 23 review run) | `EV\final\regressions\study_harness_test.txt` |
| `python journal_migration_test.py` | 36 passed, 0 failed | `EV\final\regressions\journal_migration_test.txt` |
| `python persistence_test.py` | 20 passed, 0 failed | `EV\final\regressions\persistence_test.txt` |
| `python layout_regression_test.py` | 7 passed, 0 failed | `EV\final\regressions\layout_regression_test.txt` |
| Retained `spec_replay_probe.py` on repaired source | `agrees True`, extra and missing empty | `EV\final\retained_spec_replay_probe.on-repaired.txt` |
| Retained `spec_anchor_probe.py` on repaired source | `unscorable`, `integrity_ok: False`, `[usage_event_unanchored]` | `EV\final\retained_spec_anchor_probe.on-repaired.txt` |
| Same final test on unrepaired source (negative control) | 75 passed, 61 failed | `EV\negative-control\final-test-on-unrepaired-source.txt` |

Helper scripts, all in `EV`: `tools.py` (isolated copy and snapshot), `runroot.py`
(run with live-data access refused), `again.sh`, `verify_all.sh`, `make_diff.py`,
`patch_round2.py` to `patch_round6.py`.

## 7. Failed attempts

- My first write of the test file was corrupted in its second half and never ran; I
  rewrote it whole.
- My first run of the test had three mistakes of mine (a leading empty encounter from
  double-starting, a wrong duration lookup path, an over-broad short-track filter).
  Fixed before the retained "before" run.
- First repair attempt flagged healthy sessions (`track_baseline_late`) and could not
  see a corrupted anchor in memory. Both were my bugs, found from stored values; see
  section 3.
- A patch command was cut off by shell length and applied nothing; patches moved to
  script files.
- My patch scripts rewrote three files with CRLF line endings. Restored to the repo's
  LF before the diff was built; `make_diff.py` now shows real hunks only.
- The cold-restart worker initially failed on a Python path problem in the test.

## 8. Remaining defects, open limits, verification limits

1. **Read-only stores skip the startup re-judgement** (`study.py:310`). After an epoch,
   protocol or evidence-class mismatch, an ended session whose journal was edited
   afterwards keeps its scoreable in-memory status in views. Both review axes traced no
   route to a scored result: every mutation is refused and the verifier rejects the
   package. I declined to widen it because in an epoch mismatch the evidence lives in
   another journal, so demoting would misreport. Advisory STD-8 stands.
2. **A journal write failure is held in memory only** (`on_usage_write_failure`,
   pre-existing, not in this diff). If the store also cannot record it and the app
   restarts mid-session, the flag is lost. Not reproduced; a hypothesis from both
   review axes. Outside this round's two required-write classes.
3. **After a post-end journal edit the study's package never verifies again.** The
   original end record is never rewritten, so it keeps saying `awaiting_feedback` and
   the verifier reports the package inconsistent on every later export. This follows
   from the never-rewrite design and is the fail-closed direction.
4. **A failed baseline is strict.** One failed write makes the session unscorable even
   if the track's listening state could not have changed in between.
5. `SessionState.unanchored` is now write-only in the app. Kept because the retained
   reviewer probe reads it (`spec_anchor_probe.py`). Advisory STD-3.
6. **Not run, by the safety rules:** `server_smoke.py` (targets live state),
   `e2e_flow_test.py` and `ticket15_regression_test.py` (both resolve the library root
   from the live state file and scan the real music library). The last one matters:
   `ticket15_regression_test.py` covers seek and checkpoint behaviour and I changed
   `listening.end_encounter`. My evidence for that operator is the 347-check study
   harness, the 1541-transition differential and the Standards axis's 20000-case
   check, not that suite.
7. No browser check. No genuine listening. No claim that any algorithm passed.
8. Live-file fingerprint checks in the isolated suites are vacuous (0 files), as in
   the earlier review. Nothing here proves anything about the live files.
9. Exact repair prompt, model settings and private iteration count are unknown to
   this handoff.

**Safety slip, disclosed:** my first baseline snapshot script excluded `prototype\data`
but not `.scratch/server.log`, so that live runtime log was copied into my own evidence
archive and hashed in its manifest. It was never opened, read or used. I removed it
from `EV\baseline\source-snapshot.zip` and `source-manifest.json` before building the
diff; `EV\baseline\SNAPSHOT-NOTE.txt` records this. Every later copy and the final
snapshot exclude it. No live database was opened, copied, hashed or migrated, and the
live server was never a target.

## 9. Baseline and final snapshots

| | Path |
|---|---|
| HEAD, status, staged and unstaged diffs before | `EV\baseline\head.txt`, `status.txt`, `diff-unstaged.patch`, `diff-staged.patch` (empty) |
| Source before | `EV\baseline\source-snapshot.zip`, `source-manifest.json` (75 files) |
| Source after | `EV\final\source\source-snapshot.zip`, `source-manifest.json` (76 files) |
| HEAD, status after | `EV\final\head.txt`, `status.txt` |
| Attributable diff | `EV\repair-vs-baseline.patch`, `EV\changes.txt` |
| State reviewed in pass 1 / pass 2 | `EV\reviewed-round1\`, `EV\reviewed-round2\` |

Earlier review evidence, the C-006 assessment, tickets and the map were not modified.

## 10. Review workflow record

The `code-review` skill was run twice, each time with two independent read-only
sub-agents on the pinned diff.

| Pass | Standards | Spec |
|---|---|---|
| 1 | 1 blocking (verifier excused a hash mismatch when an unanchored problem was also recorded), 6 advisory | 2 blocking (zero-progress end divergence; repeated-track case stopped before restart and export) |
| 2 | 0 blocking, 4 advisory (STD-8 read-only re-check, STD-9 restart idempotence, STD-10 comment debris, STD-11 differential fidelity) | PASS, 0 blocking, 5 non-blocking limits |

Taken after pass 2: STD-10, STD-11. STD-9 I believe is wrong: the new assertion shows
one record after three restarts, because the first restart moves the session to
`unscorable`, which the re-check does not visit. Declined: STD-8 (limit 1), STD-3
(limit 5), STD-5 (record decoration at several sites) and STD-6 (accepted as designed).

## 11. Independent review guide

Start with `EV\repair-vs-baseline.patch`. Line numbers are the final files.

1. `prototype/app/listening.py:267-272`. The only live-player change. Confirm nothing
   is banked when the stop position is at or behind the last checkpoint, and that the
   short-track rule below it is outside the condition. Note the file also carries
   pre-existing uncommitted work.
2. `prototype/app/study_replay.py:111-140`. `fire()` guard and the reset inside a fired
   `listened`. Compare with `listening.apply_checkpoint:188-221`.
3. `prototype/app/study_replay.py:157-170` against `listening.end_encounter:268-274`.
   The two conditions must stay in step: live evaluates when the stop position is
   ahead; replay advances when cumulative time moved.
4. `prototype/app/study_replay.py:197-245`. `evidence_problems()`. Check which event
   types make a baseline due, and that a late baseline is rejected rather than accepted.
5. `prototype/app/study.py:470-481` and `:533-544`. Anchors and baselines carry their
   chain position; the in-memory anchor comes from the stored record.
6. `prototype/app/study.py:308-355`. Startup re-judgement and `_demote()`. Check
   idempotence and the write-refused path.
7. `prototype/app/study.py:1127-1135` and `:1548`. Integrity and the scorecard count.
8. `prototype/app/study_export.py:523-595`. The verifier's `excused` logic. A hash
   mismatch must never pass; a lost anchor passes only in a session recorded unscorable
   for it.
9. `prototype/evidence_path_test.py`. `cold_restart` (`:126`) is a separate OS process
   with a SQLite audit hook. To re-run, copy the source to an isolated directory
   without `prototype\data` and run `python evidence_path_test.py` from `prototype/`.

Suggested independent checks: recompute `evidence_problems()` by hand on
`EV\final\artifacts\anchor-failure\export.zip` and `baseline-late\export.zip`; run the
differential with other seeds; decide whether limits 1 and 3 are acceptable before
genuine sessions.

Next step I would suggest: independent review of this slice against this guide, then
the SPEC-2 block-completion and future-assignment repair as its own bounded slice.
