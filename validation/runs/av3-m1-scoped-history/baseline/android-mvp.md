# Provisional Android MVP specification

Version: android-mvp/1. Date: 2026-11-30. Owner: ticket 12.
Status: reviewed specification. Product decisions in 11/18 and the testing storage
policy below are approved; this document does not authorize an app build. B remains
provisional. Android delivery and algorithm validation are separate outcomes.

## 1. Authority and release boundary

Governing records: [12](../.scratch/freshness-aware-shuffle/issues/12-write-mvp-spec-and-plan.md),
[11](../.scratch/freshness-aware-shuffle/issues/11-decide-mobile-mvp-design.md),
[shared semantics](automated-validation.md) sections 3/4/9/11,
[scoped validation](automated-validation-snapshot.md),
[13](../.scratch/freshness-aware-shuffle/issues/13-define-observability-and-usage-event-contract.md),
and [CONTEXT](../CONTEXT.md). The current amendments supersede older global-history,
deck-comparator and unlimited-unsent-detail wording. The execution companion is
[android-execution.md](android-execution.md). No new tickets are created.

Deliver a useful offline Android 13/API 33+ local player through 19-21. Primary
device: Kirill's reported Galaxy A35 5G/Android 17. Actual model/API/build, SD use,
library size/formats and accessories remain unobserved. Scan that phone's library;
never assume the Windows 2,429 songs or copy Windows history. No account, network,
server or computer is needed for ordinary playback. Music files are read-only.

Kotlin Multiplatform owns shared rules; Compose Multiplatform owns shared screens.
Android catalog, playback, persistence and permission adapters are native.
Android works with some polish before iOS access becomes necessary. iOS follows
for friends/testers without waiting for Android finalization; Mac/Xcode, iPhone,
distribution scope and real iOS tests are separate prerequisites, not Android gates.
No paid tools/services, iOS implementation or store publication is approved.

First personal release includes manual verified evidence export/cable transfer
and restorable manual app-state backup. Direct private contribution remains 26,
deferred until friend testing and a provider decision. Formal study method and
targets belong to 22/27; the player shows Not configured until then. No mandatory
per-song response, automatic feedback prompt or automatic algorithm switch.
Deep-sea theming, preference sliders, frequent-skip prompts, streaming, file editing,
network artwork, equalization and cloud sync are outside this release.

## 2. Catalog, identity and access (R-CATALOG)

Use MediaStore.Audio across accessible local volumes. Request READ_MEDIA_AUDIO
only on deliberate library setup. Denial offers Retry/settings; revocation marks
locators inaccessible and preserves IDs/history/queues. No all-files, audio
capture or write-media access. Optional SAF tree selection takes only a persistent
read grant, scans explicitly granted locally readable trees and reports restricted
roots/provider failures. A cloud document grant is not offline availability.
Export/backup writes only to a separately user-selected destination document.

Scan cancellably off audio/UI threads. Publish complete batches with scan ID,
source and completion state; only a successful complete scan of a source can mark
its unseen locators unavailable. Partial/failed scans do not delete identities.
Browse Songs/Albums/Artists, search title/artist/album, rescan/results and show
missing/corrupt/unsupported media clearly. Missing tags use readable fallbacks;
artwork is lazy, locally sourced and cached within section 8's limits.

Keep random assigned TrackId separate from content/document URIs. First use of a
verified locator retains its TrackId across tag changes/rescan. On locator loss,
match the complete audio payload fingerprint to exactly one missing identity.
Whole-file SHA-256 is an unchanged-byte fast path, never the tag-edit strategy.
Multiple extant copies remain separate; identical audio is insufficient to merge
copies. Merge overlapping MediaStore/SAF locators only with verified provider
identity. Ambiguous matches enter Resolve matches; preserve old history and a
provisional new ID until explicit relink/keep-separate. Unresolved identities
cannot provide reliable freshness/exploration evidence. Similar tags only suggest
a match. A new encode stays new unless explicitly reconciled.

Android fingerprint strategy: Media3 1.11.1 extractors in read-only mode, selecting
the audio stream, hashing decoder-essential format initialization plus ordered,
length-delimited encoded audio samples. Exclude mutable tags, artwork, paths and
container offsets/timestamps. Version this as audio-payload/1 plus extractor
version and format recipe; never compare incompatible fingerprints as equal.
MP3 hashes MPEG audio frames, AAC/MP4 hashes AAC samples plus codec configuration,
Opus hashes packets plus decoding header, FLAC hashes audio frames plus decoding
STREAMINFO, WAV hashes audio data plus encoding/channel/rate specification.
Do not hash raw container metadata as decoder initialization. Sample boundaries
must be canonical for the recipe. Prove tag-only edits leave each recipe unchanged
using generated fixtures before claiming that format's automatic reconciliation.
Encrypted/multiple-audio/unsupported containers are explicit unsupported cases.
Use Media3/platform extraction, not bundled transcoding/codecs or sampled file ends.

19 proves one MP3 identity path. 20 proves all five audited families: MP3,
M4A/AAC, Opus, FLAC and WAV, plus inventory/report of additional phone formats.
Real decoding checks are required; a supported extension is insufficient. A
fingerprint failure returns a scope/feasibility issue, not a silent metadata match.

Relink appends a canonical-ID mapping, never rewrites observations. Mapping is
acyclic and resolves transitively. Rebuild projections from unique original
source-event IDs after canonicalization; do not sum two derived copies. Explicit
keep-separate retains two IDs. Preserve historical queue snapshots and show their
resolved display identity without changing original IDs/hashes.

## 3. Pools, queues and playback (R-QUEUE / R-PLAYER)

All Songs and named user pools support create/rename/delete/add/remove. Queue
generation snapshots currently available members. Pool edits govern subsequent
generation and future destination membership, leaving the active queue snapshot
unchanged. Deleted pools retain a tombstone/source identity for historical events
and an existing active queue. Finalize an open encounter under its captured source
before deleting that source pool or removing its current song; apply the edit
afterward. Do not call the reference engine's mid-encounter refusal as a UI crash.

Persist active queue ID, immutable generated order/input references, revision,
distinct QueueEntryIds, position, repeat state, active algorithm/config and armed
Next Shuffle separately. Generated entries are unique per TrackId. Explicit Add,
Play Next and replay may repeat IDs with different entry IDs. Reorder/remove only
requested entries; moved entries carry manual provenance. Removing the playing
entry finalizes it and advances. Deleting a pool never erases global encounters.

Now Playing shows artwork/title/artist, seek/time, previous/play-pause/next,
preference, pool, explicit Shuffle, Queue and expandable evidence indicator.
Navigation includes Library, Pools, History and Test Data. Queue shows order and
current position with accessible Move up/down, remove, direct selection and
clear/end. History lists actual encounters, including brief/partial listening,
qualifications and unavailable-track history. Unreached queue entries are not
listened tracks.

Tap a library song to finalize the current encounter and start an explicit new
manual queue; viewing details never plays. Previous after >3 seconds restarts
the current song; otherwise goes to the previous entry. Repeat off/one/all is
explicit, initially off, and creates replay encounters without preference changes.
Natural queue exhaustion stops and offers Shuffle, never creates a queue. Failed
files log failure and advance without listening credit; try each remaining entry
at most once before stopping when nothing is playable.

MediaSessionService owns one ExoPlayer and the service-side recording coordinator.
Feed the committed queue sequentially with player shuffle disabled. UI/activity
recreation only reconnects to the service. Support background/screen-off playback,
notification/lock-screen and wired/Bluetooth commands. Pause on output disconnect;
never resume through the speaker unexpectedly. Resume transient focus loss only
if it interrupted playing audio and no user pause superseded it. Permanent focus
loss requires Play. Cold start/reboot/process recovery restores a paused queue and
committed position. User/system media-resume intent may explicitly resume it.
Start the mediaPlayback foreground service from eligible user/visible-app intent;
test Android 17's background-audio restrictions on the actual device.

Shuffle is prepared from a frozen input off the audio/UI threads. On successful
transaction, finalize the current encounter and publish journal/input/order/active
queue together, then give that order to the player. Error/cancel/empty pool
preserves the prior playing queue and armed selection. A generation failure does
not silently create an unjournaled queue. Concurrent settings/catalog changes
invalidate a stale unpublished generation or remain captured in its input; never
mix input revisions.

## 4. Listening, coverage and routing (R-HISTORY)

Use listening/2 and binary64-exposure-1e-9/2. Count delivered audio only while
playing, excluding pause, seek, buffering and known mute. Track position alone
does not measure delivered time. Android's monotonic elapsed time plus playback
speed/position continuity bounds an interval; flush the pre-transition interval,
record the transition, then reanchor. A seek jump contributes zero. Record raw
brief encounters too. Preserve the final sub-checkpoint interval on skip/stop.
For the regression play 0-10 s, seek to 40 s, play to 45 s: delivered total 15 s.
A 20 s encounter followed by skip records 20 s and zero exposure/coverage credit.

Checkpoint delivered time/position at most every 15 s while playing and at state
boundaries. Persist committed totals transactionally. Abrupt process loss leaves
at most 15 s unknown under healthy storage; never fabricate it after restart.
Clocks are injected: monotonic deltas within a run, UTC and fixed epoch time zone
for recorded dates; reanchor monotonic time after restart. Wall-clock rollback
cannot create negative elapsed playback or rejuvenate history. Record clock
anomalies and clamp the logical history clock monotonically without falsifying
the observed wall time. Muted/unknown audibility is distinguished; countable
playback never claims listener attention.

Separate <30 s encounters never accumulate coverage credit. At 30 s in one
encounter bank the whole encounter once, then further delivered increments.
For duration d>=30 s qualify at max(30,min(240,d/2)); shorter tracks require
natural end with delivered duration, never seek-to-end. Emit one qualification
per encounter; repeats refresh recency but cannot satisfy the same claim twice.
After qualification, a later encounter starts fresh accumulation. Meaningful
exposure occurs only while not yet listened in the source pool's current cycle.

Each destination pool has its own membership revision, cycle, claim status,
exposure/credit, effective last-listen time and qualifying counter. Closing or
removing its final open claim immediately rolls a nonempty pool to the next cycle;
do not apply the trigger twice. Empty pools are dormant. Current-cycle removal
tombstones preserve status on re-add; after rollover re-add opens a new claim but
keeps history. Queue appearance and deletion never satisfy coverage.

Source facts always retain actual source pool, policy at encounter start, original
times, delivered time and genuine source qualification. Destination-applied
effects are distinct. All Songs ignores other-pool listening by default.
General import is off; on gives partial treatment; dependent qualifying-full is
off unless deliberately enabled. Apply independently to All Songs and other
playlists. Each source/destination route initially inherits its general default
or explicitly selects none/partial/full. Explicit exceptions win, including when
the general default is off. Show exceptions. Source pool always receives its own
listening normally. Only containing destinations receive authorized imports.

Partial imports use the existing half-strength exposure effect, never accumulate
imported coverage seconds or close claims. Full imports require a genuine source
qualification and refresh destination recency/counter and close its claim under
the product full_authorized_only policy. Source-only claim closure is an
experimental contrast, not a product option. Do not import an imported effect,
circulate credits through cycles, guess a source from membership or count the same
source-event/destination twice. A genuine short-track completion may produce
partial treatment without pretending it was a 30 s exposure.

Settings apply to future encounters by default, even in the current queue; active
order is unchanged. Each operation offers an unchecked Apply to saved listening
history checkbox. Checked operations name affected routes and saved sequence
range, preserve direct listening and unrelated routes, and use original event
times. Preserve future-only policy epochs outside that range. Finalize the open
encounter before creating the cutoff, then resume in a new encounter if needed.
Rebuild shadow destination state from retained original facts/membership/cycle/
policy operations, validate checksums, and atomically publish with an operation
record. Restart discards/resumes unpublished work. Repetition is idempotent.
The new projection affects a subsequent explicit Shuffle, never old queues.

Known prerequisite: reference World._shadow currently rebuilds all routes under
the latest policy. It does not prove the scoped rule above. Ticket 10 must repair
and independently review a mixed-policy/unrelated-route fixture before 19 ports
that interface. Keep the historical M1 result; do not overwrite it as a new pass.

## 5. Algorithm registry and portable generation (R-SHUFFLE)

Normal options: Rediscovery B (provisional default), Rediscovery A, Fresh uniform
and Weights only. Oldest first is diagnostic. No Candidate C or mandatory deck.
Any later selected practical comparator needs a revised brief and phone parity
evidence before study readiness. Weights/oldest own-rule checks are required
before shipping them; fixture presence alone is insufficient and M2 is not an
extra prerequisite for building the initial B tracer.

Selecting a mode only persists Next Shuffle. It never starts/stops playback,
replaces a queue or changes position. Explicit Shuffle uses the armed choice.
Persist active/next separately. Failed generation preserves both the active
queue and selected next choice. Track preferences Less often/Neutral/Liked/
Favorite multiply flexible weights by .5/1/1.5/2, non-stacking. No inferred dislikes.

For default hybrid recency, hard recent means elapsed days<7 AND other effective
destination qualifications<30; either boundary releases it. Guard only positions
1..min(30,N). If nonrecent candidates run out there, select least-recent remaining
by r, then flexible race key, then ID. Beyond 30 all remaining tracks compete.
r=min(max(0,1-days/7),max(0,1-listens/30)); exposure r uses its own anchors.
Soft multiplier is min(max(.05,1-.95*r_full),max(.05,1-.475*r_exposure)), omitting
absent anchors. Use it throughout weighted lanes. Age=min(730,max(days,7*listens/30));
never-listened age is the special 1460 with no recency penalty.
Base=(1+.55*log1p(age/7))*(1.18 if claim open else 1). Coverage weight=base*soft;
flexible weight additionally multiplies preference. Never lock out closed claims.

One exponential race key -ln(U)/weight per ID/lane, ascending key then ID, gives
the lane ranking. Avoid artists in the last 3 and albums in the last 5 positions;
relax album before artist. Unknown metadata is absent, not one shared artist.
Hard protection precedes coverage, then diversity/preference. Feasible targets
are jointly attainable open claims under that guard/fallback, capped by requested
10/30 and 25/70, effective horizons and membership. Use an independent feasibility
oracle and record requested/feasible/achieved values plus necessary relaxations.
A takes flexible unless that would make either remaining target unattainable.
B also reserves uniform slots: H1=min(30,N), H2=min(70,N), adjusted targets c1,c2,
b1=max(c1,c2-(H2-H1)); reserve b1 in 1..H1 and c2-b1 in H1+1..H2. Both candidates
use coverage-lane open claims there/as needed and retain weighting after 70.
Weights only uses flexible/hard guard/diversity, without floors/reserved slots.
Uniform uses Fisher-Yates over sorted IDs with no hidden recency/preferences.
Oldest first sorts never-listened first, then last-listen time, tie key and ID.

Registry identity includes implementation source hash, method, algorithm,
listening/numeric/config versions, random-draw scheme and immutable configuration.
Phone runtime gets a distinct implementation identity; never relabel Python v1
or claim shared-seed parity. Fixture mode consumes portable-v2 recorded binary64
hex keys and integer choices. Exact order/IDs/transitions are required; weight
tolerance 1e-12 absolute and exposure/time 1e-9 s cannot change ordering.
Check exact ties and adjacent keys. Native runtime uses versioned SHA-256-derived
53-bit uniforms with length-prefixed fields per validation/draws.py; preserve
actual keys/choices in the retained queue bundle because logarithm differences
may change close ranks. Record cross-language differences. Do not overwrite
fixtures from the implementation being tested. Retune/port changes require a new
identity and affected fixture/own-rule checks, plus later comparative re-testing.

## 6. Optional feedback and exploration (R-FEEDBACK / R-EVIDENCE)

Give feedback is available in Now Playing options, expanded indicator and Test
Data. Prompt: How did this listening period feel? Optional Very poor/Poor/Okay/
Good/Very good, independent comment, optional song link. Save needs rating or
nonblank comment; cancel submits nothing. Default range is current queue since
its start/last submitted boundary; user may choose whole queue. No queue means
general app feedback with no algorithm claim. Capture range, revision set,
algorithm/config and optional song context when opening. Queue change while
typing shows About your earlier queue. Draft persists until Save/Discard.
Corrections append, originals remain. Never change a track preference.

History offers Add skip reason on the selected skipped encounter: Heard too
recently, Not in the mood, Other plus optional text. No prompt or quota. Capture
that historical encounter/context even after track/mode changes. Unanswered is
unknown. Reasons and queue ratings are distinct; neither implies a mode verdict.

exploration/1 scope: installation+epoch, exact algorithm/config, observation
semantics and eligible pool-member snapshot hash. K=min(10,N); N=0 shows Add songs;
N<10 shows Small pool and K/N. U is distinct canonical IDs with eligible source
qualifications in scope. Initial means U>=K. Broader means >=K distinct eligible
qualifications on each of 3 dates. Dates use the epoch's fixed named zone, never
rebucket on travel. A transition has one date. Repeats on another date can count
there; they cannot fill duplicate slots on the same date.

Eligible provenance requires an unchanged generated entry in that snapshot,
reached by activation, sequential playback or normal Next. Explicit selection,
jump, Add/Play Next, moved entries, repeat and manual replay update shared history
but not algorithm exploration or tie-break seconds. An unrelated queue edit does
not disqualify untouched sequential entries. Persist origin and start cause.
Attribute only actually delivered seconds to its mode; cross-mode carryover at
qualification never transfers prior time or establishes causality.

Count finalized/recoverable intact records; deduplicate event/transition IDs.
Unknown versions, identity conflicts and integrity gaps identify affected ranges.
Known counts may be lower bounds. Unbounded gaps prevent an intact milestone;
correction/recovery recalculates it without preserving an unearned badge.
Required write failure must show live degraded health even if no failure event
can be written, and record the gap on recovery.

Choose next algorithm is explicit. Exclude active mode if alternatives exist;
rank supported normal modes by initial-incomplete ascending U/K, then initial-
complete/broader-incomplete ascending qualifying-date count, then broader-complete;
ties use eligible algorithm-attributable delivered seconds then stable method ID.
Record policy/counters/chosen arm. No diagnostic choice, popup, automatic switch,
queue change or feedback gate. A single supported mode explains no alternative.

Use literal Initial listening sample and Broader listening sample. Checklist:
distinct tracks U/K, qualifying dates /3, optional impressions present/missing,
health/affected ranges. Show descriptive listening/skip/error totals separately.
No target hours, skip quota, percent validated or winner badge. Test Data shows
recorded amounts, mode/version scope, storage/retention, health, feedback and
export/backup. Formal listening study: Not configured. Collection complete,
analysis pending and validation passed remain separate later states. Keep a
versioned study-extension seam without a hardcoded Windows protocol/roster.

## 7. Journal, export, backup and recovery (R-DATA)

One ordered local usage journal plus immutable checksum-addressed attachments is
authoritative for retained evidence. Disposable projections accelerate startup.
Event envelope: unique ID, gap-detectable sequence, type/version, observed UTC,
logical/monotonic time and run/epoch/app identities; applicable queue/revision,
encounter/track/entry/cause identities and typed payload. Event/package/algorithm
versions evolve separately. Unknown required versions explicitly fail replay.
Upgrades never rewrite raw facts. Record catalog/membership/policy/identity input
changes, queue generation/activation/edits, playback/checkpoints/transitions,
meaningful actions/friction/outcomes/latency, feedback/corrections and failures.
Do not record keystrokes, unrelated activity, audio, credentials or ordinary paths.
Readable metadata snapshots are allowed; sanitized technical details stay in Test
Data/developer details, not playback surfaces.

Queue details include exact immutable inputs, full generated order, actual draws,
per-position chosen components/constraints/fallbacks and small alternatives for
positions 1-70. Store once plus ordered edits, not full queue copies on each edit.
No exhaustive candidate traces unless deliberate developer mode with a cap.
Failed required writes, sequence gaps, checksum/replay mismatch invalidate affected
evidence. Music may continue with degraded recording; no fabricated intact counts.

Evidence export is a consistent ZIP with mobile-evidence/1 manifest, typed JSONL
events/facts, retained input/draw/detail attachments, compaction/gap ledger,
readable report and SHA-256 checksums of every component. Manifest names epoch,
source/algorithm/config identities, covered ranges and replay capability per range.
Reject duplicate/unsafe ZIP paths, missing references, unknown required versions,
checksum/sequence errors and duplicate IDs. Independent Python verifier reconstructs
retained queues/listening/progress without calling the production transition code.
Compacted ranges report exact queue replay unavailable, not successful full replay;
retained original facts must still support history rebuild. Full study replay is
never claimed from compact ordinary-use counters.
History-only verification establishes consistency of retained source facts and
their destination projections; it cannot independently audit every delivered-time
interval after the underlying checkpoints have expired. Preserve the pre-pruning
verification identity/result and report that limitation, rather than treating
stored qualification flags as new proof that the original playback was correct.

Before explicit export, disclose categories, metadata and approximate size; allow
ID-only reduced disclosure without promising anonymity. SAF Create document writes
the package and shows filename/location only after completion. Verify locally and
on the computer after cable transfer. Cancellation/partial write has no success
or receipt claim. Copying a file never acknowledges contribution or proves backup.
Kirill may transfer logs monthly; no reminder/automatic upload is implied. The
approved retention cap may remove detail sooner, so exporting before that point
is necessary if he wants to keep every debugging bundle on the computer.

Backup is distinct: mobile-backup/1 includes essential journal/facts, identities,
preferences, pools, settings/policy history, feedback and recoverable active queue,
with schema/checksums. No audio, signing secrets, upload secrets or reusable OS
grants. Disable automatic cloud backup and device-transfer of sensitive stores
through manifest and extraction/backup rules. Do not assume allowBackup=false
covers every OEM transfer. Verify on target where possible.

Restore validates in a temporary store, rejects unsupported/corrupt packages, then
deliberately replaces a clean store, never merges epochs silently. Request fresh
media grants/reconcile locators and restore paused; no resurrected live encounter.
Before schema upgrade: checkpoint, create/verify recoverable copy, migrate without
destructive fallback, verify new integrity/export, retain old copy until success.
Reject unsupported downgrades. Do not require Windows migration for fresh Android.

Usage-data reset offers export and requires explicit confirmation, finalizes and
clears queue, starts a new epoch and clears derived history/exposure/coverage/
feedback/failures while keeping catalog/preferences. Reset everything separately
confirms removal of those too. Do not use genuine reset/uninstall to pass tests.

## 8. Approved testing retention and engineering budgets (R-RESOURCE)

Kirill approved both proposals on 2026-11-30 for testing, wants the app as compact
as practical and can transfer logs to his computer monthly. This explicitly
amends 11 D8/D9 and 13's no-unsent-deletion/250 MB soft-budget mobile policy for
ordinary inactive diagnostic detail. Source facts are not disposable diagnostics.
Windows historical retention is unchanged; later controlled-study retention needs
22's approval and cannot be silently pruned under this policy.

Keep long term: original source encounters/delivery totals, meaningful and genuine
qualification times, semantics, source policy/membership/cycle changes, stable-ID
resolutions, original applied effects and history-application operations needed
for future-only/reapplication semantics; compact provenance/health/exploration
facts; preferences, feedback/corrections; current pool state and active queue plus
its required replay dependencies. Store normalized shared metadata/references,
not repeated full catalogs. Compacted immutable segments with checksums are allowed
only if independently verified to preserve all these facts. No lossy per-song
summary may replace source facts needed by approved retrospective application.

Ordinary inactive queue/checkpoint/decision detail expires at 30 days OR when
its retained storage would exceed 128 MiB, oldest complete inactive bundles first.
The cap covers all referenced inputs/tapes/snapshots, not only queue JSON.
Attachments shared with protected bundles are reference-counted. Protected active
queue dependencies and future study-protected ranges are reported separately and
may exceed the detail target; do not pretend total app data is hard bounded.
No network receipt is required for this approved ordinary-detail expiry. Manual
export does not by itself mark ranges acknowledged. Show the policy/disclosure
before recording normal use and offer explicit export; no popup during playback.

Before deleting a bundle: finalize/persist compact source facts and current state,
independently validate their equivalence for history/progress, record removed
ranges/hashes/replay capability and protected reference set in a durable compaction
transaction, then reclaim unreferenced detail. Crash recovery completes cleanup
or keeps the old valid state; it cannot leave dangling active/feedback references.
Feedback context retains the minimal linked track/time/queue/mode/revision facts
even after full old-queue replay is unavailable. Explicit Keep all detail may
disable expiry, with growth shown honestly; it is not the default or a release
budget pass. Low space stops optional diagnostics first, preserves essential
state, and marks any failed required writes/gaps. Never silently delete source
history or overwrite an active queue to satisfy a size target.

Essential facts still grow. The one-year size workload is a release test, not a
forever storage guarantee. At a budget breach, profile representations and return
the tradeoff; do not silently shorten saved-history coverage. After testing settles,
the current shuffle projection should be small (per-track/per-pool state), but
removing retained source history is a later product decision about retrospective
features and investigation needs, not an approval in this ticket.

Representation evidence: [probe source](../.scratch/freshness-aware-shuffle/estimates/12-storage-probe.py)
and [results](../.scratch/freshness-aware-shuffle/estimates/12-storage-probe-20261130.json).
Two hours/day, forty 180 s encounters/day for a year: facts-only SQLite 15.1 MiB;
with 15 s checkpoints 102 MiB. One cold 10k queue/input/tape compresses to .82 MiB,
projecting 298 MiB/year at one/day. These samples omit additional necessary
membership/policy/integrity/feedback/catalog data and are not upper bounds or
phone results. See execution contract for complete workload and measurement.

| Area | Approved target / acceptance method |
| --- | --- |
| Size | Personal release APK <=50 MiB; installed program <=150 MiB. Report installer, code/native/compiled footprint and data separately. Test builds do not establish release size. |
| Data | Ordinary app data <=256 MiB for 10k tracks and one-year workload, including artwork <=64 MiB. Report protected/detail/core/cache/WAL bytes separately. Music and deliberate external backups/exports excluded; temporary migration/export needs reported with peak/free-space checks. |
| Scan | Up to 10k actual local tracks: first browseable batch <=3 s; metadata <=60 s; identity reconciliation <=5 min. Separate cold/incremental and MediaStore/SAF. Larger libraries measured without a silent size cap. |
| UI | Warm browse/search/control p95<=200 ms over 30 actions, excluding declared debounce. Restored player visible <=2 s over 5 cold launches. |
| Audio | Ready local-file Play to observed audio p95<=500 ms over 30 trials; no unexplained stall in 30 min screen-off playback. Report callback timing separately. |
| Shuffle | Whole 10k queue generation/persistence/activation <=2 s over 10 runs per shipped mode, uninterrupted current audio; report all samples. |
| Memory | Steady total PSS <=200 MB; scan/generation peak <=300 MB on target with 10k metadata rows and bounded artwork. |
| Battery | Three matched 1 h screen-off runs; median <=3 percentage points/hour and <=1 point/hour over a local-player reference, fixed output/volume, no scan/network; record thermal/idle/noise, leave inconclusive pending. |
| Crash | <=15 s uncommitted delivered time with healthy storage, plus transition flushes; record gaps on exhaustion/write failure. |

Accessibility: simple Material system light/dark layout, scalable text, TalkBack
labels, >=48 dp targets, >=4.5:1 normal-text contrast, non-color state/error cues,
accessible reorder controls and reduced motion. Large text cannot hide playback,
mode state or Save. Use existing typography/platform resources; no theme pack.

## 9. Release, assumptions and amendment rules

Package org.kirill.freshshuffle for personal use; isolated test package
org.kirill.freshshuffle.testapp with conspicuous Test label. No global package-ID
registry exists; inspect local installs before first use and do not overwrite an
unrelated app. Stable personal signing key stays outside Git with a protected
backup. Updates preserve identity/history/pools/queue/position/feedback/armed mode.
Do not uninstall/re-sign destructively when a key/update is unavailable. Deliver
APK/checksum/source/tool versions and linked observed acceptance report.

Pending facts: no usable Android toolchain or physical phone has been established
on this host; fingerprint invariance, decoding, phone budgets, backup restoration
and API 37 lifecycle behavior are untested. A fixture pass is not real audio or
iOS parity. Missing device access leaves named physical rows pending. 19 depends
on reviewed 12 and a corrected scoped-history prerequisite from 10. 20 depends
on passing 19; 21 on 20; 26 on explicit future rollout/provider scope. 22 follows
usable 20/21, not vice versa. No dependency cycle is introduced.

Return consequential behavior/storage/platform deviations to their planning owner
with measured alternatives. Routine module organization and implementation remain
within this contract. Preserve the three validation gates; no test count or phone
usability pass establishes algorithm quality. Acceptance ownership and commands
are in the execution companion. Do not mark unobserved checks passed.
