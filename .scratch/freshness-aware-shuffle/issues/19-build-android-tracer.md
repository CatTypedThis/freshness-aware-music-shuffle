# Build the First Connected Android Slice

Type: task
Status: open
Delivery lane: GLM execution
User participation: Named phone check if remote device tools are unavailable; no study
Readiness: blocked until approved 12 and passing 10.M1
Blocked by: 12, 10.M1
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
