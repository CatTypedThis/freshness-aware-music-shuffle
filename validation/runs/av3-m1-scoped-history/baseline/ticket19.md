# Build the First Connected Android Slice

Type: task
Status: open
Delivery lane: GLM execution
User participation: Named phone check if remote device tools are unavailable; no study
Readiness: 12 resolved; blocked until supplemental scoped-history repair/review in 10
Blocked by: 10.M1 scoped-history supplement
Produces: runnable Android build, verified export and first-device evidence
Next step: 20

## Objective and first milestone

Prove the new integration in one small connected slice:
phone music access -> stable queue -> background audio -> listening record ->
saved state -> restart -> export -> independent replay.

Use 11/12's approved route, paths, commands and pins. Target Kirill's Samsung
Galaxy A35 5G with reported Android 17; verify actual device/API at setup.
Check current official requirements. The full campaign does not block this ticket.

## Work and acceptance

- Build/install with a distinct test app/data store. Establish a reproducible
  wrapper/toolchain and exact build/test commands from 12.
- Request approved read-only access. Find/play actual phone songs. No Windows
  paths, inventory assumptions or running desktop server are required.
- Separate playable locators from logical IDs. One rescan retains history; one
  unavailable file produces a controlled result.
- Pass portable 10.M1 fixtures in the phone domain implementation. Report ordering
  or semantic differences; do not claim seed-only parity across languages.
- Play the saved queue in its exact order. The player must not apply a second
  shuffle. Persist queue/current position and restore them after process restart.
- Continue audio with screen off/app background and working system controls.
  Do not auto-start audio after restart without an approved user/system action.
- Record playback, pause, seek and final interval correctly. Queued-only tracks
  do not become listened. Reproduce 15's seek and short-interval regression cases.
- Export inputs/events without audio or ordinary paths. Verify in a fresh process
  against the approved schema and expected listening transitions.

## Data protection and limits

Scripted playback uses isolated media/stores. Genuine use has its own store and
recorded epoch. Do not clear the user's app or rewrite history to make tests pass.
A fresh Android database does not require a Windows journal migration. If 11
approved import or live desktop access, first back up/verify the source, perform
the approved migration/import and verify the result. Otherwise leave it alone.
Keep signing material private and preserve package/signing continuity for updates.

## Handoff

Provide a clickable APK link, build/test commands, source identity, replay outputs
and observed device facts. Run in the background on available test hardware or
emulator. Do not take over foreground apps. If phone access is unavailable, mark
physical acceptance pending and provide the short named check. An emulator is
not proof of phone audio. Stop for a new permission/identity/product decision.
Next: 20 after the connected slice passes.

## Ticket 12 execution contract

Use [android-mvp/1](../../../specs/android-mvp.md) and
[android-execution/1 sections 1-5 and 7](../../../specs/android-execution.md).
These specify mobile/core, mobile/sharedUi and mobile/androidApp, compatible
tool pins, tool setup, named interfaces, fixture hashes, testbed application ID,
exact build/export-verifier commands and 19-tracer.md handoff artifacts.
All mobile paths/commands are required future deliverables, not existing tools.
12 is resolved after contract review. The historical M1 pass lacks the approved scoped
saved-history case; the focused supplement in 10 is required before porting it.
Do not silently port the all_routes interpretation. No new full campaign gate.

First integrated milestone and checks are execution section 5's 19 contract;
R-CATALOG/R-QUEUE/R-PLAYER/R-HISTORY/R-SHUFFLE/R-DATA checks are section 6.
Preserve existing work. Scripted tests use only org.kirill.freshshuffle.testapp
and isolated temporary/testbed epochs/media, never genuine stores or port 8765.
Link the actual APK/report, record observed versus pending phone checks, and
obtain a separate request before starting 20.
