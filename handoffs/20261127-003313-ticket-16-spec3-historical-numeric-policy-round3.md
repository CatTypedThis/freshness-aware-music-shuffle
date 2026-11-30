# Handoff: ticket 16, SPEC-3 historical numeric-policy compatibility, round 3

Written 2026-11-27 00:35 (+08:00). Repo `G:\Music Shuffle App`, branch `main`, HEAD
`ef14c0540369f618e8118e05b82a05775d99ee7b`. Nothing staged, committed or pushed. No ticket was
created or changed. Ticket 16 is **not** complete and this handoff does not claim it. C-006 was not
modified. Work stops here for independent review.

Scope: the one remaining SPEC-3 finding of
`C:\Users\dream\.agents\glm-delegation\evidence\music-shuffle-ticket16-20261123\spec3-4-round2-independent-review-20261126\review.md`.
SPEC-2, SPEC-5, SPEC-6, UI and ticket-17 work were not touched.

`EV` below is
`C:\Users\dream\.agents\glm-delegation\evidence\music-shuffle-ticket16-20261123\spec3-4-round3-20261126\`.
Every earlier evidence directory was read only. The reviewer's 21 retained files in
`round2_compat_evidence_yl3osvo6` still match its `evidence-hashes.json`.

## 1. Status

**The confirmed historical-session defect is repaired and verified on disposable state.** My own
run of the two-axis review passed on the final delta (Standards 0 blocking, 0 advisory; Spec PASS).
That is not the independent reviewer's acceptance.

Three things the reviewer should know first.

1. **My first fix introduced a new defect of the same class, which the Spec review caught.** A
   session still active at the upgrade was played with the new margin and replayed strictly, so it
   ended `unscorable [replay_mismatch]` where the previous source's own continuation scored it. The
   round-2 baseline did not have this problem. It is repaired in the final state (section 5).
2. **One historical case is not restored**: a session the intermediate round-2 build already opened
   stays unscorable, because its demotion is an appended chain event (limit L1).
3. **The change touches six files, not five.** `state.py` gained two call-site lines so the player
   can follow the active session's policy. That was outside my first plan.

## 2. Attributable files and exact locations

Whole-round diff: `EV\final\repair-vs-baseline.patch` (763 lines), built from
`EV\baseline\source-snapshot.zip` against `EV\final\source\source-snapshot.zip`. Summary in
`EV\final\changes.txt`, hashes in `EV\final\repair-vs-baseline.hashes.json`. No file was added or
removed.

| File | Change | sha256 prefix, baseline, final |
|---|---|---|
| `prototype/app/study_replay.py` | +52 -7. Policy definitions, `session_numeric_policy`, explicit `policy` argument | `d6114149f9aa7f8a`, `cc5e106af774dbb9` |
| `prototype/app/study.py` | +24 -1. Marker on new sessions, policy held per session, `threshold_margin`, unsupported policy reported | `cc5c75dcaa2da5a1`, `4dd4f27c31e345d4` |
| `prototype/app/study_export.py` | +17 -3. Policy read from the chained start record, named check, no judgement under an unknown policy | `0e183fff03e74b5a`, `869aa72482d58659` |
| `prototype/app/listening.py` | +12 -7. `margin_seconds` argument on `reaches_threshold`, `apply_checkpoint`, `end_encounter` | `9786f3a276c27cef`, `c2ca78bad6d3944f` |
| `prototype/app/state.py` | +2 -0. The player passes `self.study.threshold_margin()` at its two call sites | `b818cf2c86220689`, `8c94ac7777ac7c17` |
| `prototype/evidence_path_test.py` | +429 -3. New case `case_numeric_policy_compatibility`, two call sites updated | `c440a53198c71739`, `a5db95f6764f4250` |

The six working files were checked byte-identical to the final snapshot after the last edit.
`journal.py`, `journal_migration_test.py` (SPEC-1) and the SPEC-4 authentication code in
`verify_package` are not in the diff. `git status` before and after is the same set of paths
(`EV\baseline\status.txt`, `EV\final\status.txt`; the two differ only in how untracked files are
listed). Both staged diffs are empty.

| | Path |
|---|---|
| Before: HEAD, status, diffs, source, manifest | `EV\baseline\` (76 files) |
| Comparison with the round-2 independent review's pin | `EV\baseline\compare-with-pinned.txt`: all 75 source hashes identical; the 76th is the round-2 handoff file, also identical. No intervening change. |
| State reviewed in pass 1 | `EV\working1\`; whole diff at that point = `EV\final\repair-vs-baseline.patch` minus `EV\review\reviewed-to-final.patch` |
| Final delta after pass 1 | `EV\review\reviewed-to-final.patch` (271 lines), `reviewed-to-final-changes.txt` |
| After | `EV\final\` (same set as baseline, plus the diff and suite outputs); equals `EV\working4\` |
| Intermediate states | `EV\working2\`, `working3\` (`working3` lacks the end-of-encounter margin, see section 8) |

One correction to the baseline record. `source-snapshot.zip` was first written with the wrong
working directory, so its entries lacked the `prototype/` prefix. It was rebuilt member by member
from the pre-edit manifest hashes taken at 23:31, before any edit; `prototype/*` came from the
round-2 pin, the rest from the working tree. No member differed. Details in
`EV\baseline\rebuilt-from.txt`; the flat file is kept as `source-snapshot.flat-layout.zip`.

Snapshots exclude `prototype\data`, every `*.log` and Python caches by name before any file is
opened.

## 3. The policy selection rule and why it is compatible

**Rule.** The policy is read from the session's `session_started` record, from the hash-chained
`payload_text`, under the key `numeric_policy`:

| Start record | Policy | Margin |
|---|---|---|
| No `numeric_policy` key | `strict-thresholds/1` | 0 |
| `numeric_policy` is `"tolerant-thresholds/1"` | `tolerant-thresholds/1` | 1e-9 s |
| Any other string, or a value that is not a string | unsupported | none |

The harness, the startup recheck and the standalone verifier all call the one function
`study_replay.session_numeric_policy`. The verifier never reads the marker from the manifest.

**Why absence means strict.** The previous source wrote `session_started` payloads with exactly 13
keys and no marker (checked against its recording, `EV\repro-before\historical\create\study.json`),
and both its player and its replay compared thresholds strictly. Its evidence is therefore read
exactly as its own replay read it. The Spec reviewer compared the two replays by diff: the final
strict replay differs from the previous source's only by the cycle reset after a qualifying listen,
so it never expects a transition the previous replay did not.

**The player follows the session too.** `StudyHarness.threshold_margin()` returns the margin of the
active scored session's policy; with no active session, or an active session under an unsupported
policy, it is the player's own margin. `state.checkpoint` and `state.end_encounter` pass it down. A
session the previous source left in flight is therefore played strictly, as that source would have
played it.

**Unsupported is rejected, not guessed.** At session end and at startup the harness records
`numeric_policy_unsupported` and does not judge the transitions. In the verifier the transitions
are not replayed, the check "numeric policy is supported" fails by name, the transition check
fails, and the recorded-outcome check is not judged under any stand-in.

**What is not claimed.** A marker names a reading of evidence; it does not make evidence true.
Removing or relabelling a marker on a package needs a rebuilt chain, and the chain is unkeyed and
resealable, so that grants nothing a forger lacks (pre-existing, L4 of the round-2 handoff). Where
the two readings coincide, a relabelled package is accepted; where they differ, it is rejected.

## 4. Before: reproduction retained before any edit

`EV\repro-before\`, recorded with the previous source, then cold-opened in separate processes.
"Previous source" is `spec3-4-independent-review-20261126\source-snapshot.zip`; "unrepaired" is
`EV\baseline\source-snapshot.zip`. Every result file records which `study_export.py` it executed.

| Case (checkpoint on a 95 s track) | Previous source recorded | Previous source, cold control | Unrepaired source, cold upgrade |
|---|---|---|---|
| `historical`, 47.49999999999999 | `meaningful_exposure` only; `awaiting_feedback`, [] , 10; own export verifies | `awaiting_feedback`, []; old export verifies | **`unscorable [replay_mismatch]`**; old export rejected (2 FAIL) |
| `at`, 47.5 | both; 11 | `awaiting_feedback`, []; verifies | `awaiting_feedback`, []; verifies |
| `below`, 47.4 | `meaningful_exposure` only; 10 | 10; verifies | 10; verifies |
| `above`, 47.6 | both; 11 | 11; verifies | 11; verifies |
| `accumulated`, 30.0 then 17.49999999999999 | exposure only, then nothing; 10 | 10; verifies | 10; verifies |

The historical case matches the independent review exactly. All 71 usage and 83 study events are
unchanged in identity, order and value under every opening (`events-unchanged.json` in each case
directory).

The in-flight case, recorded the same way but before the delta (section 5), is in
`EV\repro-before\inflight-before-delta\`.

## 5. After: the same recordings opened by the final source

`EV\repro-after\`, final snapshot as the later source.

| Case | Final source, cold upgrade of an identical copy | Old export under the final verifier |
|---|---|---|
| `historical` | `awaiting_feedback`, []; 10 | verifies, note "numeric policy strict-thresholds/1 (margin 0.0s)"; transitions missing=0 extra=0 |
| `at`, `below`, `above`, `accumulated` | as the previous source's own control: 11, 10, 11, 10; [] | verifies each |
| `inflight` (below) | as the previous source's own control: `awaiting_feedback`, []; 10 | verifies |

Historical case, stored values: the start record has the 13 previous keys and no marker; the study
chain has 83 events before and after the upgrade, the last still `session_ended`, so no demotion
was appended; usage 71 becomes 72 only by the new app run's start event, exactly as under the
previous source. Every original event is unchanged in all six cases.

**In-flight session** (`EV\repro-after\inflight\`). The previous source starts a session and leaves
it active after a checkpoint at 22.499999999999993. A later source takes it over, plays a new
encounter on the same track to 25.0, then ten ordinary listens, and ends it.

| Source that takes it over | Player fired | Result | Originals |
|---|---|---|---|
| Previous source itself | nothing | `awaiting_feedback`, []; 10 | 8 usage, 9 study events kept |
| Round-2 baseline (uniform margin) | `listened` | `awaiting_feedback`, []; 11 | kept |
| My first fix (`working1`) | `listened` | **`unscorable [replay_mismatch]`; 11** | kept |
| Final | nothing | `awaiting_feedback`, []; 10 | kept |

The events the previous source and the final source write after the takeover are the same in type,
order and value: 73 usage and 86 study events each; the only differences are the new app run's id
and the anchored usage ids and hashes (`EV\review\post-takeover-comparison.txt`). This closes a
difference the Spec reviewer reported and did not chase.

**Copies of the reviewer's own retained databases** (`EV\retained-clones\`, copies only):

- `old-control-data`, which only the previous source had opened: `awaiting_feedback`, []; 83 study
  events; the old export verifies.
- `new-upgrade-data`, which the round-2 build had already demoted: stays `unscorable
  [replay_mismatch]`; its package verifies as an honest unscorable record (L1).

## 6. What the suite asserts, and the stored values behind it

`EV\final\evidence_path_test.txt`: 316 passed, 0 failed. Values below were read from
`EV\final\artifacts\`, not from the totals.

| Required | Where | Stored and exported |
|---|---|---|
| Policy selection | first section of `case_numeric_policy_compatibility` | absent key gives strict; each known name gives its policy; unknown string, future strict name, integer give `None`; explicit JSON `null` gives strict |
| At, below, above both thresholds, accumulated exposure, reset after a listen | 14-row `plan` against a second statement of the rule (`oracle`) | meaningful: 30.0 both, one ulp below 30.0 strict nothing and tolerant yes, 29.999999 neither. Listened: 47.5 both, one ulp below strict no and tolerant yes, 47.499999 neither, 47.500001 both. Accumulated 30.0 then 17.5 both; then 17.499999 neither; then one ulp below 17.5 both. Three encounters 20.0, 20.0 then 7.5: listened only; then 7.499999: nothing. The policies differ only in the one-ulp band at each threshold. |
| Genuine missing and extra under each policy | same case, in memory and through the harness | a missing `listened` at exactly half: missing=1; a `listened` after 10 s: extra=1; what the other policy's player wrote one ulp below half: extra=1 under strict, missing=1 under tolerant. Dropping the real `listened` row of each recorded session gives `replay_mismatch` from the harness under that session's policy. |
| Session without marker, ended by this build | `legacy` | start record: 13 keys, no marker; both transitions at 47.5; held strict; `awaiting_feedback`, []; 11 |
| Session recorded by this build | `current` | hashed text names `tolerant-thresholds/1`; both transitions one ulp below half; `awaiting_feedback`, []; 11 |
| Cold restart and export | `policy\` | both still `complete`, []; export 60 ok, 0 FAIL; notes name strict for session 1 and tolerant for session 2; exported start records equal the stored ones |
| Forged markers, chain rebuilt | `tampered\policy-unknown`, `policy-marker-removed` | unknown: policy check and transitions fail. Marker removed from the tolerant session: extra=1 and the recorded-outcome check fails. Marker set to strict on it: rejected. Historical session relabelled tolerant: accepted (both readings agree at exactly half). |
| In-flight session (start record without marker) | `inflight` | player strict at the checkpoint: `meaningful_exposure` only; and at the end of an encounter whose whole interval is banked there (`tail=5e-324`): nothing; held strict; `awaiting_feedback`, []; 10. With no active session the margin is the player's own. |
| Unsupported marker | `unknown`, `policy-after\` | player fires both (its own margin); ends `unscorable [numeric_policy_unsupported]`, no `replay_mismatch`; package 106 ok, exactly 2 FAIL, both on session 3: the policy check and the transition check. The other three sessions verify. |
| Original decimal-tail precision | `case_tail_exposure_precision`, unchanged | live tail 22.499999999999993 equals replay tail; second encounter `['listened']`; `awaiting_feedback`, []; 11; cold `awaiting_feedback`; packages 36 ok, 0 FAIL before and after rating |
| Threshold boundaries | `case_threshold_boundaries`, unchanged | one ulp short fires both, then nothing; `awaiting_feedback`, []; package 36 ok |
| Live versus replay | `case_live_versus_replay_differential` | 10,115 transitions over 1000 seeded sequences, 0 mismatches; seeds 472 and 781 agree |

## 7. Commands and results

Every run was in a disposable copy of a snapshot under `%TEMP%`, with no `data` directory,
`MUSIC_SHUFFLE_TEST_PROCESS=1`, and an audit hook refusing any open under
`G:\Music Shuffle App\prototype\data` and any runtime log. Runners in `EV\tools\`: `snapshot_r3.py`,
`make_diff.py`, `compare.py`, `run_suite.py` (copied from round 2), `compat_probe.py`, `open_clone.py`.

| Command (cwd = `EV`) | Final source |
|---|---|
| `python tools\run_suite.py final\source\source-snapshot.zip evidence_path_test.py ... artifacts` | 316 passed, 0 failed |
| same for `study_harness_test.py` | 347 passed, 0 failed |
| same for `journal_migration_test.py` | 36 passed, 0 failed |
| same for `persistence_test.py` | 20 passed, 0 failed |
| same for `layout_regression_test.py` | 7 passed, 0 failed |
| `python tools\compat_probe.py drive <out> <previous zip> <later zip> <case>` | section 5 |
| `python tools\open_clone.py <final zip> <copy of data> <export> <out>` | section 5 |

Controls:

- **End-of-encounter path.** `EV\review\end-path-control.zip` is the build one step before the
  final (no margin on the end path) with the final tests: 312 passed, 4 failed, all four in the
  in-flight case. The final passes all four. This control exists because I had missed that call
  site in my first delta (section 8).
- **Final tests on the unrepaired app** (`EV\negative-control\`): the new case stops at its first
  line (`AttributeError`, the old module has no policies), exit 1. That is uninformative as a
  control; the behavioural before-evidence is section 4.

`TEMP` must be set to a Windows path in this shell; it exports `/tmp`, which makes the runner fail
with an invalid working directory.

## 8. Review record, failed attempts and my own mistakes

**Review workflow** (`code-review`, two independent read-only sub-agents each pass; their outputs
are in `EV\review\spec-agent\` and `EV\review\spec-agent-delta\`).

| Pass | Standards | Spec |
|---|---|---|
| 1, on `working1` | 0 blocking, 4 advisory | 1 blocking: in-flight session played tolerant, replayed strict |
| 2, on the delta to final | PASS, 0 and 0; STD-1 and STD-4 closed | PASS; STD-1 confirmed closed |

- **STD-1 (taken).** The verifier replayed an unsupported-policy session under a strict stand-in
  and judged the recorded-outcome check. Closed; the unknown-marker session in the suite is now
  recorded one ulp below half so that the property is pinned.
- **STD-4 (taken).** Blank line and line length in the test file.
- **STD-2, STD-3 (left open on purpose).** `reaches_threshold`, `apply_checkpoint` and
  `end_encounter` keep a defaulted margin; `CURRENT_NUMERIC_POLICY` is a name string. Both
  production callers pass the margin explicitly; the differential covers the default.
- **Spec nit left as is, so that the reviewed delta is the final state:** the check label "the
  session taken over in flight verifies as scoreable in the same package" reads the package's own
  end record; acceptance by the verifier follows from the preceding "exactly two failures, both on
  session 3" check. The first `claims` binding in that block is overwritten and unused.

**My mistakes this round.**

- **The in-flight defect was mine.** I had identified this case while designing the fix and chose
  to document it as a limit instead of fixing it. The Spec review reproduced it.
- **I missed the end-of-encounter call site** in the first delta. The suite passed because that
  case exercised only the checkpoint path. Found while building the review patch, fixed, and a
  check and a control were added.
- **The first baseline snapshot had the wrong layout.** The first "reproduction" outputs were run
  against it and could not be attributed to a source, so I deleted them and repeated everything
  after rebuilding the baseline and adding the executed module's path to each result.
- **Wrong pin.** I first tried to rebuild the baseline from the older pre-repair snapshot; five
  hashes disagreed, which is what showed me it was the wrong file.
- **`make_diff.py` always diffs against the baseline.** A file I first labelled "pre-delta to
  final" was the whole-round diff. Deleted and rebuilt (`review\reviewed-to-final.patch`).
- **My new test had five wrong expectations on its first run**: the direction of a forged
  mismatch (extra, not missing), a set operation that removed nothing, and cumulative positions
  mistaken for per-encounter ones. The app behaved correctly in all five.
- **Several patch scripts failed** on exact-text mismatches; each one that failed wrote nothing.
  Two early drafts of the test case were discarded unfinished.
- The reviewer's note stands: the suite's "previous source" sessions are simulated on the final
  player with a start-record hook. The real previous-source evidence is `compat_probe.py`.

## 9. Limits, and confirmed versus hypothesised

**Confirmed on disposable state (observed):**

1. **L1. A session the round-2 build already demoted is not restored.** Its `session_unscorable`
   event is replayed at every startup and this change appends nothing to withdraw it. Undoing it
   would need a new event type and a decision about what such an event may assert. It matters only
   for data the intermediate build opened; I did not open live data and cannot say whether any
   exists. The round-2 handoff made no claim about live files.
2. **L2.** A relabelled marker is accepted where both readings coincide, and the chain can be
   rebuilt by anyone (pre-existing).
3. **L3.** A session under an unsupported marker is played with the player's own margin while it
   is active, then ends unscorable. No scoreable evidence is affected.

**Not exercised (hypotheses or reading only):**

4. **L4. Lock order.** `_lock` is an `RLock`; the only order found is `_lock`, journal lock,
   `_live_lock`. No concurrent stress was run by me or by either reviewer.
5. **L5.** A session ending on another thread between the margin read and the journal write in
   `state.checkpoint`. `state.checkpoint` has no state lock; this predates the change.
6. **L6.** A short track qualifying at natural end under a strict in-flight session: the natural-end
   branch takes no margin, by reading only.
7. **L7.** An active session demoted while an encounter is open: margin falls back to the player's
   own while the journal still links to it (already unscorable), by reading only.
8. Limits L2 to L7 of the round-2 handoff (inert withheld-envelope edits, unanchored design
   metadata, strict `brief_skips`, malformed-row exceptions, duration change inside a session,
   `Encounter.paused`) are unchanged and were not re-examined.

**Not run, by the safety rules:** `server_smoke.py`, `e2e_flow_test.py`,
`ticket15_regression_test.py`, any browser check, any foreground application, any real-library
scan. The live-player change is covered by the synthetic suite and the API cases only.

No genuine listening, no algorithm result, no claim about live files. No `AGENTS.md`,
preference-candidate or `glm-delegation\runs` file was changed; this round's evidence is the new
directory `EV` only.

## 10. Independent review guide

1. `prototype/app/study_replay.py`: the "Numeric policy" block and `replay_transitions`.
2. `prototype/app/study.py`: `SessionState.numeric_policy`, the marker written in `start_session`,
   `threshold_margin`, `_evidence_problems`.
3. `prototype/app/listening.py`: the `margin_seconds` parameters. `prototype/app/state.py`: the two
   call sites.
4. `prototype/app/study_export.py`, `_verify_session`: policy check, the gate on the transition and
   recorded-outcome checks.
5. To re-run: `python tools\run_suite.py final\source\source-snapshot.zip evidence_path_test.py
   <out> <artifacts>` and `python tools\compat_probe.py drive ... historical|inflight`.

Suggested independent checks: rebuild the historical and the in-flight sessions from the previous
source; decide whether L1 needs a rule before any genuine session exists; decide whether STD-2 and
STD-3 and the Spec nit in section 8 are worth a follow-up.

## 11. Next action

Independent review of this slice. I have not created any ticket. After acceptance, the round-2
review named the SPEC-2 block-completion repair as the next separate slice.
