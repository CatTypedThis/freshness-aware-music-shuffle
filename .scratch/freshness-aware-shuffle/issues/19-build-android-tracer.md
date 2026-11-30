# Build the First Connected Android Slice

Type: task
Status: open
Delivery lane: GLM execution
User participation: Named phone check if remote device tools are unavailable; no study
Readiness: 12 resolved; reviewed 10 scoped-history supplement passed; ready for first CheckOnly
Blocked by: none for starting; environment/build/device evidence must be established during execution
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
12 is resolved after contract review. The focused 10 supplement now passes at
validation/runs/av3-m1-scoped-history/m1.json with independent-review.md.
Consume listening/3 and all 28 portable-v3/1 fixtures via the updated execution
contract. The historical M1 result remains preserved separately.
Do not silently port the all_routes interpretation. No new full campaign gate.

First integrated milestone and checks are execution section 5's 19 contract;
R-CATALOG/R-QUEUE/R-PLAYER/R-HISTORY/R-SHUFFLE/R-DATA checks are section 6.
Preserve existing work. Scripted tests use only org.kirill.freshshuffle.testapp
and isolated temporary/testbed epochs/media, never genuine stores or port 8765.
Link the actual APK/report, record observed versus pending phone checks, and
obtain a separate request before starting 20.

2026-11-30 prerequisite update: focused 10 repair/replay/review passed. Its
correctness gate is cleared; no Android build, device check or M2 result is
claimed. Next: separately request this connected tracer implementation.

## Execution record

### 2026-11-30, session 1: setup, toolchain and core port (checkpoint; ticket open)

Baseline: HEAD 020ef401f1dd663134d3d58cf76d986e6f4cb078 on
tickets-15-18-prototype-and-validation, with the ticket 10 and 12 working-tree
changes already present. Nothing was staged before this session. No Android
build, device check or algorithm validation is claimed here.

Host facts (first CheckOnly, mobile/build/reports/19-checkonly-20261130.json):
- Windows 11 build 26200, PowerShell 5.1. The execution policy is Restricted at
  every scope, so each script run uses a process-only -ExecutionPolicy Bypass.
- No JDK on PATH or JAVA_HOME, no Android SDK, no adb, no Android USB device.
- Windows Hypervisor Platform is present, so an emulator is plausible but
  unproven.
- GitHub, services.gradle.org, dl.google.com and Maven Central are reachable.
  The link is slow: the 205 MB JDK archive took 31 minutes and the 140 MB
  Gradle archive 59, with dropped connections that the resumable downloader
  recovered from.

Pins checked against the official pages on 2026-11-30. Values are in
mobile/toolchain.lock.json:
- Gradle 9.5.0 is AGP 9.3's minimum and default. Its distribution and
  wrapper-jar SHA-256 were read from services.gradle.org.
- Temurin 21.0.13.1+2: the published SHA-256 equals the contract's.
- Kotlin 2.4.21 lists Gradle 7.6.3 to 9.7.0 and AGP 8.5.2 to 9.3.1.
  Compose Multiplatform 1.12.2 maps to Jetpack Compose 1.12.1.
- AGP 9.3.3 exists and carries Windows and R8 fixes. 9.3.1 stays pinned unless
  the real build meets one of those defects; that would be reported first.

Deviations found so far, each a routine technical correction:
- platforms;android-37 is not published. API 37 exists only as android-37.0,
  android-37.1 and android-37.2. The lock pins platforms;android-37.0 and the
  build selects it with compileSdk 37, minor API level 0. Not yet proven by a
  build.
- androidx.activity:activity-compose is needed by the app module and is not
  supplied by the Compose plugin. 1.12.4 is pinned, the release line of the
  Compose 1.12.1 that Compose Multiplatform 1.12.2 maps to.
- FFmpeg is absent. The tracer's disposable MP3 tones are encoded with the
  lameenc 1.9.0 wheel kept under mobile/.local (nothing installed user-wide).
  The fixture-encoder decision for 20 stays open.
- mobile/tools/tracer_run.ps1 and mobile/tools/make_tracer_media.py are
  additions to the contract's tool list, plus bootstrap.ps1's optional
  -WithEmulator (emulator and system image, same license gate).
- mobile/tools/core_probe.ps1 with mobile/tools/core-probe/ is an interim
  JVM-only check of the core for the time before the SDK exists. It compiles
  the same sources but does not replace :core:jvmTest.

Verified in this session:
- bootstrap.ps1 -CheckOnly and -Prepare run. Prepare downloaded the JDK (two
  resumed attempts) and Gradle (one), verified both SHA-256 values, generated
  the wrapper with that distribution, and the wrapper jar equals Gradle's
  published checksum. The committed wrapper then accepted the seeded
  distribution without a second download. Prepare stops at the SDK license gate
  with exit 3 by design.
- mobile/tools/inspect_m1.py: 22 checks pass on the saved scoped-history M1
  result, including current-tree identities and the two scoped-history cases.
- python -m validation.replay --all: 28 fixtures, 1,034 actions, 0 differences.
- mobile/tools/verify_export.py and its tests (14 pass): the verifier's own
  derivation reproduces all 28 fixtures, the hand-written boundary cases hold,
  and each named package defect fails with its contracted exit code.
- make_tracer_media.py produced 9 disposable tones (8 plus a retagged twin
  whose audio bytes are identical and whose file hash differs).

Written but NOT verified:
- All Kotlin: the shared core (mobile/core) with its fixture and boundary
  tests, the shared screen (mobile/sharedUi) and the Android tracer (catalog,
  fingerprint, playback, storage, export, activity, instrumentation test).
  None of it has compiled yet. The first compile (an interim JVM probe, using
  the verified Gradle 9.5.0) was still downloading the Kotlin toolchain at
  about 21 KB/s through the host's proxy when this was written. Expect compile
  errors; three were already found and fixed by reading.
- The real Gradle project has not been configured or built: it needs the SDK.
- tracer_run.ps1 and core_probe.ps1 parse and get as far as their
  prerequisites; their real work has not run.

Not done at all: no APK, no emulator, no device run, no exported package, no
tracer-replay.json, no independent Standards and Spec review, no dependency
locks or verification-metadata.xml, no 19-tracer.md report.

Pending, in order:
1. USER ACTION: accept the Android SDK License Agreement at
   https://developer.android.com/studio/terms. No SDK component has been
   downloaded and none will be until then.
2. Compile the Kotlin and fix what the compiler finds, then get the fixture
   tests green: first with mobile/tools/core_probe.ps1 (needs no license),
   then as :core:jvmTest in the real project once the SDK exists.
3. After acceptance: bootstrap.ps1 -Prepare, and -Prepare -WithEmulator for
   the headless emulator (about 1.36 GB more on a slow link).
4. The real build through build.ps1, then dependency locks and
   verification-metadata.xml after reviewing the generated hashes.
5. tracer_run.ps1 on the emulator, then verify_export.py in a fresh process.
6. Independent Standards and Spec review of the shared rules, store and export.
7. mobile/build/reports/19-tracer.md, and the phone rows observed or pending.

Local-only evidence, ignored by Git and needed again to resume:
mobile/.local (JDK, Gradle, wrapper cache, dependency cache, encoder wheel),
mobile/build/reports (CheckOnly, Prepare, inspect, replay and test logs),
and mobile/build/test-media.

### 2026-11-30, same day: run evidence committed so the ticket can move devices

The user approved committing the saved M1 run records, to finish ticket 19 on
another device:
- Committed from validation/runs, 44 files and 640 KB, for both av3-m1 and
  av3-m1-scoped-history: the result, review and index files; the scoped run's
  baseline record and round1 and round2 results; and the pin list and
  attributable patch of each review target.
- Still ignored: the frozen source copies inside the review targets (33 MB)
  and the runtime stores. The final review target is reproducible from commit
  2321fdc (all 157 pinned files match); the superseded rounds 1 and 2 can be
  rebuilt from their pins and patches. Nothing in tickets 19 to 21 reads the
  frozen copies.
- Found on the way: the saved identities were computed over one machine's
  working-tree bytes with mixed line endings (37 files LF, 10 CRLF), so the
  byte-exact inspect_m1.py failed in a fresh clone with either autocrlf
  setting (37 files "changed" in one, 11 in the other). It now compares each
  file modulo line endings; a real change still alters every form.
- Also for stable identities across devices: the app's core source hash is
  computed over LF-normalized text, and mobile/.gitattributes pins the core
  sources to LF and the batch and PowerShell scripts to CRLF.
- Verified in fresh clones with autocrlf=true and autocrlf=false: inspect_m1.py
  passes 22 checks, validation.replay --all gives 28 fixtures and 0
  differences, the verifier's 14 tests pass, and the four PowerShell tools run
  and stop at their named prerequisites with exit 2.
- Not changed: the build contract's sentence calling the run files ignored.
  That file is part of the identity the M1 evidence records; editing it would
  make inspect_m1.py report drift until M1 is re-run and re-reviewed. Fold the
  correction into the contract's next reviewed revision. The validation
  package's own identity (validation/manifest.py) also stays byte-exact, which
  belongs to tickets 10 and 18.
