# Ticket review and Android-first delivery redesign

Date: 2026-11-29
Status: reviewed ticket redesign; three initial questions answered; task-specific planning remains
Scope: planning documents only; no implementation or study started
Approver: Kirill

## Confirmed direction

Deliver a useful offline Android music player before genuine listening validation.
Conduct that validation on the phone where Kirill normally listens. Preserve an
eventual iOS path without requiring an iOS implementation now. The app must offer
shuffle algorithm options and clearly explain how much information is necessary,
what types, what has been collected and what remains. Feedback must be optional
and must not interrupt listening or require a rating of each track. An app can be
useful while its algorithm is provisional. Final validation requires all three gates.

## Audit findings and repairs

| Finding | Evidence | Repair |
| --- | --- | --- |
| Map stops before mobile construction | Original destination/out-of-scope | Include Android implementation and phone validation |
| Listening is required before mobile design | Original 11 depends on all of 10 | Start 11 now; move phone study to 22/27/28/23-25 after build |
| 10 is an objective with an obsolete readiness audit | No execution steps; 16 now resolved | Explicit automated-only scope, milestones and acceptance |
| Full comparison machinery is absent | `prototype/app/shuffle.py` has five modes, not deck/proxy/full campaign | 18 defines experiment; 10 builds and runs it |
| Experiment policies remain unspecified | 06 names families/thresholds, not every formula or ranking | User-participation planning in 18 before delegated experiments |
| Windows study hardcodes B and weights-only | `prototype/app/study_protocol.py` | Mobile study binds approved versions before preregistration |
| Baseline/timing/migration were only handoff notes | 16 closeout section 8 | Explicit owners in the table below |
| No phone evidence-sufficiency product | 13 specifies Test Data; 16 is a Windows instrument | 11/18/21 cover ordinary evidence; 22/27 cover formal targets |
| Selector is already agreed, not yet mobile | 07/08 and Windows registry | Retain requirement; 11 defines roster, 21 builds |
| No tickets implement the mobile product | Original map ends at 12 | Add separately managed 19-21 and phone-study stages |
| Resolved/deferred are conflated | 14 answer explicitly defers visual theme | Preserve historical resolved status, mark deferred disposition |
| Synthetic evidence previously contaminated history | 17 | All new GLM briefs require isolated stores/installations |
| Working tree contains substantial uncommitted completed work | Current `git status`, including untracked 16 files | Record actual source before execution; preserve existing work |

The deck's listened-only consumption and refill on exhaustion are already
specified in research 02. Do not reopen those decisions. Exact reshuffle/skip,
full-pool representation and membership rules remain to be made executable.
The proxy's score/count and practical-baseline ranking are still unspecified.

## Delivery routes

| Route | Benefit | Tradeoff | Recommendation |
| --- | --- | --- | --- |
| Full quantitative campaign before Android | Avoid porting candidates that fail | Delays useful phone app | Available if Kirill selects it |
| Correctness/replay first, then Android and full campaign independently | Produces useful app while retaining all validation gates | Requires fixtures and version/parity discipline | Selected by Kirill |
| Android immediately, all experiments later | Earliest player shell | Risks carrying bookkeeping defects into history | Reject; retain initial correctness gate |

Kirill selected the correctness-first route on 2026-11-29. A failed
quantitative gate does not invalidate an otherwise functional player, but it
blocks a formal study claiming a quantitatively passing treatment. Return the
failure to Kirill with evidence; never lower a threshold to obtain a pass.

## Lanes and readiness

- **Planning: user participation:** agent investigates and recommends; Kirill
  supplies judgements and approves decisions. Output is a plan, not product code.
- **GLM execution:** implement, run experiments, compile settled decisions or
  analyse evidence under an approved brief. Do not invent experimental/product policy.
- **User execution: listening:** Kirill supplies real phone listening, ratings
  and choices. This is execution, not planning or unattended GLM work.

Readiness is separate from lane. `Ready for planning` means discussion can begin.
`Ready for GLM` requires closed decisions, exact instructions and checks, and
satisfied prerequisites. A GLM label alone is not authorization to implement.
Named hardware/user checks must remain pending until observed. Historical lane
labels describe the work type. They do not claim that GLM performed past work.

## Review of every existing ticket

| Ticket | Lane | Disposition and treatment |
| --- | --- | --- |
| 01 Existing approaches | GLM execution | Resolved research; retain evidence |
| 02 Shuffle theory | GLM execution | Resolved research; retain semantics and limits |
| 03 Android constraints | GLM execution | Resolved research; recheck dated release/version claims in 11/19 |
| 04 Library audit | GLM execution | Resolved desktop fixture; actual phone inventory still needed |
| 05 Shuffle contract | Planning: user participation | Resolved; preserve core promises |
| 06 Validation standard | Planning: user participation | Resolved; amend sequencing, retain gates/thresholds |
| 07 Candidate behaviour | Planning: user participation | Resolved; B provisional, A conservative; switching required |
| 08 Player experience | Planning: user participation | Resolved; player-first, mode arms next Shuffle |
| 09 Windows prototype | GLM execution | Resolved; reference instrument, not mobile delivery |
| 10 Validation | GLM execution | Open; redefine as automated contract/quantitative work, blocked by 18 |
| 11 Mobile design | Planning: user participation | Ready for planning; no completed-study prerequisite |
| 12 Specification | GLM execution | Blocked by 11/18; compile approved decisions into build contracts |
| 13 Observability | Planning: user participation | Resolved; extend presentation with evidence progress |
| 14 Visual direction | Planning: user participation | Deferred, administratively resolved; no theme chosen |
| 15 Accounting repair | GLM execution | Resolved; retain regression examples for mobile |
| 16 Study harness | GLM execution | Resolved Windows instrument; no Windows listening requirement |
| 17 Isolation | GLM execution | Resolved; mandatory isolation carries forward |

## New separately managed tickets

| Ticket | Lane | Outcome |
| --- | --- | --- |
| 18 | Planning: user participation | Approved experiment definitions and evidence-progress meanings |
| 19 | GLM execution | Android tracer from real library through background audio to durable verified evidence |
| 20 | GLM execution | Useful everyday offline phone player |
| 21 | GLM execution | Algorithm switching, optional ratings/comments and ordinary evidence progress |
| 22 | Planning: user participation | Choose a meaningful optional phone-study process after using the app |
| 23 | User execution: listening | Genuine phone study and feedback |
| 24 | GLM execution | Independent export verification and listening-gate analysis |
| 25 | Planning: user participation | Final algorithm/default and next product decision |
| 26 | GLM execution | Direct private test-data contribution, timing/provider decided in 11 |
| 27 | GLM execution | Implement the approved formal study and exact evidence targets |
| 28 | Planning: user participation | Review readiness and approve the concrete study launch |

26 preserves the contribution goal already agreed in 13. It is not necessarily a
dependency for personal phone use. No provider or paid service is selected here;
manual export remains required, and offline playback never depends on upload.

## Requirement and decision ownership

| Topic | Decision owner | Execution owner | Required evidence |
| --- | --- | --- | --- |
| Build before genuine listening | Confirmed user direction | 12/19-21 | Usable installed phone build before 22/23 |
| Full campaign timing | Kirill, Q1 | 10/19 dependencies | Explicit answer, not elapsed-time assumption |
| Candidate/strongest baseline | 18 defines rule; 28 reviews selected result | 10 computes; 21/27 support | Distributions and immutable version IDs |
| Latency clue | 18 defines measurement; 22 sets study policy; 28 reviews limits | 27 | Per-arm phone timings; padding alone is not proof |
| Identity and history origin | 11 | 12/19/20 | Fresh epoch or explicitly verified import |
| Windows live migration | 11 decides if desktop use/import is needed | Conditional 19/28 | Backup/verification if used; no gratuitous live launch |
| Selector roster and locations | 11 | 21 | Active/next state, persistence and blinding checks |
| Required information/progress | 18/11 ordinary use; 22 formal study | 21/27 | Derived counts, missing reasons, no hidden-arm leaks |
| Study effort/method | 22 after first app use, following confirmed Q2 | 27/23/24 | Protocol identity and actual subjective answers |
| Phone and library | Confirmed Q3, then 11/28 | 19/20 | Device matrix and immutable phone-pool snapshot |
| Contribution rollout/provider | 11 | 26 | Free path, disclosure, verified/idempotent receipt |
| Final default | 25 | Later authorized change | Verdict may be not validated or inconclusive |

## Evidence-progress product contract

11 and 18 define ordinary-use measures and presentation for 21. Ticket 22 later
defines the formal method and targets for 27. Kirill confirmed that formal study
design is deferred until after the useful app. The examples below describe the
existing study standard, not mandatory first-app features. If 22 amends that
standard, update these examples and downstream tickets before implementation.

1. **Ordinary use:** recorded playback time, qualifying listens, unique tracks,
   algorithm/version coverage and recording health. No invented target hours or
   percentage validated; automatic logs cannot replace subjective ratings.
2. **Current scored session:** elapsed session span and distinct qualifying listens
   separately; explain `45 minutes OR 10 tracks`. Under the current protocol the
   duration is wall-clock span, not delivered-audio time. Show pending interruption
   decisions and feedback. Reaching a validity threshold is not a completed slot.
3. **Main study:** valid/rated completed slots out of 18 and block choices out of
   6; keep invalid/excluded/unscorable/awaiting-feedback attempts separate.
   Replacements fill existing slots and do not inflate the target.
4. **Information types:** playback evidence, context/output, five required ratings,
   Favorite balance, repeated-too-soon answer and block choices. Notes and implicated
   tracks are optional and must not prevent completion.
5. **Balance/spread:** retain the standard's balanced design and measured session
   spread. Show neutral slots/blocks while blinded, not actual per-arm progress or
   identifying metrics. Revealed arm counts may be shown after their release.
   Spread is evidence context, not deadline reminders or notification scheduling.
6. **Separate readiness states:** automated evidence, device readiness, collection,
   pending analysis and final outcome. `Collection complete` never means passed.
   Unknown versions and failed integrity/replay checks explain why data cannot count.
7. **Extension:** the extra six sessions become required only after the approved
   analysis decision. Never silently change a target from 18 to 24.
8. **Placement:** detailed information on Test Data/Study, reachable through a clear
   entry point; compact session progress during an intentional study. Normal
   playback remains consumer-first without raw diagnostic/logging chrome.

## Confirmation ledger

| ID | Question | Recommendation | State and effect |
| --- | --- | --- | --- |
| Q1 | Full simulations before Android construction? | 10.M1 first, then independent Android/full campaign | Confirmed 2026-11-29; 19 depends on 10.M1, not all of 10 |
| Q2 | What belongs in the first app? | Automatic records and optional ratings/comments; formal method planning later | Confirmed 2026-11-29; 21 is ordinary feedback, 22/27 own future study |
| Q3 | Phone and library? | Scan actual phone songs; create a phone-specific study snapshot later | Confirmed 2026-11-29: Samsung Galaxy A35 5G, reported Android 17, different and possibly larger library |

No initial confirmation question remains unanswered. Actual device/API and media
inventory still need to be observed at setup; the reported phone facts are not a
claim that a device test has run.

Framework, support floor, selector roster, optional feedback scale/scope, history
import and contribution timing are handled in ready planning ticket 11. Experiment formulas, baseline ranking
and failure rules belong in ready planning ticket 18. The agent must prepare
recommendations; Kirill need not invent technical details. Unanswered choices
must not be silently passed to GLM or marked approved.

## Sources, recommendation and next step

Local sources: all 01-17 issue files, map, CONTEXT, 01-03 research, 04 audit,
prototype README, shuffle/listening implementation, study protocol/view/export,
16 closeout and current working-tree inventory.

Official route references checked 2026-11-29:

- [Android background playback](https://developer.android.com/media/media3/session/background-playback).
- [Flutter platform integration](https://docs.flutter.dev/platform-integration/platform-channels).
- [Kotlin Multiplatform sharing](https://kotlinlang.org/docs/multiplatform/multiplatform-share-on-platforms.html).

These support comparing native playback, a shared logic layer and cross-platform
UI integration. They do not select a framework or current SDK/library pins.

Recommended next step: complete planning 11 and 18; then delegate 12 and 10 under
their approved contracts. Kirill has answered the three initial questions. Future
GLM tickets are scoped now but remain blocked until plans, commands and inputs exist. This documentation review does not authorize implementation or a real study.


## Document verification

Checked all 28 tickets for explicit lane, readiness and participation fields.
Checked local Markdown links in the 28 tickets, map, review and both READMEs.
Checked the dependency graph, including the separate 10.M1 milestone, for missing
tickets and cycles. All checks passed. Confirmed that the three initial answers
are recorded and that no stale Awaiting answer entry remains. These are document
checks, not app tests or algorithm validation. No product code or live data was
changed by this redesign. Existing unrelated working-tree changes were preserved.
