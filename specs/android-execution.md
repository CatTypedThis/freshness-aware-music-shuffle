# Android implementation contracts

Version: android-execution/1. Date: 2026-11-30. Owner: ticket 12.
Status: independently reviewed contract. Companion: [product specification](android-mvp.md).
All paths below are repository-relative and all commands run from repository root
in PowerShell unless stated otherwise. `mobile/` does not yet exist. These are
required deliverables and command interfaces for 19-21, not claims of working
tools, passed builds or an APK. No app implementation occurs in ticket 12.

## 1. Baseline, decisions and known prerequisites

Specification work began at clean HEAD
020ef401f1dd663134d3d58cf76d986e6f4cb078 on
tickets-15-18-prototype-and-validation. Recheck actual HEAD/index/worktree at each
task; preserve pre-existing modifications and never commit mixed work blindly.
No Windows genuine-store migration/import is approved. Do not start the live
prototype server or open genuine prototype/data during automated verification.

11 selected KMP core plus Compose shared UI with Android-native adapters. This
route shares the rules and screens intended for iOS while preserving Android
media lifecycle control. Android-only would simplify initial setup but discard
the approved up-front sharing; shared rules/native separate UIs would duplicate
screen work. Both are superseded choices, not unresolved menus. Persistent-store
default: platform SQLite behind a narrow storage port, using SQLiteOpenHelper on
Android. This avoids a bundled database/KSP dependency while keeping transaction
control; Room could supply generated query/migration tooling but is unnecessary
for the initial bounded schema. No server, hosted database or paid system is
required. Profile before changing this choice.

### M1 handoff audit

The saved result validation/runs/av3-m1/m1.json reports 158 tests, 1,152 applicable
assertions and 26 fixtures with no failures. The independent review is in that
run directory. Quantitative/listening remain not_run, validated false. Those
runtime files are ignored and must be preserved as evidence, not assumed present
in a fresh clone. Fixture manifests/index are committed portable inputs.

Ticket 10 scoped-history amendment: listening/3, portable-v3/1 at
validation/fixtures/portable-v3 (28 scenarios). The supplemental result is
validation/runs/av3-m1-scoped-history/m1.json and its independent-review.md.
Require a passing, independently reviewed supplement before 19's domain port;
keep the original av3-m1 result and portable-v2/1 fixtures unchanged.

The policy action accepts apply_history (default false). A checked operation
accepts history_scope = {routes: [[source, destination], ...], start_seq, end_seq}.
The saved range is half-open [start_seq, end_seq) over original action ordinals
of source facts, with 0 <= start <= end <= operation cutoff (current seq).
Explicit scope permits reapplying an unchanged setting. If omitted, select only
routes whose effective old/new modes differ and range [0, cutoff); general
changes therefore preserve explicit exceptions. Canonicalize/deduplicate route
pairs; reject unknown/direct routes, malformed ranges and scope without the box.
Finalize any open encounter before applying. A range may select individual
source facts within an encounter; one partial destination effect per encounter
and a single upgrade to full still apply in original fact order.

Each immutable meaningful/qualified source fact carries the encounter's original
policy and policy_epoch, even when settings changed mid-encounter. Retain ordered
direct-credit increments so membership tombstones and changed cycle numbers do
not erase subsequent direct listening; selected imports still reset credit at
their original chronological positions. Publish only selected destinations. History
operations persist chosen policy, canonical scope, cutoff and shadow checksum.
Rebuild in original order with the latest matching saved route/range operation;
unmatched facts retain their original encounter policy. Never import imports or
recompute genuine source qualifications. Preserve direct effects, original times,
future-only epochs outside the range, queue hashes and idempotency across reload.
The scoped-history-epochs portable case covers disable/enable, explicit exception,
unrelated routes, direct credit, bounded range and restart. scoped-history-credit covers removed-member credit
and removal of an imported cycle rollover followed by direct accumulation. Missing review or
result remains a gate failure. This amendment authorizes no M2/full campaign.

The phone specification owns current behavior; Python queue-edit refusal on a
playing entry is an internal precondition, not a UI policy. The coordinator
finalizes it before removal/deletion and then advances or stops. Test this adapter
sequence. Full weights-only/oldest-first own-rule checks remain required before
21 ships them; 19's B/A/uniform port is not blocked on M2.

## 2. Compatible toolchain and setup contract

Pins below are a compatible proposed build set checked against official docs
2026-11-30, not a locally proven build. Do not use dynamic/latest dependency
versions. First 19 milestone proves this set with the real integrated build;
an incompatible resolver/build result returns evidence before an upgrade choice.

| Component | Pin and reason |
| --- | --- |
| JDK | Eclipse Temurin 21.0.13.1+2, Windows x64 HotSpot. JDK 21 avoids the AGP 9.3.1 lint/JDK17 removeLast issue recorded as fixed in 9.3.2. JVM target 17. |
| Gradle | Wrapper 9.5.0 bin; wrapper JAR/properties/scripts committed, distribution SHA-256 required. AGP 9.3 requires 9.5. |
| Kotlin | org.jetbrains.kotlin.multiplatform and org.jetbrains.kotlin.plugin.compose/serialization 2.4.21. Official KMP compatibility includes AGP through 9.3.1 and Gradle through 9.7. |
| AGP | com.android.application and com.android.kotlin.multiplatform.library 9.3.1. Do not combine application and KMP plugins in one module or use legacy com.android.library for KMP. |
| Compose | org.jetbrains.compose 1.12.2, compiler plugin 2.4.21; Compose dependencies from this plugin's accessors, not unrelated Jetpack BOM overrides. |
| Android | minSdk 33, compileSdk/targetSdk 37; build-tools 36.0.0. No preview SDK/NDK/codecs required for the Android path. |
| Media | androidx.media3 media3-exoplayer, media3-session and media3-extractor 1.11.1, same version throughout. No streaming/codec-extension modules. |
| Shared runtime | kotlinx-coroutines-core/android/test 1.11.0; kotlinx-serialization-json 1.13.0; kotlin-test at 2.4.21. Plain dependency injection, no DI framework. |
| Persistence | Android framework SQLiteOpenHelper, schema mobile-store/1; actual SQLite version recorded per device, no claim it is constant across APIs. Use only API33-supported SQL. No Room/KSP or bundled native SQLite dependency. |
| Test runner | JUnit 4.13.2 for JVM; androidx.test:runner/core 1.7.0 and androidx.test.ext:junit 1.3.0 for instrumentation, runner androidx.test.runner.AndroidJUnitRunner. These are test-only dependencies. Compose screen/state checks use a test-only bridge plus device accessibility observations. |

Bootstrap artifacts: JDK zip
OpenJDK21U-jdk_x64_windows_hotspot_21.0.13.1_2.zip, SHA-256
bbebea1469996b276683c9299c227b294f85c847039c82633218186a4ad4fbf2,
from [Temurin release](https://github.com/adoptium/temurin21-binaries/releases/tag/jdk-21.0.13.1%2B2).
19's setup helper downloads verified tools to mobile/.local (ignored), never
changes system Java/PATH or user-wide settings. It discovers an existing SDK
first, reports SDK licenses requiring user acceptance, and never auto-accepts
legal terms. Download Android command-line tools from the official SDK page and
record exact archive URL/checksum in mobile/toolchain.lock.json before use.
Verify the vendor checksum; if no trusted checksum is available, stop setup at
that artifact. Install platform-tools, platforms;android-37 and build-tools;36.0.0.
Lock actual command-line/platform-tools package revisions and repository metadata
hashes in toolchain.lock.json. No version is inferred from a cache directory.

19 must deliver tools/bootstrap.ps1 before using the future command:

```powershell
powershell -NoProfile -File mobile/tools/bootstrap.ps1 -CheckOnly
powershell -NoProfile -File mobile/tools/bootstrap.ps1 -Prepare
```

CheckOnly reports discovered paths, Java/SDK/package versions and missing terms
without modifying tools; Prepare acquires missing approved free tools after any
required license action. It records paths in ignored mobile/.local/env.json.
Build helper mobile/tools/build.ps1 reads that file, sets process-only JAVA_HOME/
ANDROID_HOME and invokes the committed wrapper. It is a build tool, not an app
launcher. Generate wrapper using the SHA-verified 9.5.0 Gradle distribution and
verify wrapper/distribution artifacts against Gradle's official checksums; never
copy a random wrapper JAR or reuse an unknown cached Gradle.

Keep repositories to google(), mavenCentral(), gradlePluginPortal() for plugins.
Commit libs.versions.toml, dependency locks and verification-metadata.xml, reviewing
trust before accepting generated hashes. Inspect resolved versions/minSDK/API
requirements in the first build; declarations alone do not prove compatibility.
Report licenses of shipped dependencies (Apache/MIT/GPL-with-Classpath-Exception
for the build JDK as applicable); no paid dependency or extra service.

Primary evidence:
[KMP matrix](https://kotlinlang.org/docs/multiplatform/multiplatform-compatibility-guide.html),
[Compose compatibility](https://kotlinlang.org/docs/multiplatform/compose-compatibility-and-versioning.html),
[Compose compiler](https://kotlinlang.org/docs/multiplatform/compose-compiler.html),
[AGP 9.3 requirements and fixes](https://developer.android.com/build/releases/agp-9-3-0-release-notes),
[Kotlin/R8 requirements](https://developer.android.com/build/kotlin-support),
[Android KMP plugin](https://developer.android.com/kotlin/multiplatform/plugin),
[Media3 versions](https://developer.android.com/jetpack/androidx/releases/media3),
[coroutines 1.11.0](https://github.com/Kotlin/kotlinx.coroutines/releases/tag/1.11.0),
[serialization 1.13.0](https://github.com/Kotlin/kotlinx.serialization/releases/tag/v1.13.0),
[AndroidX Test stable versions](https://developer.android.com/jetpack/androidx/releases/test),
[Gradle checksums](https://gradle.org/release-checksums/),
[SDK tools](https://developer.android.com/studio#command-tools).

## 3. Files, modules and interfaces

Create mobile/settings.gradle.kts, build.gradle.kts, gradle.properties,
gradle/libs.versions.toml, gradle/verification-metadata.xml, gradle/wrapper/* and
gradlew/gradlew.bat. Project modules :core, :sharedUi, :androidApp. Common package
prefix org.kirill.freshshuffle, source folders correspond to the table below.
Do not create all layers first and postpone the connected tracer.

| Owner | Concrete paths to create/extend | Responsibility |
| --- | --- | --- |
| 19 | mobile/core/src/commonMain/kotlin/org/kirill/freshshuffle/model/Models.kt | TrackId/PoolId/EncounterId/QueueEntryId, immutable snapshots, typed versions and results. |
| 19 | same prefix shuffle/{ShuffleEngine,DrawTape,AlgorithmRegistry}.kt | Pure generation, recorded/runtime draw providers, immutable registry. No Android types/system clocks. |
| 19 | same prefix history/{ListeningReducer,HistoryRouting,CoverageState}.kt | Delivery/source facts, scoped destination projections and cycle rules. |
| 19 | same prefix evidence/{Event,EventEnvelope,ExportManifest}.kt and ports/{Clock,Store,Catalog,Player}.kt | Versioned schema, injected time and native adapters. |
| 19 | mobile/core/src/commonTest/kotlin/org/kirill/freshshuffle/{PortableFixtureTest,ListeningBoundaryTest}.kt | Portable action/input/tape conformance and native accounting adapter boundaries. |
| 19 | mobile/core/src/jvmTest/kotlin/org/kirill/freshshuffle/FixtureFiles.kt | Load repo fixtures via canonical path; reject genuine paths. No fixture regeneration. |
| 19 | mobile/androidApp/src/main/kotlin/org/kirill/freshshuffle/catalog/{MediaCatalog,PayloadFingerprint}.kt | MediaStore enumeration/read-only extractor fingerprint. |
| 19 | same prefix playback/{PlaybackService,PlaybackCoordinator,DeliveryClock}.kt | MediaSessionService, sequential ExoPlayer, boundary flush/persist, audio focus/lifecycle. |
| 19 | same prefix storage/{AppDatabase,JournalStore,SnapshotStore}.kt | SQLiteOpenHelper, transactional events/projections/queues and immutable attachments. |
| 19 | same prefix transfer/{EvidenceExporter,BackupManager}.kt | Consistent package creation and staged restore. Tracer export first, full backup in 20. |
| 19 | mobile/sharedUi/src/commonMain/kotlin/org/kirill/freshshuffle/ui/{App,PlayerScreen,PlayerState}.kt | Shared functional tracer screen and injected state/actions. |
| 19 | mobile/androidApp/src/main/{AndroidManifest.xml,res/xml/backup_rules.xml,res/xml/data_extraction_rules.xml} and kotlin/org/kirill/freshshuffle/MainActivity.kt | Permission/service declarations, backup exclusions and UI/controller host. |
| 19 | mobile/tools/{bootstrap.ps1,build.ps1,verify_export.py,inspect_m1.py} | Tool setup, wrapper commands, independent verifier and evidence hash checks. |
| 20 | catalog/{SafCatalog,IdentityReconciler,ArtworkCache}.kt; playback/QueueController.kt; storage/{Migration,Compactor}.kt under androidApp prefix | Full catalog/access/identity, queue edits/recovery, compaction and migration. |
| 20 | sharedUi common prefix {LibraryScreen,QueueScreen,PoolsScreen,HistoryScreen,SettingsScreen}.kt | Daily workflow and accessible actions. |
| 20 | mobile/androidApp/src/androidTest/kotlin/org/kirill/freshshuffle/AcceptanceInstrumentationTest.kt | Isolated AndroidJUnitRunner tests for SQLite/permission/recovery/identity, targeting only testbed. |
| 20 | mobile/tools/{make_test_media.py,resource_workload.py,device_check.ps1} | Generated format variants, isolated growth workload and sanitized device evidence collection. |
| 21 | core common prefix evidence/{ExplorationPolicy,Feedback,RecordingHealth}.kt | Exact eligibility/count/ranking, immutable context/corrections and gaps. |
| 21 | sharedUi common prefix {AlgorithmOptions,FeedbackScreen,EvidenceScreen,RoutingScreen}.kt | Active/next options, scoped switches/checkbox, optional historical feedback and evidence health. |
| 21 | core/src/commonTest corresponding {ExplorationPolicyTest,FeedbackContextTest,RoutingScopeTest}.kt | Meaningful boundary/provenance/integrity cases from section 6. |
| 26 later | core common prefix ports/ContributionTransport.kt; androidApp prefix transfer/{ContributionClient,ReceiptStore}.kt | Provider-neutral package/receipt contract; concrete provider files/config deferred until 11 chooses one. |

Configure :core and :sharedUi with KMP commonMain/commonTest, jvmMain/jvmTest,
androidMain and iosMain/iosTest via default hierarchy for iosArm64 and
iosSimulatorArm64. Android-KMP library plugin supplies Android target; application
plugin is only in :androidApp with built-in Kotlin. JVM target is the headless
host test consumer. Declare iOS targets but do not make Android check/build tasks
depend on native link tasks; Windows cannot prove Apple compilation. No iOS host
application/adapters are built here. Shared screens take state/action ports;
keep service, database, file URIs, OS permissions and native resource handles in
androidApp. Future iOS adapters implement those ports rather than moving Android
objects into common code.

Core contracts (actual signatures may use data classes with these fields):

```kotlin
interface ShuffleEngine {
    fun generate(input: GenerationInput, draws: DrawTape): GenerationResult
}
interface ListeningReducer {
    fun apply(state: HistoryState, observation: Observation): TransitionResult
    fun reproject(state: HistoryState, request: HistoryApplication): ProjectionResult
}
interface Store {
    suspend fun commit(expectedRevision: Long, batch: CommitBatch): CommitResult
    suspend fun snapshotForExport(): ConsistentSnapshot
}
interface Player {
    suspend fun activateCommittedQueue(queue: QueueSnapshot, startPaused: Boolean)
}
```

GenerationInput freezes track metadata/availability, pool members, per-destination
history/claims/counters, logical time, preferences, policy/config and versions.
GenerationResult contains full order, actual consumed draws, floor witnesses and
per-position diagnostics. HistoryApplication carries affected source/destination
routes, sequence range/cutoff, replacement policy and operation ID. Observations
retain event ID/source facts/original times independently of applied effects.
Store compares a monotonic revision; a mismatch refuses stale work without partial
publication. CommitBatch includes journal+derived state+queue changes and attachment
references. Materialize attachments in temporary files, verify/atomically rename,
then commit references; recovery deletes only unreferenced temporary/orphan files.
Store write success is required before player queue activation or health claims.

## 4. Store, replay and transfer contract

SQLite mobile-store/1 tables: epochs, event_envelopes (sequence unique per epoch),
source_encounters, source_transitions, policy_epochs, history_applications,
membership_operations, identity_resolutions, tracks, locators, pools, pool_members,
destination_projections, coverage_claims/tombstones, queues/queue_entries/revisions,
preferences, feedback/corrections/drafts, health_gaps, attachments/refcounts and
compaction_ranges. Derived rows are rebuildable, original source facts immutable.
Use WAL, foreign keys and serialized writer transactions off the audio callback.
Record schema version/migration history. A single authoritative ordered operation
stream must support every retained source fact; a parallel mutable summary is not
replacement evidence. Large cold queue snapshots are compressed immutable blobs.

Minimum source-fact fields: unique event/encounter/track/source-pool IDs, canonical
mapping version, encounter start/end and exact meaningful/qualification times,
duration/delivered totals, qualification kind, provenance/start cause, queue/entry/
revision, algorithm/config/numeric/listening versions, policy epoch, pool snapshot,
fixed-zone date and integrity status. Preserve membership/cycle/policy operations
and original applied effects needed to restore a future-only projection and to
reapply a selected route/range. A final total alone cannot reconstruct when a
threshold was crossed; preserve transition facts. Metadata is shared/versioned.

Evidence manifest mobile-evidence/1: installation/epoch, package/event versions,
source/build hashes, sequence ranges and known gaps, compaction ledger, snapshots,
actual random tapes, component SHA-256/byte lengths and per-range replay capability
(full_queue or history_only). Required schema validation rejects unknown mandatory
versions. Format JSON is canonical sorted-key UTF-8 without NaN/Infinity. Binary64
keys use hexadecimal strings; tolerances never apply to IDs/order/hashes. Do not
assume Kotlin and Python floating-number JSON formatting yields equal checksums;
hash exact archived bytes, with semantic conformance checked separately.

verify_export.py runs in a fresh Python process using standard library only.
It independently checks package structure/checksums/sequences, re-derives retained
queue order from draws and archived inputs, derives listening/routing/progress from
original observations, compares published projection hashes and explicitly reports
missing compacted queue detail. It must not import phone production code or call
validation.listener.World / validation.methods.generate. Existing independent
validation/replay.py is a reference for rules, not a proof that a second copy has
no common misunderstanding. Add direct approved-requirement cases, including the
scoped unrelated-route repro, as well as parity tests. Unknown versions produce
unsupported and nonzero exit, never skipped events or an intact/validated claim.

Exit contract: 0=all requested available checks pass, 2=corrupt/invalid package,
3=unsupported required version, 4=requested full replay unavailable. Default
verification may pass a valid history_only package but must output full_queue_replay
unavailable with the exact ranges. --require-full returns 4 for those ranges.
Output JSON includes integrity/history/queue/progress statuses and gaps; algorithm
quality always not_established. Backup verifier additionally validates restore
state; a verified evidence export alone is not a backup pass.
For history_only ranges, report delivery_interval_audit unavailable if checkpoints
were pruned; verify retained transition/total/projection consistency and the
pre-compaction verification anchor separately. Do not claim to have remeasured
delivered playback from compact final totals or simply trust a qualification flag
as full bookkeeping proof. Study-quality interval evidence remains protected until
its separately approved retention permits removal.

Export destination is deliberately chosen through SAF Create document. Prepare
from one consistent database/attachment snapshot, check working space, write and
verify before success. Cancellation leaves no claimed package/receipt and releases
grants/resources. ZIP readers reject escapes, absolute/duplicate member paths and
excessive expansion before writing. Backup restore stages into an isolated store,
integrity-checks and swaps only after explicit replacement intent; never merges
another epoch. Preserve old store until restore succeeds. Signing/OS grants/audio
are excluded. State reports insufficient space instead of deleting history.

## 5. Vertical milestones and exact commands

Commands listed here must be implemented with the named output contract by their
owner before use. They are not runnable today. Do not replace a required check
with a successful --help. Report missing tools/device as pending, never pass.

### 19: tracer through verified export

Prerequisites: reviewed 12, supplemental scoped-history repair/review in 10, readable
portable fixture hash index. First CheckOnly inventories JDK/SDK/adb/connected
devices without installation/reset. Do not select the personal phone for scripted
tests automatically. Explicit test package is the only automation target.

First useful milestone: build one screen that scans local MP3 via granted audio
read access, generates B through shared core, commits/plays its order through the
service with player shuffle off, records pause/seek/final interval, survives
restart paused, and exports a fresh-process-verified package. Prove an unchanged
rescan and one missing file. Use generated disposable audio for scripted runs;
observe real phone music only in the named manual tracer row. Then extend portable
fixtures to all 28 applicable scenarios and A/B/uniform, not disconnected shells.

```powershell
python -m validation.replay --all
python mobile/tools/inspect_m1.py --result validation/runs/av3-m1-scoped-history/m1.json --fixtures validation/fixtures/portable-v3 --require-scoped-history
powershell -NoProfile -File mobile/tools/bootstrap.ps1 -CheckOnly
& ./mobile/tools/build.ps1 -Tasks @(':core:jvmTest',':sharedUi:jvmTest',':androidApp:assembleTestbedDebug',':androidApp:lintTestbedDebug')
python mobile/tools/verify_export.py --package mobile/build/evidence/tracer.zip --require-full --out mobile/build/reports/tracer-replay.json
```

inspect_m1.py validates current fixture hashes and recorded source/spec identities,
contract pass, zero failures and independent-review pointers; the extra flag also
requires a supplemental recorded scoped-history case/review. Missing ignored run
artifacts fail with a named missing prerequisite; do not generate a fabricated
result or simply edit the old JSON to match a new source hash.

Invoke build.ps1 directly from PowerShell with the explicit @() array shown;
do not pass an array parameter across powershell.exe -File. build.ps1 accepts
-Tasks as a PowerShell string array, passes those exact tasks to mobile/gradlew.bat
with working directory mobile and exits with its status.
Define product flavors personal and testbed, dimension data, separate application
IDs/labels/stores. Never use applicationIdSuffix that accidentally tests personal.
Testbed instrumentation targets the testbed debug APK, not genuine install.
Build command output includes APK path/checksum; expected tracer path:
mobile/androidApp/build/outputs/apk/testbed/debug/androidApp-testbed-debug.apk.
tracer.zip is created by the testbed UI export and manually/bridge transferred to
the specified local evidence path, never synthesized to impersonate device proof.

Handoff: mobile/build/reports/19-tracer.md with source/tool/dependency/fixture hashes,
actual device/emulator facts, integrated observed steps, test output and gaps;
tracer.zip and tracer-replay.json, APK/checksum link. No physical access means
phone rows pending and 19 cannot claim full phone acceptance. Headless/emulator
checks may continue. No foreground takeover or automatic browser opening.

### 20: complete daily workflow and bounded storage

Build the full catalog/SAF/identity, pools, preferences, queue edits, manual play,
history, repeat/transport, native interruptions/restore and backup/compaction paths
from android-mvp/1. Keep passing tracer. Add a queue-edit integrated milestone
through persisted restart; then identity/permission recovery and full backup;
then resource/failure measurements. No performance campaign beyond the approved
workload and existing phone targets without a product question it will resolve.

```powershell
python mobile/tools/make_test_media.py --out mobile/build/test-media --seed 12
& ./mobile/tools/build.ps1 -Tasks @(':core:jvmTest',':sharedUi:jvmTest',':androidApp:testTestbedDebugUnitTest',':androidApp:connectedTestbedDebugAndroidTest',':androidApp:lintTestbedDebug')
python mobile/tools/resource_workload.py --tracks 10000 --days 365 --hours-per-day 2 --reshuffles-per-day 1 --out mobile/build/test-data/resource-year
powershell -NoProfile -File mobile/tools/device_check.ps1 -Package org.kirill.freshshuffle.testapp -Workload mobile/build/test-data/resource-year -Out mobile/build/reports/20-device.json
python mobile/tools/verify_export.py --package mobile/build/evidence/20-after-compaction.zip --out mobile/build/reports/20-replay.json
python mobile/tools/verify_export.py --backup mobile/build/evidence/20-backup.zip --out mobile/build/reports/20-backup.json
```

make_test_media.py creates only synthetic tones with clear filenames and a
manifest/checksums: short/normal MP3, AAC/MP4, Ogg Opus, FLAC and WAV; missing tags,
artwork, corrupt/unsupported samples; tag-only variants, relocated copy, unchanged
byte move and duplicate payload copies. Use a free FFmpeg build as a dev-only
fixture encoder, record exact binary version/source/license/checksum in its output.
If absent, report that prerequisite and install only from a verified free source;
do not bundle FFmpeg or transcode the user's files. No real songs in Git/export.

resource_workload.py emits portable actions, synthetic catalog/pool data and hash
manifest, not phone database size claims. 40 encounters/day x180 s, 15 s checkpoint
cadence, 365 queues, 10k metadata tracks with stable realistic-length IDs, 10 pools
of overlapping membership, 50 membership/policy/identity operations each, 365
optional feedback records with corrections on 10%, 100 simulated interrupted
encounters, all routing states and a final active queue. Generate compressible
and varied metadata cases. device_check imports these actions into an isolated
testbed epoch, invokes the real store/compactor, measures before/after byte totals
including WAL/attachments/caches, restarts and replays/export-verifies. Never
equate the desktop probe's sample SQLite size with phone resource acceptance.

Use controlled logical time to cross day30 and 128 MiB separately; add aggressive
reshuffle pressure until detail pruning triggers without a full-year queue archive.
Check essentials, current queue references, feedback links and fixed-zone exploration
against pre-compaction state. Apply new routing settings to saved facts after
pruning, including unrelated future-only epochs. Inject termination before/after
compaction ledger commit and attachment deletion, plus low-space/write-failure
paths. Old queue full replay must report unavailable, retained full ranges still
pass. This determines whether the retention policy is correctly implemented; a
failure blocks cleanup/release, not the availability of an upload provider.

device_check.ps1 accepts only the literal test package; rejects personal, alternate
aliases and unknown package IDs. It lists devices and requires an explicit selected
test serial when multiple devices exist; no automatic install/uninstall/reset.
It records model/API/build, declared permissions, SQLite version, data/code/cache
sizes, total PSS and raw timings using testbed's instrumentation interface.
Ordinary install into the personal package requires a linked reviewed APK and
the user's normal install action, with signing continuity. Do not parse or print
device serials/full content paths into shareable reports.

30 UI actions/5 cold launches; 30 ready-file audio starts; ten 10k full activations
per shipped mode (weights/oldest added in 21); first/cold/incremental scans; PSS
samples at steady, scanning and generation; thirty minutes screen-off; battery
three matched hours only when the device/output/reference can be controlled.
These are existing acceptance checks, not a simulation campaign. Record unavailable
measurement capability or noise as pending/inconclusive. Larger actual libraries
get reported observations without silently capping the catalog. Profile failures
before proposing feature/budget changes.

Handoff 20-daily-player.md plus raw 20-device.json, independent export/backup
verification and restore evidence, testbed APK and signed personal-release
candidate/checksum when signing is available. Report signing gaps; do not invent
a key or overwrite an existing one. Explicitly check data-preserving update from
the previous build and failed-migration rollback in testbed.

### 21: options, feedback, evidence and cable transfer

First integrated milestone: arm another algorithm without changing playback,
Shuffle to activate it, save context-linked feedback, restart and verify export.
Then routing UI/reprojection, exploration and historical skip-reason boundaries.
Implement the four normal algorithms plus diagnostic oldest first with own-rule
tests for controls. Keep the selected later comparator pending until selection/
parity contract exists; do not port an unselected proxy/deck.

```powershell
& ./mobile/tools/build.ps1 -Tasks @(':core:jvmTest',':sharedUi:jvmTest',':androidApp:testTestbedDebugUnitTest',':androidApp:connectedTestbedDebugAndroidTest',':androidApp:lintTestbedDebug',':androidApp:assemblePersonalRelease')
python mobile/tools/verify_export.py --package mobile/build/evidence/21-cable-export.zip --out mobile/build/reports/21-cable-replay.json
```

PersonalRelease requires externally supplied signing configuration; no committed
secrets/default destructive re-signing. Core tests must directly cover each case
in section 6; UI state tests use injected fake ports/temporary stores, instrumentation
uses testbed only. Phone cable check uses a deliberate user-selected export,
normal phone storage/MTP transfer and independent computer verifier, not adb
pull of a private live database. Verify displayed location/filename, cancellation,
low space and ID-only disclosure. A testbed cable transfer proves that path; later
personal exports remain user-directed. Handoff 21-options-feedback.md, APK/checksum,
cable package/report and observed/pending interaction rows. Next planning ticket
22 follows a useful player; no study launch button/protocol is invented.

### 26: deferred contribution seam, not an executable provider brief

Not ready. Future 11 must approve rollout, free provider/self-hosted route,
authentication, storage/privacy/operations and test destination. No credentials or
receipt endpoint exists now, so supplying a fake exact integration command would
be misleading. Amend this section and ticket 26 before executing it.
ContributionTransport takes a manifest/components and idempotency key; returns
either a verified signed/provider-authenticated checksum receipt for explicit
ranges or a retryable/permanent failure. ReceiptStore advances acknowledged
ranges only after validating receipt identity, hashes and completeness. Do not
ship privileged APK credentials, upload automatically or make playback depend on
network success. Keep editable tester nickname, internal installation identity,
manual fallback and readable/ID-only disclosure. Test interrupted/repeated/partial/
bad receipt and offline paths with a fake transport first; report actual private
destination receipt separately. Reconcile approved ordinary-detail expiry with
upload gaps/prerequisite availability honestly; never claim expired ranges sent.

## 6. Acceptance ownership and failure signals

Each row references android-mvp/1 and the named automated suite to create.
An empty suite or mirrored implementation assertions do not satisfy a row.
Physical rows need actual observations; no headless pass substitutes for them.

| Requirement | Owner / automated check | Physical observation / failure action |
| --- | --- | --- |
| R-CATALOG access/scan | 19/20 PermissionScanTest: deny/revoke/regrant, partial scan, inaccessible volumes | Grant/retry, SAF local tree, SD removal/remount if used. Unsupported access pending, never false deletion. |
| R-CATALOG identity | 19/20 PayloadIdentityTest: tag/move/duplicate/ambiguous/resolution per five formats | Phone rescan, moved/tag-edited disposable file and decoding each actual format. Fail recipe -> scope issue, no silent merge. |
| R-QUEUE stable edits | 19/20 QueuePersistenceTest: unique generated entries, explicit duplicates, removal/current finalize, pool delete, restart/revision/cancel | Exact order/position after restart, no second shuffle. Transaction mismatch preserves old state. |
| R-PLAYER transports | 19/20 PlaybackLifecycleTest: coordinator boundary ordering, failed file finite advance, focus intent state | Screen-off/background, lock-screen/notification, wired/Bluetooth, transient/permanent focus, unplug/reconnect, reboot/process death. No unsolicited audio. |
| R-HISTORY accounting | 19 PortableFixtureTest plus ListeningBoundaryTest: seek15s/subcheckpoint20s, 20+20 no credit, 40+40 qualifies160s, short natural end/seek, pause/mute/buffer/speed, nonzero clock restart | Phone delivered-time boundaries/final intervals and healthy <=15s crash uncertainty. Required write failure degrades health. |
| R-HISTORY routing | 10 supplemental fixture then 19/21 RoutingScopeTest: none/partial/full, exception/inherit, All Songs/other pools, original-source-only, per-pool cycles/tombstones, history checkbox off/on with mixed epochs/unrelated routes | Change settings during playback and reapply after detail expiry; queue unchanged. Scoped defect blocks history port acceptance. |
| R-SHUFFLE parity | 19 PortableFixtureTest: all applicable fixture inputs/tapes/actions/state/transitions, ties/adjacent keys, exact order; 21 ControlRulesTest for weights/oldest | Actual phone queue ordering; new implementation/random versions recorded. Missing selected comparator stays pending. |
| R-FEEDBACK context | 21 FeedbackContextTest: rating/comment/both/cancel, drafts/restart, queue changed before Save, whole/period/general context, optional track, correction/dedup | Save without audio interruption; historical skip reason still targets old encounter after mode/track change. No prompt/preference mutation. |
| R-EVIDENCE exploration | 21 ExplorationPolicyTest: 10/3, K/zero pool, duplicate tracks/transition IDs, two vs three dates, total vs per-day, travel/clock, version/config/pool buckets, carryover, ten manual songs while B active, moved vs unchanged entries, gaps/recovery/corrections, ranking ties/exclude active | Indicator only, explicit app-choose, no forced switch/rating, Not configured study. Invalid data retracts milestone with explanation. |
| R-DATA integrity | 19/20 JournalRecoveryTest and fresh-process verifier: commit failure, unknown version, checksum/gap/duplicate, snapshots, crash points and export consistency | Recording failure visible even when error event cannot persist. No silently healthy gap. |
| R-DATA transfer/recovery | 20/21 BackupRestoreTest: corrupt/truncated/unsupported backup, fresh grants, paused restore, upgrade/rollback, reset confirmation | Actual cable evidence export/computer verification; manual backup transferred and restore in disposable test install. No live DB copy. |
| R-RESOURCE retention | 20 CompactionEquivalenceTest and real-store resource workload: age/cap independently, protected references, ledger/crashes, after-prune history reapply/export | Data categories/old replay gaps visible; essential facts and active queue survive. Failure blocks compaction. |
| R-RESOURCE budgets/accessibility | 20/21 resource workload/device_check and shared screen state cases | Observe target size/PSS/latency/scan/audio/battery, 48dp/contrast/TalkBack/large text/reorder/reduced motion. Budget failure returns profile, hardware absence stays pending. |
| R-DATA privacy/signing | 19 manifest/package isolation; 20 migration/reset tests; 21 release APK audit | Only approved permissions, cloud/device-transfer exclusions checked where possible, correct signature on update, no sensitive export fields. No destructive reinstall. |

## 7. Isolation, handoff and review gates

All generated fixtures/actions/exports/reports go under mobile/build or temporary
directories, never genuine music files/stores. Reject personal package in scripted
test commands, require testbed epoch marker, and resolve canonical filesystem
paths before write/delete. Do not permit symlinks/junctions/aliases escaping the
test root. Native test media goes only into a clearly named disposable folder;
cleanup validates the resolved root before recursive operations. No scripted
listening in the genuine app, no API requests to prototype port 8765, no automatic
data reset. Genuine failures are investigated without corrupting evidence.

Build/run headlessly where possible; link the actual APK/report in chat. Do not
hand the user build commands as the deliverable, create an app launcher or open
foreground browser/apps. Device acceptance needing Kirill remains a short named
check, not a listening study. Record requested/observed results separately.

Before shared rule/store/export/compaction changes are accepted, independent
Standards and Spec reviews must inspect original requirements, pinned diff,
fixture/evidence identities and failure checks. Replay agreement alone cannot
prove rules both implementations misunderstand. Fix blockers and rerun affected
checks; do not broaden repeatedly without a concrete failure risk. Use existing
ticket records for milestone results, pending hardware checks and next action.

Recoverable checkpoints: preserve old store/snapshot before migrations; keep
rejected imports/restores separate; retain pre-compaction state until compact
facts/ledger publish; preserve the prior active queue on generation failure.
No automatic destructive migration/downgrade/uninstall, signing replacement,
unapproved provider, live-data conversion or semantic change. Return consequential
deviations to 11/12/18 with measured alternatives. iOS resource choices go to 11.

Suggested iOS follow-on handoff after useful Android: source/dependency lock,
portable tests and known ordering differences, screen/port inventory, pending
native catalog/player/persistence/export adapters, Mac/Xcode 26.4 compatibility
check on actual resources and physical iPhone/device-signing/distribution options.
No Apple developer subscription or distribution purchase is implied; research
free local testing options when that stage is authorized. Android completion
never claims these unavailable iOS compilation/audio checks passed.
