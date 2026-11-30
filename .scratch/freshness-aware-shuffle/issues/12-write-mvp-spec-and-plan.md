# Write the Provisional Android Specification and GLM Build Contracts

Type: task
Status: open
Delivery lane: Planning: user participation for resource/retention review; GLM execution for approved spec compilation
User participation: Review lightweight budgets/retention before phone persistence brief; other product choices settled
Readiness: 11/18 resolved; ready for resource/retention review and spec preparation on separate request
Blocked by: none for planning/spec preparation; actual M1 still required for 19
Produces: mobile specification and executable 19-21/26 briefs
Next step: separate implementation request for 19 after its correctness prerequisite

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
