# Build Algorithm Options, Optional Feedback and Evidence Progress

Type: task
Status: open
Delivery lane: GLM execution
User participation: Review approved phone interactions; no formal study
Readiness: 11 decisions resolved; blocked until 20 passes and approved 12/18 supply execution contracts
Blocked by: 20, 12
Produces: usable selector, optional feedback and truthful evidence page
Next step: planning 22; 26 when direct contribution is approved

## Objective

Let testers choose modes during normal use, submit feedback without interruption,
and understand recorded/missing data. Kirill confirmed optional feedback first
and formal-study planning later on 2026-11-29. Use approved 11/12 details.

## Algorithm selection

- Follow 11's revised 2026-11-29 direction: expandable comparison-evidence
  indicator, meaningful missing-data checklist and explicit app-choose/arm button;
  manual algorithm selection in options, with current and armed modes identifiable.
  Distinguish initial versus broader samples while allowing continued listening
  or early manual switching. Kirill approved prioritizing the normal algorithms
  with the least meaningful listening evidence over fixed rotation on 2026-11-29.
  11 now fixes exploration/1 checkpoints, compatible evidence scope and deterministic
  least-explored ranking/ties. First useful release includes this experience.
  12 supplies exact schema/module paths and checks after 18's independent approval.
  Kirill approved indicator-only
  guidance on 2026-11-29: milestone changes update the indicator with no automatic
  popup. No automatic switching, behavioural quotas or formal-study method is
  approved. Preserve shared history and cross-mode context without guessing skips.
- Implement the approved list, including A/B/fresh uniform, with short explanations.
  Do not silently remove options after a validation result.
- Selection changes Next Shuffle only. It must not restart the song, replace the
  active queue or move entries. Explicit Shuffle activates the new mode/queue.
- Persist Active queue and Next Shuffle separately. Link actual algorithm/version
  and configuration to queue, playback and feedback. Keep technical IDs in details.
- Add a selected extra baseline with measured version and parity proof. If 10 is
  incomplete, keep that arm pending and the default provisional. A simulated-only
  mode is not a completed phone port.

## Listening-scope settings amendment

Kirill clarified the controls in 18 on 2026-11-30: All Songs ignores other-
playlist listening by default. An off-by-default import toggle enables existing
partial-exposure treatment; a dependent off-by-default full-listen toggle lets
actually qualifying source listens receive full treatment. Add per-playlist
switches for effects on other playlists and/or All Songs. This supersedes the
earlier independent credit-scope and no/reduced/full menu. Implement the final
18/12 routing/reset definitions; do not invent a new reduced-penalty strength.
Preserve source encounter facts separately from the destination's applied effect.
Persist policy/version, retain active queue order, and apply changes on next
explicit Shuffle. Test all three inheritable general-default states plus explicit
route exceptions, ignored
and permitted routes, sleep-playlist/All Songs switching and replay. Full
adjustable weight sliders remain deferred.

Setting changes apply to future listening by default. Offer an additional
unchecked **Apply to saved listening history** checkbox for that change, per
Kirill's 2026-11-30 decision. Without it past applied effects stay; with it the
affected saved history is re-evaluated under the chosen policy. Preserve actual
source events/original times, record the operation, prevent duplicate imports
and leave active queues intact. Include enable/disable, checkbox on/off and
restart/replay fixtures from 18/12.

Override precedence approved on 2026-11-30: each playlist initially uses general
defaults; explicit off/partial/qualifying-full choices override them. General
changes affect inheriting playlists only. Show exceptions clearly; the general
switch is not a master disable for explicit playlist exceptions. Retain separate
All Songs/other-playlist routing and the saved-history checkbox behavior. Test
the Sleep/Workout/Favourites example, changed defaults, reversion to inheritance,
and original-source-only imports with no recursive or duplicate credit.

## Optional feedback

- Provide the approved rating/comment entry point without interrupting audio.
- Never require per-track ratings or a response to continue playback. Automatic
  prompts are not approved unless Kirill explicitly chooses them in 11.
- Permit rating only, comment only, both or cancel. Use the approved scale/scope.
- Link to the applicable listening period/queue, actual mode/version and optional
  track. Preserve what the user rated. Do not treat a track rating as a mode verdict
  or invent a rating from skip behaviour.
- Keep corrections in an audit trail. Store locally; disclose sharing. No audio,
  ordinary paths, unrelated activity or inferred judgement enters the package.
- Implement 11's approved quick Add skip reason action on skipped encounters in
  History: Heard too recently, Not in the mood, or Other with optional text.
  No automatic prompt or required answer. Link to the selected encounter and its
  queue/mode/prior-listening context, not the currently playing track. Unanswered
  reasons remain unknown; never change track preference from a reason. Preserve
  ordinary linked comments, separate reason counts from queue ratings, and apply
  the correction audit trail.

## Evidence page

Use 18's shared definitions and 11/12's copy/state examples. Show playback,
qualifying/unique tracks, mode/version coverage, feedback, storage and health.
Explain which information is automatic and which needs a user response.

Kirill approved 11's exploration/1 overlay: initial after 10 distinct qualifying
listens; broader after that amount on each of 3 dates, with intact evidence.
Use 11's explicit small/empty-pool adjustment, epoch/version/pool scope, health
eligibility, fixed epoch-zone dates and correction rules. It is exploratory, not
a statistical sample-size or validation claim. Feedback remains optional and
missing impressions separate. Only include checklist
items with a named analysis/check use; never ask users to manufacture skips or
partial listens. A readiness milestone offers switching, never forces it or claims
validation. Explain missing, corrupt or unsupported evidence. Optional
feedback helps investigation but does not supply a controlled hidden-label study.

Show the formal-study area as Not configured until 22/27. Do not make 18 sessions
mandatory for ordinary use. Later 27 adds approved targets and missing actions.
Collection complete, analysis pending and validation passed remain different states.

## Acceptance and handoff

- Selecting a mode preserves exact queue order, active mode, track and position.
  Shuffle uses the armed mode and records the right version.
- Restart retains both mode states and feedback.
- Rating/comment/cancel/correction flows work without stopping audio. No unsolicited
  per-track dialog, mandatory answer or automatic send occurs.
- Skip-reason save/cancel/correction, historical encounter selection and subsequent
  track/mode changes preserve the right target/context in independently verified
  exports. Unanswered skips do not become classified causes or negative ratings.
- Empty/partial/corrupt/unknown-version fixtures give correct counts/reasons.
  Duplicate encounters/responses do not inflate totals. Rebuilt views match records.
- Run 11's exploratory boundary fixtures: distinct-track dedup, K and zero pool,
  2 versus 3 qualifying dates, total versus per-date counts, fixed-zone travel,
  semantic/config/pool changes, carryover attribution, integrity gaps and corrections.
  A missing rating never blocks choice; app-choose is explicit and never picks
  diagnostic modes. No popup or target-triggered automatic switch.
- Preserve generated/manual entry and encounter-start provenance. Manual selection,
  insertion, replay or moved entries still update shared history/manual descriptive
  totals, but do not advance the algorithm's exploration counters or ranking.
  Ten manual qualifying songs while B is active cannot satisfy B's sample; test
  normal Next and unchanged generated entries after edits as eligible separately.
- Feedback/context exports verify independently. Ordinary-use counts never produce
  a validated badge. Not-configured study state is explicit.
- Verify the approved connected-phone export path on the actual device: create
  a consistent package in a user-selected computer-accessible location, display
  its filename/location, transfer it over the cable and verify package checksums
  on the computer. No live database copy or debugging access prerequisite. File
  transfer alone never acknowledges receipt or authorizes compaction/deletion.

Use 12's registry/UI/feedback/progress modules and exact commands. Do not freeze
an unapproved study, invent targets or require hosting. Tests use isolated stores.
Link APK/report and observed phone interactions. Next: 22 before any formal-study code.

## Retention and deferred-feature handoff: 2026-11-30

Implement the phone storage/export/evidence-health policy only after 12 resolves
the lightweight questions recorded there. Manual export must work without
requiring friend-testing infrastructure or sharing; report missing archived
detail honestly and preserve the essential listening/coverage state.

Future idea only, outside this ticket and the current MVP: after frequent skips,
ask whether the song should show up less often. Kirill explicitly deferred it.
A future scope review must decide trigger, interruption/frequency limits and
explicit preference confirmation before implementation. Do not infer dislike or
automatically alter preference. No new ticket was created.

## Ticket 12 execution contract

Use [android-mvp/1](../../../specs/android-mvp.md) sections 4-8 and
[android-execution/1](../../../specs/android-execution.md) sections 3-7 for exact
paths/interfaces/commands, feedback context, exploration/1 fixtures, scoped
history application, independent export and 21-options-feedback.md handoff.
Four normal modes and diagnostic oldest-first require native own-rule checks;
the selected later comparator stays pending until selected and proven, without
making the full M2 campaign a gate for the initial tracer. The deck requirement
in older wording is superseded by approved 18.

Kirill approved 12's testing storage targets and bounded ordinary diagnostic
retention on 2026-11-30. Export/health UI must distinguish retained original
listening facts from expired old-queue replay. A valid history-only package may
verify its retained facts, but cannot claim full replay of removed detail.
Explain the 30-day OR 128 MiB policy; monthly cable copies are optional and may
miss earlier cap-triggered expiry. No file copy automatically acknowledges a
submission. Feedback context/corrections and active dependencies survive cleanup.
All scripted playback/export tests target isolated testbed epochs/stores, not
the genuine app. Full physical/cable checks stay pending until observed.
