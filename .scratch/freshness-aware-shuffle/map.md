# Freshness-Aware Shuffle: Android Delivery and Validation

Label: wayfinder:map
Updated: 2026-11-30
Current stage: 12 resolved; reviewed 10 scoped-history supplement passed; 19 ready for first CheckOnly

## Destination

Build a useful offline Android music player. Give it algorithm options, optional
ratings/comments and clear information about recorded/missing validation evidence.
Then plan and run real listening validation on the phone. Android remains Kirill's
primary daily-use/test platform. Deliver it working with some polish before iOS
device access is needed; iOS follows for friends/testers without waiting for a
fully finalized Android product. Plan portable boundaries now.
A usable app and a validated algorithm are separate outcomes.

## Confirmed sequence and scope

- Kirill confirmed: basic correctness/replay checks first; Android construction
  can then proceed without waiting for the larger quantitative campaign.
- First app: automatic local records plus optional ratings/comments. No forced
  per-track responses or intrusive interruption. Plan a formal study later.
- Target: Samsung Galaxy A35 5G, reported Android 17. Scan the phone's actual
  music library, which differs from Windows and may be larger.
- The default is provisional. Final validation still requires all three 06 gates.
  The existing formal study standard remains until explicitly amended in 22.
- Normal mode selection arms the next explicit Shuffle. It never reorders the
  active queue. User-accessible algorithm options remain a product requirement.
- Local playback/history/queues/shuffle work offline without an account or server.
  Files remain read-only. Use only free/open-source technical options.
- Preserve actual-listening history, stable queues, per-pool coverage, bounded
  preferences, privacy, replay and strict test/genuine-data separation.
- The Windows prototype remains a reference/experiment tool. Genuine study use
  is deferred to a usable phone app, not required on Windows.
- iOS follow-on planning belongs in 11/12 now. Kirill has no iOS device currently;
  its build/device checks must not gate Android delivery or appropriate polish.
  Kirill approved upfront Kotlin Multiplatform core and Compose Multiplatform
  shared screens in 11. iOS resources and exact execution/distribution scope
  remain open; iOS parity requires actual checks.
  No new tickets, iOS implementation or paid tools are authorized by this update.

## Work lanes and readiness

**Planning: user participation** means the agent prepares options/recommendations
and Kirill supplies required judgements. **GLM execution** means bounded work
under a completed brief. **User execution: listening** means real listening and
feedback, which an agent cannot supply. Phone acceptance checks in GLM build
tickets are short hardware checks, not listening studies.

A lane does not mean ready. Ready planning tickets can start discussion now.
GLM tasks stay blocked until decisions, exact paths/commands/checks and inputs
exist. This map revision does not authorize implementation. Do not add tickets
without first telling Kirill. Suggest the next step when closing a ticket.

## Active and future work

| Ticket | Work | Lane | Readiness / prerequisite |
| --- | --- | --- | --- |
| [18](issues/18-plan-automated-validation.md) | Exact experiments and evidence measures | Planning: user participation | Resolved: [scoped contract approved](../../specs/automated-validation-snapshot.md),2026-11-30 |
| [12](issues/12-write-mvp-spec-and-plan.md) | Phone spec and build briefs | Planning: user participation, then GLM execution | Resolved: approved decisions compiled; independent review passed |
| [10](issues/10-run-real-library-validation.md) | Automated correctness and quantitative comparisons | GLM execution | Historical M1 and scoped-history supplement pass; 19 correctness gate cleared; M2 separate |
| [19](issues/19-build-android-tracer.md) | First connected Android slice | GLM execution | 12 resolved; reviewed 10 supplement passed; environment/build/device checks during implementation |
| [20](issues/20-build-everyday-android-player.md) | Useful offline daily player | GLM execution | 19 |
| [21](issues/21-build-algorithm-options-and-feedback.md) | Mode options, optional feedback, evidence page | GLM execution | 20 and approved 12 |
| [22](issues/22-plan-phone-listening-study.md) | Choose a meaningful, non-intrusive formal study process | Planning: user participation | Review usable 20/21 first |
| [27](issues/27-build-approved-phone-study.md) | Build approved study and exact progress targets | GLM execution | Approved 22 |
| [28](issues/28-confirm-phone-study-readiness.md) | Review actual baseline, timing, data and launch setup | Planning: user participation | Full 10 plus 20/21/22/27 |
| [23](issues/23-run-phone-listening-study.md) | Genuine phone study | User execution: listening | Go decision in 28 |
| [24](issues/24-analyse-phone-validation.md) | Verify exports and evaluate results | GLM execution | Approved analysis plan and 23 evidence |
| [25](issues/25-decide-validated-default.md) | Decide final default and product direction | Planning: user participation | 10/24 results |
| [26](issues/26-build-private-test-data-contribution.md) | Direct private contribution for testers | GLM execution | Provider/rollout in 11; approved 12; exports from 21 |

11 and18 are resolved. On separate requests,12 prepares mobile build contracts
and10.M1 checks shared correctness/replay. Once the approved contract and the
focused scoped-history supplement to the historical 10.M1 pass are ready, 19-21 can
build the app while the remaining campaign is a separate workstream. No automatic
parallel agent delegation is implied. Full quantitative results are needed for
formal launch in 28. Ticket numbers identify work; they are not execution order.

26 preserves the contribution goal and is deferred until friend testing under 11.
No provider is selected. Personal release requires verified manual export/cable
transfer and restorable manual backup; no upload is a playback dependency.

## Required feedback and evidence experience

- Built-in rating/comment access, with no forced response to continue playback.
- Ordinary-use counts and recording health, plus clear gaps in information.
- 11's approved exploration/1 initial/broader checkpoints guide first/repeated
  experience (10 distinct qualifying listens, then that amount on each of 3 dates).
  They are not statistical sufficiency or validation. No additional invented
  hours/skip/half-listen/comment quota or percentage validated. Feedback stays optional.
- A clear Not configured state before a formal method is approved.
- After 22/27: required evidence type, required amount, recorded amount, missing
  information and next action. Show validity separately from completed feedback.
- Keep optional comments distinct from controlled-study evidence. Keep collection
  complete distinct from analysis complete and validation passed.
- While blinded, show neutral progress without true per-arm counts, future schedule,
  identifying diagnostics or unapproved timing clues.

## Review and decision record

See [the comprehensive review](ticket-redesign-20261129.md) for the audit of all
existing tickets, alternatives, evidence ownership and confirmation ledger.
Product/architecture decisions belong to 11; precise experiments to 18; formal
study method to 22. These decisions are explicit planning work, not guesses left
to a delegated GLM implementation task.

## Decisions and completed work


<!-- Resolved ticket pointers are appended here. -->

- [11 Functional Android App and Feedback Experience](issues/11-decide-mobile-mvp-design.md):
  full Android-first daily player, KMP core/Compose Multiplatform screens, fresh
  phone history, stable algorithm selection, optional queue feedback/skip reasons,
  approved exploratory 10/3 indicator, manual cable export and restorable backup.
  Independent planning review passed after correcting manual-listening attribution.
  Next: remaining 18 decisions, then a separate request for 12. No app built here.

- [Audit the Real Music Library](issues/04-audit-real-library.md) — the 2,429-track
  primary real-world library is the validation pool; a smaller secondary
  library remains available as a robustness fixture for scanner, identity,
  artwork, and media edge cases.

- [Define the Freshness-Aware Shuffle Contract](issues/05-define-shuffle-contract.md)
  — the full stable queue remains freshness-aware while actual listening drives
  recency and persistent coverage, protected by `10/30` and `25/70` early
  floors and bounded explicit preferences.

- [Define the Validation Standard](issues/06-define-validation-standard.md) —
  the shuffle must pass independent contract, quantitative, and label-hidden
  listening gates against four retained baselines (deck removed on 2026-11-30), with preregistered holdouts
  and explicit waiting-tail bounds.

- [Prototype Candidate Shuffle Behavior](issues/07-prototype-shuffle-behavior.md)
  — Candidate B is the provisional high-signal testing treatment, Candidate A
  is the conservative endpoint, and a one-press algorithm selector remains an
  MVP testing capability until empirical validation settles the default.

- [Prototype the Player and Queue Experience](issues/08-prototype-player-experience.md)
  — Use the player-first hierarchy; neutral one-press mode selection arms the
  next explicit Shuffle while the active stable queue remains unchanged.

- [Define the Observability and Usage-Event Contract](issues/13-define-observability-and-usage-event-contract.md)
  — an authoritative local usage journal preserves replayable queues, partial
  playback, decisions, feedback, and failures while rich mobile testing remains
  consumer-first, private by default, and simple to contribute.

- [Build the Windows Validation Prototype](issues/09-build-windows-validation-prototype.md)
  — a read-only local player indexes and plays the real validation library across all
  five formats, runs Candidate B/A plus the three controls with the
  arms-the-next-Shuffle selector, and records the replayable append-only usage
  journal; verified headless against the 2,429-track library.

- [Fix Seek-Inflation and Sub-Checkpoint Countable-Time Loss](issues/15-fix-seek-and-subcheckpoint-listening-bugs.md)
  — seeks are now flagged by the frontend and bank zero countable time, and the
  final partial interval before a skip/stop is banked via the real stop
  position; both verified by regression tests against an isolated instance.

- [Test Isolation and State Hygiene](issues/17-test-isolation-and-state-hygiene.md)
  — the e2e and regression suites previously wrote fake playback into the
  real listening journal; both now boot isolated servers on temp data dirs and
  refuse the live port, and the contaminated state was rebuilt from genuine
  events only.

- [Complete the Scored-Session Validation Harness](issues/16-complete-scored-session-validation-harness.md):
  the Study tab carries the whole blinded protocol: six preregistered
  balanced blocks under neutral codes, the exact validity rule, corrections and
  exclusions that only append, per-block reveal, and an export whose verifier
  reads blinding from the hash chain; the participant flow passes a real
  headless-browser run on disposable state. The harness records evidence for
  the study and does not evaluate the listening gate.


## Historical research

- [01 Existing approaches](issues/01-research-existing-shuffle-approaches.md)
- [02 Shuffle theory](issues/02-research-shuffle-theory.md)
- [03 Android constraints](issues/03-research-android-local-playback.md)

These resolved reports are inputs, not current platform-version guarantees.
Recheck relevant official requirements in 11/19 before pinning the toolchain.

## Deferred and excluded work

- [14 Deep-sea visual direction](issues/14-prototype-deep-sea-mobile-visual-direction.md)
  is deferred. No theme is selected. Readable layout/accessibility remain required.
- iOS is a near-term follow-on planning target after a working Android app.
  Actual implementation still needs an agreed scope and separate request;
  store publication and commercial release remain outside current authorization.
- No music-file editing, cover-art search, equalization or contextual mixes.
- No streaming catalogue, account-dependent playback or cross-device cloud sync.
  Optional deliberate private test-data contribution in 26 is separate from sync.

## Scoped validation and lightweight ownership: 2026-11-30

18 now prepares an av/3 M1-plus-snapshot contract, not the old full matrix.
10.M1 can unblock Android with approved 12; snapshots remain exploratory and full
quantitative/study claims remain deferred. 12 owns phone size/retention budgets,
unsent growth and old-replay/saved-history tradeoffs before persistence/evidence
build. 20/21 verify the policy; 26 handles later contribution; 22 reviews gradual
ordinary-use/future-tester evidence. No new ticket was added. The frequent-skip
preference prompt is saved in 21 as outside current scope.

Closure update,2026-11-30: Kirill approved and closed18. Its exact scoped M1/
snapshot contract and stop limits are accepted. Suggested next:10.M1;12 can
prepare the phone specification. Actual passing M1 still gates19. No execution
started and no new ticket was added.

## Ticket 12 specification checkpoint: 2026-11-30

Kirill approved the testing size targets and ordinary diagnostic retention:
30 days OR 128 MiB, preserving essential source facts/reapplication inputs,
active queue dependencies, feedback and protected study evidence. This supersedes
the earlier mobile 250 MB soft budget/unlimited unsent-detail rule; no upload
is needed to control ordinary diagnostics. Essential facts still grow and the
one-year data target is not a forever hard cap. Monthly cable copies are optional;
copied exports are not automatically acknowledged contribution or proven backup.

Review drafts: [Android product specification](../../specs/android-mvp.md) and
[build contracts](../../specs/android-execution.md). 19-21 have exact planned
paths/interfaces/commands/checks; 26's provider-specific execution stays deferred.
No app, iOS build, upload or new ticket was created. Hardware checks stay pending.

12 found an uncovered scoped saved-history mismatch in the committed M1 engine.
The historical pass remains recorded, but a focused repair/fixture/review in 10
must preserve unrelated routes and past future-only policy epochs before 19
ports the behavior. This is not a demand to run M2/the full campaign. Next: review
12's execution contract and separately request the focused 10 repair.

Closure: 12 is resolved after required user choices and independent Standards/
Spec review passed. The specification and execution contract above are reviewed
deliverables, not pending drafts. A Windows task-array command defect was fixed
and independently rechecked. No app was built. Next: a separate request for the
focused ticket-10 repair, then 19. No further product/storage choice or new ticket
is required for that repair.

2026-11-30 focused repair completion: 10 scoped-history supplement passes with
171 tests, 28 portable-v3/1 fixtures, fresh independent replay, isolated regression
and zero blocking Standards/Spec findings. The 19 correctness prerequisite is
cleared. Historical M1 evidence stays preserved; 10 remains open for deferred
M2/full scope. Next: separately request 19, beginning with CheckOnly. No Android
implementation or quantitative/listening validation is claimed.
