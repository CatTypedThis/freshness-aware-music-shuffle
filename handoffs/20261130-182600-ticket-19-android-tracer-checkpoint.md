# Handoff: ticket 19 Android tracer, checkpoint before the SDK license decision

Written 2026-11-30 at the user's request, at a pause. Branch
`tickets-15-18-prototype-and-validation`, pushed to
https://github.com/CatTypedThis/freshness-aware-music-shuffle (the branch is
new on the remote; `main` is untouched).

## Objective and current status

Ticket 19 builds the first connected Android slice: phone music access, a
stable queue, background audio, a listening record, saved state, restart,
export, and an independent replay. Governing records: the ticket
`.scratch/freshness-aware-shuffle/issues/19-build-android-tracer.md` (read its
Execution record first), `specs/android-mvp.md` and
`specs/android-execution.md` (sections 1 to 5 and 7).

Status: the ticket is open and far from its acceptance. What exists is the
toolchain work, the Python-side prerequisites and verifier, and a full first
draft of the Kotlin core and Android tracer. What does not exist yet is any
compiled Kotlin, an APK, an emulator or device run, an exported package, or the
independent review.

| Area | State |
| --- | --- |
| Toolchain scripts (bootstrap, build, tracer_run, core_probe) | Written; bootstrap's CheckOnly and Prepare observed working, and the wrapper ran from the seeded distribution; tracer_run and core_probe parse-checked only |
| JDK 21.0.13.1+2, Gradle 9.5.0, wrapper | Downloaded, SHA-256 verified, under `mobile/.local` (ignored) |
| Android SDK | Not downloaded: waits on the user's license decision |
| `inspect_m1.py` | 22 checks pass here and in a fresh clone with either line-ending setting |
| M1 run evidence (`validation/runs`) | Committed: the result, review and index files of both runs; the frozen review copies stay ignored |
| `validation.replay --all` | 28 fixtures, 1,034 actions, 0 differences |
| `verify_export.py` and its tests | 14 tests pass, including parity with all 28 fixtures |
| Kotlin: `mobile/core`, `mobile/sharedUi`, `mobile/androidApp` | Written, never compiled |
| Real Gradle build, emulator tracer, review, report | Not started |

## Decisions and rationale

- The Android SDK License Agreement is the user's decision alone. The ticket 12
  contract forbids the script from accepting terms, and Google conditions even
  the command-line tools download on it. Nothing SDK-related was downloaded.
- Commits by provenance. The working tree held reviewed but uncommitted
  work from tickets 10, 12 and 18 that ticket 19 builds on (the listening/3
  engine, the 28 `portable-v3` fixtures, the two Android specs, ticket records
  and map). That went into its own clearly labelled checkpoint commit. Ticket
  19's own work is the second commit. The run evidence and the cross-device fixes
  are the third. Nothing is mixed inside one commit.
- Run evidence is in Git (the user's decision, 2026-11-30, so the ticket can be
  finished on another device). The result, review and index files of both M1
  runs are committed, with the scoped run's baseline record, its round results
  and the pin list and attributable patch of each review target (44 files,
  640 KB). The frozen source copies (33 MB) and runtime stores stay ignored.
  Nothing in tickets 19 to 21 reads them: the final review target is
  reproducible from commit `2321fdc` (all 157 pinned files match), and the
  superseded rounds 1 and 2 can be rebuilt from their pins and patches.
- The build contract (`specs/android-execution.md`, section 1) still says the
  run files are ignored. It was deliberately not edited. That file is part of
  the identity the M1 evidence records, so editing it would make
  `inspect_m1.py` report drift until M1 is re-run and re-reviewed. Fold the
  correction into the contract's next reviewed revision; the root
  `.gitignore` comment records the decision meanwhile.
- `platforms;android-37` does not exist. The lock pins `platforms;android-37.0`
  and the build selects it with `compileSdk 37`, minor API level 0. Unproven
  until a build runs.
- `androidx.activity:activity-compose` 1.12.4 is added for the app module. It
  is not supplied by the Compose plugin and matches the Compose 1.12.1 line.
- The interim core probe (`mobile/tools/core_probe.ps1` and
  `mobile/tools/core-probe/`) exists because `:core` applies the Android
  library plugin and cannot configure without the SDK. It compiles the same
  sources as a plain Kotlin/JVM project. It is not a substitute for the required
  `:core:jvmTest`, which runs once the SDK exists.
- FFmpeg is absent, so the disposable MP3 tones come from the `lameenc` 1.9.0
  wheel under `mobile/.local`. The fixture-encoder question for ticket 20 stays
  open.
- Every script run uses a process-only `-ExecutionPolicy Bypass`: the host's
  execution policy is Restricted at every scope.

## Completed work and verification

Verified:
- `mobile/tools/bootstrap.ps1`: `-CheckOnly` inventories JDK, Gradle wrapper,
  SDK packages, adb, devices, hypervisor facts and unaccepted terms, and exits 2
  when something is missing. `-Prepare` downloads with resume and SHA-256
  checks, generated the wrapper with the verified Gradle 9.5.0 (the wrapper jar
  equals Gradle's published checksum), seeds the wrapper's distribution cache
  (the committed wrapper then ran from it), and stops at the license gate with
  exit 3.
- `mobile/tools/inspect_m1.py --require-scoped-history`: exit 0, 22 checks.
- `python -m validation.replay --all`: exit 0.
- `python -m unittest mobile/tools/tests/test_verify_export.py`: 14 tests, OK.
- `mobile/tools/make_tracer_media.py`: 9 tones under `mobile/build/test-media`.
- Fresh clones of the branch, one with `autocrlf=true` and one with
  `autocrlf=false`, checked out from nothing but Git: `inspect_m1.py` passes
  22 checks, `validation.replay --all` gives 28 fixtures and 0 differences, the
  verifier's 14 tests pass, and the four PowerShell tools run and stop at their
  named prerequisites with exit 2 (no toolchain there). `gradlew` and the core
  sources are LF in both clones; the batch and PowerShell files are CRLF.

Found on the way, and fixed: the saved M1 identities were computed over one
machine's working-tree bytes with mixed line endings (37 files LF, 10 CRLF).
Git converts line endings on checkout, so the old byte-exact `inspect_m1.py`
failed in both fresh clones (37 files "changed" in one, 11 in the other). It
now accepts a file whose content equals the recorded hash in any one of three
forms (as checked out, LF, CRLF); a real change alters all three, so drift is
still reported. The app's source hash is computed over LF-normalized text and
`mobile/.gitattributes` pins the core sources to LF, so a queue bundle's
implementation identity does not change with the device.

Written, not verified: all Kotlin. Three defects were found and fixed by
reading before any compile (a wrong pair shape in the runtime tape builder,
two private extension functions the reprojection needs, a test's wrong block
size). Expect more from the compiler.

## Relevant artifacts

- Commits on the branch, oldest first: `2321fdc` (checkpoint of the earlier
  reviewed work, tickets 10, 12, 18), `63e9e74` (ticket 19's first session),
  then `Evidence: commit M1 run records and make checks hold across devices
  (tickets 10, 19)`. Find them with `git log --oneline -4`.
- Committed and needed to resume: everything under `validation/runs/` that
  `inspect_m1.py` reads, `validation/fixtures/portable-v3/`, the two Android
  specs, and `mobile/`.
- `mobile/toolchain.lock.json`: every archive, checksum and source of the
  checksum.
- Local only, ignored by Git, on the first machine only:
  - `mobile/.local`: JDK, Gradle, wrapper cache, Gradle dependency cache
    (partly filled), the encoder wheel, backups, and an older copy of the
    probe project (`core-probe/`, superseded by `mobile/tools/core-probe/`).
  - `mobile/build/reports`: `19-checkonly-20261130.json`,
    `19-prepare-20261130.json`, `19-inspect-m1.json`, `19-replay-all.json`,
    `19-probe-test.txt` (the core probe's log).
  - `mobile/build/test-media`.
  - The frozen review copies under `validation/runs/*/review-target*/`.
- The license: https://developer.android.com/studio/terms

## Open questions, blockers and risks

1. Blocker, user decision: acceptance of the Android SDK License Agreement.
   Everything Android-side waits on it.
2. Risk: the Kotlin has never compiled, across about 30 files. The Media3,
   Compose Multiplatform 1.12 and AGP 9.3 APIs were written from stable-API
   knowledge and were not checked against 9.3.1 or 1.11.1 signatures.
3. Risk: the Gradle 9.5 `compileSdk { version = release(37) { minorApiLevel = 0 } }`
   form and the app module's `compileSdk = 37` plus `compileSdkMinor = 0` come
   from the official plugin page and community reports. Unproven.
4. Risk: the instrumentation tracer (`mobile/androidApp/.../TracerInstrumentedTest.kt`)
   drives the export through the system document picker by accessibility text
   ("Export evidence", "SAVE"). It will need debugging on a real emulator.
5. Slow link: the first Gradle run filled about 340 MB quickly, then one Kotlin
   artifact arrived at about 21 KB/s. The host routes Java's traffic through a
   local proxy (the remote address was in the proxy's fake-IP range), while a
   plain curl from Maven Central reached about 120 KB/s. The optional emulator
   and system image are another 1.36 GB. If the user has an HTTP proxy port,
   Gradle can be given `-Dhttps.proxyHost` and `-Dhttps.proxyPort`; that is the
   user's setting to supply. The JetBrains cache redirector was faster in a
   sample but was not used: the contract limits repositories to Google, Maven
   Central and the Plugin Portal, and a mirror is a trust decision.
6. Tool pitfall on this host: patching files through a Bash heredoc unescapes
   backslashes once (a `b"\\x01"` became a real control byte and a `'\\n'`
   became a newline). Use the Edit and Write tools for anything with escapes.
7. At the time of writing a background core probe may still be running on the
   first machine. Its result lands in `mobile/build/reports/19-probe-test.txt`;
   the last line is `probe test exit=<code>`.
8. `inspect_m1.py` compares the working tree with the recorded M1 identity.
   Any later change under `validation/` or `specs/`, even a new file there,
   makes it report drift. Then either re-run and re-review M1, or record that
   the drift is unrelated. Nothing under those paths changed after the run.
9. The validation package's own identity (`validation/manifest.py`) stays
   byte-exact. A future M1 run on a device with other line endings will record
   a different tree hash for identical content. That belongs to tickets 10 and
   18, not to 19.

## Exact next action

Nothing has to be copied by hand to the other device: the M1 evidence is in
Git, and the checks below were run in fresh clones.

1. Ask the user whether they accept the Android SDK License Agreement. If yes,
   from the repository root:
   `powershell -NoProfile -ExecutionPolicy Bypass -File mobile/tools/bootstrap.ps1 -Prepare -AcceptAndroidSdkLicense -WithEmulator`
   (expect a long download; rerun the same command to resume). Then
   `powershell -NoProfile -ExecutionPolicy Bypass -File mobile/tools/bootstrap.ps1 -CheckOnly`
   must report `ready=True`.
2. In parallel, and independent of the license, compile the core and run its
   fixture tests through the interim probe. From the repository root:
   `powershell -NoProfile -ExecutionPolicy Bypass -File mobile/tools/core_probe.ps1`
   It needs only the JDK that `bootstrap.ps1 -Prepare` already put under
   `mobile/.local` (on another clone run `-Prepare` first; its JDK and Gradle
   steps need no license). Fix compile errors until `PortableFixtureTest` and
   `ListeningBoundaryTest` pass. Record the result in the ticket's Execution
   record. Downloads were slow on the first host (see risk 5).
3. Then continue the ticket's pending list in order (SDK, real build, locks,
   emulator run, review, report, phone rows).

## Suggested skills for the receiving agent

- `implement` to continue ticket 19 from its Execution record.
- `diagnosing-bugs` when the build or the emulator run fails in an unclear way.
- `code-review` at the review step: the execution contract requires independent
  Standards and Spec review of the shared rules, store and export before they
  are accepted.
- `wayfinder`: ticket 19 stays open; when it is finished, suggest the next step
  (ticket 20) explicitly and add no new ticket without telling the user first.
