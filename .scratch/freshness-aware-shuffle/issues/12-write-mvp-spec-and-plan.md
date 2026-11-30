# Write the Provisional Android Specification and GLM Build Contracts

Type: task
Status: resolved
Delivery lane: Planning: user participation for resource/retention review; GLM execution for approved spec compilation
User participation: Required product and testing resource/retention choices approved
Readiness: complete; independent Standards/Spec review passed; focused 10 supplement now clears 19 correctness gate
Blocked by: none for planning/spec preparation; actual M1 still required for 19
Produces: mobile specification and executable 19-21 briefs; provider-neutral deferred 26 contract
Next step: separately request implementation of 19; focused 10 supplement passed

## Objective and inputs

Compile approved decisions into a self-contained phone specification. Algorithm
quality remains provisional. Do not require a completed listening study or call
the result a validated algorithm specification.

Read the map, redesign review, approved 11/18, 03/05/06/07/08/13 and 15/16/17.
Inspect actual source and 10.M1 fixtures when available. If M1 is not finished,
specify its fixture interface with 18 and keep 19 blocked on its actual result.
The unresolved future study method belongs to 22/27; it must not block ordinary
feedback or become an invented implementation decision in this document.

## Outputs

Superseding product amendment from 18 (2026-11-30): All Songs ignores listening
from other playlists by default. Include an off-by-default import switch, then
a dependent off-by-default switch allowing genuinely qualifying imported source
listens to count as full. Imports use 05's existing partial-exposure treatment
unless full import is enabled. Add per-playlist routing controls for effects on
other playlists and/or All Songs. This replaces the earlier independent partial-
credit/global and no/reduced/full interpretation. Read section 3 of
`specs/automated-validation.md`; apply the settled override precedence and reconcile reset/projection,
fixtures and evidence scope in 18 before compiling the execution contract. Keep
source observations distinct from destination-applied effects. Persist/version
the policy; changes affect next explicit Shuffle and preserve active queues.
Full adjustable weights stay deferred. No new penalty strength or app build is
authorized by this planning amendment.

Kirill also approved future-only application of setting changes on 2026-11-30.
Include an unchecked-by-default **Apply to saved listening history** checkbox
for the operation. Without it retain past applied effects; with it re-evaluate
available saved events for affected routes under the chosen policy. Keep original
event times/source facts and unchanged active queues, record the operation and
prevent duplicate credit. Compile the exact rebuild/replay interface from 18.

Playlist-specific overrides approved on 2026-11-30: inherit general defaults
initially, or explicitly select no effect/partial/qualifying-full treatment for
the route. Explicit exceptions take precedence; general setting changes affect
inheriting playlists only. The general switch is not a master gate. Show active
exceptions and preserve separate effects on All Songs versus other playlists.
Keep the approved future-only/default-unchecked history behavior. Do not import
an already imported effect as a new source listen or double-count cyclic routes.

11 now records Kirill's acceptance of upfront shared-core setup: Kotlin
Multiplatform shuffle/history/evidence rules and portable tests, with native
platform adapters. Kirill separately approved Compose Multiplatform shared UI in
11. Pin compatible tooling and source sets for that route, separate shared
screens/domain from native media/storage adapters, and specify Android-first checks. iOS target compilation
and physical checks remain pending until suitable resources exist; a clean Android
build does not establish iOS parity.

Kirill clarified in 11 on 2026-11-29 that Android remains his main daily-use and
test platform and he has no iOS device now. Deliver working Android with some
polish before iOS access is necessary; iOS follows for friends/testers without
waiting for a fully finalized Android app. Reflect that sequence in framework/
sharing boundaries, portable fixtures and a proposed iOS feasibility handoff.
Record Mac/Xcode, iPhone and distribution needs as iOS-stage prerequisites, not
Android delivery gates; never claim unavailable checks passed or approve paid
services. Return scope/resource choices to 11. Do not add tickets or build iOS
here. Preserve the initial Android-first tracer and 10.M1 prerequisite.

Write `specs/android-mvp.md` and `specs/android-execution.md`. Extend the future
GLM tickets with concrete approved module/file paths, interface and state rules,
compatible tool/library pins and exact repo-root build/test/export-verifier
commands. A suggested path or command is not proof that the tool already exists.

Cover the approved release scope: phone scanning and permissions; five audited
format families and actual phone formats; metadata/artwork; logical identity
and platform locators; pools, history and coverage; stable queues and edits;
controls/restoration; countable time and final intervals; clocks, interruptions,
seeks and buffering; algorithm/version registry; ordinary feedback; evidence
progress and health; privacy/export/reset/retention; and install/update signing.

Specify portable randomness and tie breaks, or preserve exact random inputs in
fixtures. A shared seed does not make Python and Kotlin/Dart ordering identical.
Define how 10 results are checked against the phone implementation, including
known differences and the versions to re-test if a port changes behaviour.

## Required build contracts

1. **19, tracer:** actual phone media access -> stable queue -> background player
   -> listening record -> persistence/restart -> independently verified export.
   State the first build/check. Do not split this into disconnected technical layers.
2. **20, daily use:** full approved player workflow with isolated automated tests
   and a named real-phone acceptance matrix.
3. **21, options/feedback/progress:** 11's normal/diagnostic mode list and
   active/next rules; five-point queue feedback and historical skip reasons;
   exploration/1 scope, 10/3 thresholds, small/empty-pool adjustment, health/date/
   correction rules, deterministic least-explored suggestion and explicit arm.
   Keep feedback optional, no popup or automatic switch, and show a truthful
   Not configured formal-study state. Define the later study seam without method choices.
4. **26, contribution:** deferred until friend testing under approved 11.
   Manual verified export/cable transfer and restorable manual backup belong
   to the personal release. Do not select a provider or count a file copy as receipt.
5. **Later study:** reserve the versioned event/progress extension needed by 27.
   Do not implement an unapproved new method or freeze B/weights-only merely
   because the Windows protocol currently uses them.

## Acceptance checks

- Every material requirement maps to a ticket and automated check or an observed
  physical-device check. Hardware checks remain pending until actually observed.
- The next ready brief has exact paths, interfaces, commands, expected outputs,
  test data setup, failure rules and named handoff artifacts, with no placeholders.
- Every GLM brief forbids tests against genuine stores and requires a separate
  test application/data directory. It preserves current uncommitted source work.
- Live data changes have backup, integrity and backout steps when applicable.
  No Windows migration is required merely because a new Android database is created.
- Implementation deliverables must be built/run in the background where possible
  and linked in chat. An APK link does not prove installation or working phone audio.
- Future tasks whose inputs do not exist remain blocked. A lane is not readiness.
- Unknown decisions return to the appropriate planning ticket with a recommendation.
- Map, ticket dependencies and specifications are consistent and have no cycle.

No product code is changed in this ticket. Next: review the execution contract,
then request implementation separately. Ticket 10 can proceed after approved 18.

## Lightweight requirement input: 2026-11-30

Historical review input: the M2 approval record and android-mvp/1 section 8 below
now settle the proposed testing policy and numeric targets. Read the following
questions as the motivation for that review, not as still unanswered decisions.

Kirill requires reasonably lightweight installed size, app data, memory and
shuffle computation. Distinguish music files from app overhead and essential
algorithm state from historical diagnostics. Do not require simulation-sized
archives or indefinite full queue traces for ordinary operation. Existing
13/26's 250 MB soft budget allows unlimited unsent growth, so retention needs
review here before the phone persistence/evidence contract is approved. Preserve approved history reapplication or
bring its storage tradeoff to Kirill; do not silently change it. No numeric
size budget or retention amendment has yet been approved.

### Owned questions: lightweight phone storage

Kirill asked on 2026-11-30 to handle these in the appropriate development stage.
This ticket owns the recommendation and user review before persistent storage
and evidence retention are implemented:

- Set practical installed-size, app-data, memory and shuffle-time budgets using
  the Galaxy A35 and expected library sizes; distinguish audio and artwork caches.
- Decide how much detailed queue/decision history to retain locally, what can
  be reconstructed, and the offline policy when unsent detail reaches its limit.
  Reconcile 13's soft budget; upload cannot be necessary for lightweight use.
- Explain the tradeoff between bounded detail and exact replay of old queues.
- Determine the original listening facts needed for applying new routing settings
  to saved history. Keep the approved feature semantics unless Kirill explicitly
  changes them; separate these facts from disposable queue diagnostics.

Measure representative data growth before asking Kirill to choose a retention
policy. 20 verifies the approved budgets and history correctness; 21 verifies
manual export and truthful storage/evidence health; 26 revisits acknowledged
compaction at friend-testing time. Do not make final phone retention an 18 blocker.

## Execution record: 2026-11-30

Started on explicit request to implement ticket 12. This is specification work,
not permission to build the app. Baseline: clean index/worktree on branch
`tickets-15-18-prototype-and-validation`, HEAD
`020ef401f1dd663134d3d58cf76d986e6f4cb078`. The M1 note saying uncommitted work
on main is historical; current source is committed. No staging or commits here.

Milestones:

1. Inspect approved requirements, source, portable fixtures and M1 evidence;
   measure representative record growth before retention review.
2. Obtain the remaining resource/retention choices, then compile
   `specs/android-mvp.md` and `specs/android-execution.md`; extend 19-21/26.
3. Verify requirement coverage, links, dependencies, command contracts and
   compatibility evidence; review the specification and leave hardware checks
   pending. Ticket closure and a separate build request follow review.

### M1: representation evidence and then-pending decisions

Reproducible probe:
`python .scratch/freshness-aware-shuffle/estimates/12-storage-probe.py`.
Results: [synthetic representation measurements](../estimates/12-storage-probe-20261130.json).
No real library, journal, server, phone or cloud service was accessed. Synthetic
SQLite stores were created in a temporary directory. The first two attempts
failed on a missing constructor argument and unavailable SQLite dbstat support;
the corrected final run passed using database file sizes after VACUUM.
This is an engineering representation probe, not an Android benchmark or a
complete persistence schema. The compact sample omits historical membership/
policy operations, feedback, integrity anchors and catalog state; those add
storage. Repeated cold metadata compresses unusually well. Values are not
guarantees or upper bounds for a real phone library.

At 2 h/day, 40 three-minute encounters/day, one year: 14,600 compact encounter
facts occupied 15,798,272 SQLite bytes (about 15.1 MiB); including 175,200
15-second checkpoints occupied 106,950,656 bytes (about 102 MiB). A cold
10,000-track v2 queue/input/random-tape bundle occupied 856,916 compressed bytes
(about 0.82 MiB). One daily bundle projects to about 298 MiB/year; ten daily
bundles to about 2.9 GiB/year, before other evidence. Independent queues were
not generated for a full year. Projection multiplies the measured bundle size.

Recommendation, NOT APPROVED: retain essential source listening facts and
reapplication inputs long term; bound ordinary inactive queue/checkpoint/
decision diagnostics by 30 days or 128 MiB, whichever is reached first.
Preserve active queue dependencies, feedback/corrections and any later
study-protected evidence. Removing old unsent diagnostic detail would explicitly
amend 11/13, losing exact old-queue replay and some detailed debugging. It must
not erase the facts needed to reapply saved-history settings. Essential facts
still grow; this does not establish a forever-bounded total store. The app must
show missing replay ranges honestly. Existing retention rules remain in force.

Alternatives presented: preserve all unsent evidence and accept indefinite
growth; or bound source facts too, requiring explicit review of the resulting
history/reapplication limits. Numeric size proposal, NOT APPROVED: APK <=50 MiB,
installed app <=150 MiB, ordinary data <=256 MiB at the specified one-year /
10,000-track workload, including <=64 MiB artwork cache. Audio, deliberate
external exports/backups and temporary working space are separately reported.
11's existing memory/latency/battery/crash targets remain the starting point.

Kirill requested simpler explanations of both questions. No retention amendment
or numeric size budget has been approved. Next action: explain the distinction
between listening memory and detailed debugging records, and between installed
program size and its saved data; obtain the actual choices before finalizing.

### Handoff defect discovered during source inspection

`specs/automated-validation.md` section 3 requires scoped saved-history
application that preserves unrelated routes and future-only policy epochs
outside the selected range. `validation/listener.py::_op_policy/_shadow` instead
rebuilds all prior routes using the current policy; its transition says
`scope: all_routes`. M1's independent-review record acknowledges that
interpretation, but it does not supersede the approved product requirement.
An unrelated route whose policy changed future-only can have its old effects
rewritten by applying saved history to a different route. This needs a minimal
mixed-policy, unrelated-route fixture and focused repair/review in 10 before
the phone port treats that part of M1 as proven. No engine or fixture was changed
in this specification task. Do not silently adopt all-routes semantics or label
the required scoped regression as passed.

Tool inventory: Python 3.13.14 runs. Oracle javapath exposes java.exe but its
version command failed. No adb, Gradle or kotlinc command resolved; standard
SDK/Studio/JDK locations checked were absent. `.gradle/caches/9.3.1` exists and
`.gradle/android` contains FakeDependency.jar, neither proves a usable toolchain.
No device was queried. Tool setup/build/device checks remain pending for 19.
Official Kotlin/Compose/AGP/Media3 compatibility references were inspected;
final compatible pins and command contracts are still to be compiled.

### M2: decisions and specification compilation

Kirill approved both recommendations on 2026-11-30 after the simple explanation:
"for testing purposes your suggestions are fine for both". He wants the app as
compact as practical, accepts the testing space at this stage and can transfer
logs to his computer monthly. This approves long-term essential source facts,
ordinary inactive diagnostic retention of 30 days OR 128 MiB, plus APK <=50 MiB,
installed program <=150 MiB and ordinary data <=256 MiB at the named workload
(artwork <=64 MiB). Prior NOT APPROVED passages above describe the earlier stage,
not the current decision. The numeric targets are acceptance tests, not results.

This explicitly supersedes the mobile unlimited-unsent-detail/250 MB soft-budget
rules in 11/13 for ordinary inactive diagnostics only. Protect active queue
dependencies, feedback/corrections and later study-protected evidence. Preserve
source facts and membership/policy/identity operations needed for retrospective
application. No upload or remote receipt is necessary for approved diagnostic
expiry. Transferring an export alone still is not acknowledged contribution.
Monthly copies may preserve full logs on the computer, but 128 MiB can expire
phone detail earlier; this is not a promise of a month of complete replay.

Current shuffle state can be small, per song/pool; compact historical source
facts still grow slowly. Removing them after algorithm testing would change
retrospective-history/debugging capabilities and needs a later explicit choice.
The current approval does not remove saved-history reapplication.

Draft outputs: [product specification](../../../specs/android-mvp.md) and
[execution contracts](../../../specs/android-execution.md). Concrete 19-21 file,
interface, build/test/export and handoff contracts are supplied. 26 stays deferred:
its provider-specific command/config cannot truthfully exist before a provider
decision, so its port/receipt/failure contract and amendment boundary are explicit.
No product code, Android tooling, APK, phone data, signing material or cloud
resource was created. The storage probe is a synthetic planning artifact only.

Next: finish independent Standards/Spec review and document checks, then present
the execution contract for Kirill's review. 19 still needs a separate request,
approved 12 and the focused scoped-history repair recorded in 10.

### M3: verification checkpoint and remaining review

Document checks passed: 14 attributable files, 67 relative Markdown links,
balanced fences, required R-CATALOG/R-QUEUE/R-PLAYER/R-HISTORY/R-SHUFFLE/
R-FEEDBACK/R-EVIDENCE/R-DATA/R-RESOURCE coverage in both specs, no placeholder
markers/new em dashes in those specs, and storage probe source SHA-256 matching
its saved result. Git diff --check passed. These are specification checks, not
app builds or device acceptance. Final self-review replaced the deprecated
platform instrumentation runner proposal with pinned test-only AndroidX
runner/core 1.7.0 and ext.junit 1.3.0 from official release documentation.
Final repeat also verified three linked heading anchors and all component hashes
in 26 portable fixture manifests. No source/fixture was modified or regenerated.
Review of the explicit dependency graph found no cycle: 12 compiles the contract,
10 supplies the scoped supplement, 19 consumes both, then 20/21; deferred 26 and
later 22/27 are not prerequisites for the everyday player.

The scoped-history defect was reproduced in memory without filesystem/store/
network writes: sleep->All Songs full listen at logical time 1,030,000 ms;
disable that route future-only, preserving last-listen 1,030,000; then change
workout->favourites to partial with apply_history true. All Songs' unrelated
last-listen became null. The emitted scope was all_routes. Expected: preserve
the earlier All Songs effect. This confirms the focused prerequisite rather
than relying only on code inspection. No production engine/fixture was changed.

Independent review snapshot:
`C:/Users/dream/AppData/Local/Temp/music-ticket12-review-dfoyi332` contains exact
target files/hashes, tracked diff from the baseline and requirement snapshots.
Both read-only Standards and Spec reviewers failed before findings with a service
usage-limit error. Neither axis passed or produced a review. Required review is
PENDING, not replaced by self-review. The AndroidX runner correction and this
checkpoint postdate that snapshot and must be included in the next pinned target.
The final self-review also clarified that history-only verification cannot audit
discarded delivery intervals, and aligned the map's earlier sequencing paragraph
with the focused scoped-history prerequisite. These edits also need review.

Remaining: rerun independent review when available, correct any findings, obtain
execution-contract review and resolve 12. Separately request the focused ticket-10
repair before 19. No new ticket, product code, tool installation, APK, genuine
data change, staging or commit. No user preference files were changed.

## Resolution: 2026-11-30

Resolved as a specification/planning task after the authorized compilation,
Kirill's explicit approval of the remaining testing retention/size choices and
independent review of the completed contract. No new product decision remains
in 12. Its original required user participation was the resource/retention
review; an additional blanket approval of settled technical compilation is not
required. Implementation remains a separate request under this ticket's scope.

Deliverables: specs/android-mvp.md, specs/android-execution.md, the measured
synthetic storage probe and updated 19-21/26 briefs/map, with the focused 10
prerequisite. No app implementation or genuine data change. No commit was made;
the attributable worktree changes are the recoverable checkpoint at baseline
020ef401f1dd663134d3d58cf76d986e6f4cb078.

Independent full target:
`C:/Users/dream/AppData/Local/Temp/music-ticket12-final-review-278vbtr0`.
Standards passed with 0 blocking/0 advisory. Spec found SPEC-1: Windows
powershell.exe -File cannot supply the promised array-valued -Tasks parameter.
All three examples now directly invoke the script with an explicit @() array;
the helper contract matches. A disposable receiver probe confirmed all four
tracer task names arrive as distinct strings, then the probe was removed.
Both axes independently rechecked immutable before/after correction hashes at
`C:/Users/dream/AppData/Local/Temp/music-ticket12-review-recheck-r0ayk_u0`.
SPEC-1 cleared with no introduced issue. Earlier usage-limit/pending-review
notes above are historical and superseded by this completed review.

Standards: 0 blocking, 0 advisory
Spec: 0 blocking

Final documentation-only status changes record the passed review; no substantive
execution contract changed after recheck. Link/fence/anchor/fixture-hash/diff
checks passed. Android setup/build, actual phone/resource/audio/backup checks
and iOS feasibility remain pending with their named build-stage owners.

Suggested next: request the focused ticket-10 scoped-history repair and its
supplemental regression/review. After it passes, separately request 19. Neither
step requires M2/the full campaign. No new ticket or further storage decision
is needed to take that next step.

2026-11-30 handoff update: ticket 10 completed the focused scoped-history repair.
The independently reviewed supplement at validation/runs/av3-m1-scoped-history/
m1.json passes; listening/3 and portable-v3/1 (28 fixtures) replace the active
handoff interface. Historical M1 evidence remains separate. The 19 correctness
prerequisite is cleared; Android implementation/device checks and M2 remain unrun.
