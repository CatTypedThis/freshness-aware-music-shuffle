# Build the Approved Phone Study and Progress Display

Type: task
Status: open
Delivery lane: GLM execution
User participation: Review approved workflow; no genuine study yet
Readiness: blocked until 22 approves method and execution contract
Blocked by: 22
Produces: tested opt-in study, verifier and analysis tools
Next step: 28

## Objective and work

Implement only the method in approved `specs/phone-study.md`. Keep normal playback
and optional feedback available outside it. The first useful app does not depend
on this ticket. 16 is a reference, not an existing Android implementation.

Implement versioned assignment, algorithms, fixed phone pool, context/output,
feedback, exclusions, corrections, reveal, extension and failure rules. Record
study/playback links for replay. Preserve historical meanings and mark affected
evidence unscorable after required write/link failures under the approved policy.

Build the approved progress table: required evidence type, required amount,
recorded amount, missing information and next action. Show threshold validity
separately from rated/complete slots. Optional notes/tracks must not block the
retained method. Never equate collection completion with a validation pass.

Protect hidden assignments across screens, system media surfaces/notifications,
queues, feedback, tester-visible diagnostics, progress and participant exports.
Hide true per-arm counts, identifying metrics and future schedules until their
approved release. Normal mode choice must not silently override an assigned slot.

Measure actual phone queue timings. Apply 22's mitigation and record residual
clues. Preserve computation timings for analysis without exposing them to the
participant. Fixed delay alone is not proof of indistinguishable timings.

## Acceptance and handoff

22 supplies exact paths, commands, schemas and state examples before GLM starts.
Test normal, incomplete, interrupted, excluded, corrected, restarted, corrupt,
unknown-version and extended flows in isolated practice stores. Verify no genuine/
practice mixing and no questionnaire blocking ordinary audio. If the retained
method uses them, include block-choice correction and clean empty-export states;
do not inherit known Windows gaps.

Build an independent verifier and 24 analysis entry point. Supply known passing
and failing synthetic packages. Check early reveal cannot expose future schedules.
Descriptive progress is not the gate evaluator.

Link APK/report, fixtures, verifier results, phone observations and timing
distributions. Run in the background where possible. Do not enrol Kirill, submit
feedback or migrate live data just to test. Next: 28.
