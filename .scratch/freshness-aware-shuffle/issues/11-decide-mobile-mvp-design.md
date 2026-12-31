# Decide the Functional Android App and Feedback Experience

Type: planning
Status: resolved
Delivery lane: Planning: user participation
User participation: Product, architecture and exploratory-checkpoint choices recorded
Readiness: complete; consolidated decisions and planning contract reviewed
Blocked by: 03, 05, 07, 08, 13, 16 (resolved inputs)
Produces: Android-first release and architecture/interaction contract
Next step: finish approval of 18, then separately request 12

## Decision and authority

**Testing storage amendment, 2026-11-30:** Kirill approved ticket 12's bounded
ordinary diagnostic retention (30 days or 128 MiB, whichever is reached first),
long-term essential source history and the proposed size targets. This supersedes
D8/D9's preserve-all-unsent-detail/250 MB mobile soft budget for that diagnostic
class only. Active dependencies, feedback and later study-protected evidence
remain protected. No remote receipt is required for this approved expiry;
manual file transfer still is not acknowledged contribution. See
[android-mvp section 8](../../../specs/android-mvp.md#8-approved-testing-retention-and-engineering-budgets-r-resource)
for the complete policy, evidence limits and size workload. Older wording below
preserves decision history; the amendment controls current phone retention.

Kirill chose a full daily offline player, fresh phone history, Android 13+,
Kotlin Multiplatform shared core and Compose Multiplatform shared screens.
Android remains his daily-use and primary testing platform. Deliver a working
app with some polish before iOS access is needed; iOS follows for friends/testers
without requiring Android finalization. No iOS device is currently available.
Prepare sharing now; iOS compatibility stays unverified until actually tested.

First useful release: algorithm options, optional queue feedback and skip reasons,
expandable exploratory-evidence indicator, manual export/cable transfer and manual
restorable backup. Offline playback needs no account/server/computer. Music files
remain read-only. No paid provider, new ticket, study or app build is authorized.
The deep-sea theme remains deferred in 14.

Explicit choices below were confirmed in this conversation on 2026-11-29. This
package replaces the accumulated drafts in this ticket, including superseded
framework recommendations. It does not approve 18's independent D1-D6 choices.

| Area | Recorded decision | Contract |
| --- | --- | --- |
| D1 | Full daily player, not limited shuffle trial | Screens/lifecycle/release matrix |
| D2 | Android 13/API 33+; reported Samsung A35 5G, Android 17 | Actual device/library checks, read-only access |
| D3 | KMP core plus separately approved Compose Multiplatform screens | Native adapters; Android first |
| D4 | Fresh phone history, no Windows import | Assigned stable IDs/conservative reconciliation |
| D5 | A/B/uniform/weights-only normally; oldest-first diagnostics; selected extra comparator when known | Options menu, explicit arming, least-explored priority |
| D6 | Five-point queue feedback, independent comment, optional song link; quick skip reasons | Context/drafts/corrections, no prompts |
| D7 | Expandable indicator/no popup/app-choose button/initial and broader samples | Explicit 10/3 exploratory policy below |
| D8 | Manual export/cable sufficient; direct send deferred to friend testing | No provider selected or personal-release Send capability |
| D9 | Manual restorable backup sufficient, automatic cloud backup off | Signing/upgrade/recovery/retention/budgets |

Technical defaults below make the approved direction specific enough for 12.
They are not claims of passed parser, performance, migration or hardware checks.
Failed feasibility returns a concrete issue, never silent loss of data integrity.

### D1. Useful first personal release

Deliver a complete offline player through 19-21, with these release boundaries:

| Surface | Required behaviour |
| --- | --- |
| Library | Songs, albums and artists; search title/artist/album; lazy artwork and fallback metadata; rescan and scan results; unavailable songs visibly distinguished. No network artwork lookup. |
| Pools | All available songs plus named user pools; create, rename, delete and add/remove songs. Pool edits affect the next Shuffle. Deleting a pool does not erase global history or its already active queue snapshot. |
| Now Playing | Artwork, title/artist, seek/time, previous/play-pause/next, current preference, pool selection, explicit Shuffle and expandable comparison-evidence indicator. Manual algorithm selection lives in options; current/armed modes remain identifiable in the indicator details. No raw evidence controls. |
| Queue | Ordered entries and current position; Play Next, Add, remove and reorder upcoming entries; direct selection; clear/end queue as an explicit action. Generated entries stay unique; explicit additions may repeat tracks. |
| History | Global recent playback encounters with partial time, qualifying listens and track access. Unreached queue entries never appear as listened. Missing media keeps its history. |
| Feedback | Optional listening-period/queue rating and/or comment; no prompts or response gate. Separate from the track's Less Often/Neutral/Liked/Favorite preference. |
| Test Data | Recorded amounts, recording health, feedback, export/share, storage, study status and expandable readable details. Settings holds reset and library access. |

Tap a song in the library to play it as a new explicit queue after finalizing the
current encounter; Play Next/Add are alternatives that preserve the current
queue. Opening a song's details does not start it. Previous restarts the current
song after three seconds; otherwise selects the previous entry. At the queue's
end, stop with an obvious Shuffle action; no automatic new queue or new pool.
Repeat off/one/all is explicit, defaults off, and never implies a preference.
Removing the current entry finalizes its encounter and advances to the next
available entry; moving an upcoming entry never interrupts the current song.

Background and screen-off playback, system controls, wired/Bluetooth commands,
focus loss, headphone disconnect, missing files, process death and restart are
release requirements. Pause on output disconnect; do not suddenly play through
the speaker. Resume after transient focus loss only if it interrupted playing
audio and the user has not paused since. Permanent focus loss requires Play.
Cold app launch/reboot restores a paused queue; no unsolicited audio. A supported
system/headset resume command is explicit user intent and may resume that queue.
An unavailable item records a failure and advances without counting listening;
attempt each remaining entry at most once, then stop if none can play.


The useful release combines 19-21 after approved 12 and a passing 10.M1 artifact.
Full quantitative comparisons and formal listening are not prerequisites for
playback. Candidate B remains provisional until all three 06 gates pass.

### D2. Device, storage and support

Confirmed by Kirill on 2026-11-29: Android 13/API 33 is a sufficient support
floor for now, with Android 17/API 37 as the
reported first-device target. This avoids an older storage-permission branch.
Android 10-12 support is worthwhile only if a named tester needs it; adding it
requires extending permission, backup and lifecycle checks before claiming support.
Ticket 12 pins compile/target SDK and compatible stable dependencies after checking
the installed SDK and official compatibility requirements. No version is pinned here.

Use MediaStore for audio on internal/shared and mounted removable volumes. Request
only audio read access, on a deliberate library setup action. No all-files,
write-media, microphone or location access. Denial leaves an explanatory empty
library with Retry/access settings. Revocation preserves history and queues,
marks inaccessible locators, and offers recovery without resetting data.
These choices follow [Android shared-media guidance](https://developer.android.com/training/data-storage/shared/media).

Include optional read-only SAF folder selection for media not exposed by MediaStore.
Persist the offered read grant; never request writes. Scan only explicitly granted
trees. The picker cannot grant certain roots, including the Download root on
Android 11+, and large-tree enumeration needs cancellable background work.
Do not promise that every folder is selectable. A cloud provider grant does not
prove offline availability; this release accepts locally readable files and
reports unavailable providers. See [SAF guidance](https://developer.android.com/training/data-storage/shared/documents-files).

Support the audited MP3, M4A/AAC, Opus, FLAC and WAV families and inventory any
additional phone formats before promising them. Validate real containers and
decoding on the phone; extensions alone prove neither. Do not add transcoding or
bundled codec extensions unless an actual unsupported phone file justifies a
separate scope choice. [Media3's format table](https://developer.android.com/media/media3/exoplayer/supported-formats)
distinguishes container support from decoder support.

Facts still unknown: actual device model/build/API/One UI, storage roots and SD
use, phone library size/format distribution, connected accessories and available
device bridge. Kirill's reported phone/OS remains the target, not a measured fact.
Historical beta-release notes do not establish the phone's installed OS; verify actual device facts and audio behaviour.

Earlier host probe: Java resolved via Oracle javapath; adb/Gradle/kotlinc were
not on PATH, standard SDK/Studio paths absent, but .android/.gradle directories
exist. This is not proof of SDK absence. 12 inventories actual tools/Java before
installation. No phone was queried.

### D3. Shared Kotlin architecture and iOS handoff

Kirill approved KMP shared core and Compose Multiplatform shared screens separately.
Use KMP for deterministic shuffle/listening/history/coverage/evidence rules,
portable event models and tests. Keep Android URIs, service/player objects,
concrete database drivers, permissions and credentials outside shared domain.
Share suitable UI/state, allowing platform-specific features through adapters.
Use only free/open-source dependencies. 12 pins compatible Kotlin/Compose,
Gradle/AGP/JDK/Media3/persistence versions and concrete source sets/commands.

On Android, ExoPlayer in MediaSessionService owns background playback independently
of activity/UI lifetime. Supply committed queue order sequentially with player
shuffle off. Configure mediaPlayback foreground service, Media3 audio focus and
user-initiated API 37-compliant start/resume. Room/SQLite stays behind persistence
interfaces; no Android types in shared rules. Sources:
[Media3 background playback](https://developer.android.com/media/media3/session/background-playback),
[Android 17 audio](https://developer.android.com/about/versions/17/changes/bg-audio),
[Kotlin sharing](https://kotlinlang.org/docs/multiplatform/faq.html),
[Compose Multiplatform](https://kotlinlang.org/compose-multiplatform/).

19 proves catalog -> stable queue -> screen-off audio -> exact listening record
-> restart -> independently verified export. UI timers cannot own screen-off
measurement. Check service/UI reconnection, journal failure and restored state.

Alternatives reviewed: Android-only Kotlin has simpler setup but later extraction/
screen adaptation; KMP with native UIs shares rules but duplicates screens;
React Native/Expo shares UI and matches Skymark learning but needs native evidence
integration; Flutter adds Dart; Capacitor reuses prototype web UI but leaves native
media/journal work; Views/XML has no existing Android UI to preserve. No language
or AI-tooling performance superiority was established. The selected KMP/Compose
route supersedes all earlier recommendations, including Expo.

For iOS, reuse the core/UI and implement/test file access, background audio,
remote controls, persistence adapters and permissions. Security-scoped directory
access differs from Android scanning; shared screens prove neither whole-library
access nor offline availability. Keep event meanings/parity fixtures shared.
Connected iOS feasibility follows useful/polished Android when resources exist.
Mac/Xcode, an iPhone test path, formats and distribution remain iOS-stage needs,
never Android gates. No membership payment is approved. Sources:
[Apple directory access](https://developer.apple.com/documentation/uikit/providing-access-to-directories),
[Apple accounts](https://developer.apple.com/help/account/basics/about-your-developer-account).

Interface contracts for 12 to translate into concrete paths/types:

| Boundary | Input/output and authority |
| --- | --- |
| CatalogSource / IdentityResolver | Platform records and private locators -> logical TrackIds, immutable scan delta, conflicts and availability. Android URIs never enter shuffle inputs. |
| ShuffleEngine | Immutable pool/history/preferences/configuration, explicit time and portable random input -> full queue plus versioned decision evidence. No file or network access. |
| QueueCoordinator | Serialized user/system commands with expected queue revision -> durable accepted/rejected event and new state. Persist generation before activation; an activation failure leaves the previous committed queue recoverable. |
| PlaybackPort / ListeningAccumulator | Committed queue commands -> monotonic playback observations, discontinuities, output state, transitions and errors. Observation intervals finalize before seeks/transitions; seeks bank zero time. |
| JournalStore / ProjectionStore | Transactional append with sequence/cause/context and replayable input attachments; update projections atomically. No UI or player writes to history directly. |
| FeedbackStore | Explicit submit plus captured interval/queue context -> immutable response; corrections append linked replacements. A blank submission is rejected; rating-only and comment-only are valid. |
| EvidenceService / ExportService | Journal-derived agreed measures, recording gaps and study state; consistent export through a committed sequence, manifest/checksums and readable report. No invented evidence or validation verdict. |
| StudyPort / ContributionPort | Future versioned protocol and receipt adapters. Absent modules return Not configured, never fake success; no dependency from playback to either. |

Ticket 12 specifies exact transaction recovery and event schema compatibility.
Independent review of these shared persistence/export contracts is required before
implementation release. This proposal neither declares those interfaces tested
nor requires a new architecture ticket.

### D4. Track identity and history

Confirmed by Kirill on 2026-11-29: start fresh on the phone, with a new phone
epoch and no Windows history import. Phone history is global across
pools; coverage claims remain pool/cycle specific under 05. A later deliberate
Windows import needs a verified mapping and explicit decision, never a guessed
merge from title/artist or the Windows track count.

Use an installation-local assigned TrackId, separate from all MediaStore/SAF
locators. Metadata and filenames are mutable display data. Reconciliation rules:

1. A verified unchanged locator binds to its existing TrackId through tag edits.
   A locator reused for different audio must be detected and treated as a new
   track, never inherit history just because the provider ID matches.
2. Compute a versioned cryptographic fingerprint of audio payload, excluding
   mutable container tags, off the UI thread. On locator loss/move, an exact unique
   payload match to one missing logical track restores that ID and history.
   Byte-for-byte same-file moves also have a whole-file hash fast path.
3. A tag edit combined with a move can still match through the payload fingerprint.
   19 proves its tracer-file identity path; 20 verifies every promised format
   family before release. 12 must pin a free parser/spec strategy and define fixtures;
   do not substitute sampled file ends or metadata similarity as proof.
4. Multiple physical copies remain separate logical tracks by default. The same
   underlying document exposed through both access paths is one locator set only
   when the provider relationship is verified. Identical audio alone cannot
   distinguish a duplicate copy from a move if multiple matches exist.
5. Ambiguous matches retain the old history and appear in Library > Resolve
   matches. Playback may use a new provisional identity with conflict status;
   do not count that identity as reliable freshness/coverage evidence. A user
   relink or keep-separate decision appends a resolution and rebuilds affected
   projections without rewriting raw events. 12 specifies canonical-ID replay
   rules so resolved records cannot double count. Never silently transfer history.
6. Missing storage marks locators unavailable, preserving identities, preferences,
   claims and queue entries. Remount/regrant reconciles them; a new shuffle uses
   available members only. A failed/partial scan cannot declare unseen files deleted.

A new encode is new audio unless explicitly reconciled. Similar title/artist or
duration only suggests a possible match. If tag-independent fingerprinting cannot
be proven, return that limitation for a scope decision; do not claim stable moves
and tag edits are supported. Whole-file hashing alone is cheaper but loses
automatic continuity on tag edits, which is why it is not the recommendation.

Source finding: `prototype/app/library.py::_stable_identity` hashes the first/last
32 KiB and byte size. Tag changes can alter both. Its comment is not evidence
that the phone can reuse that identity method. No prototype fix is made here.

### D5. Algorithm roster and switching

Confirmed by Kirill on 2026-11-29: A/B/fresh uniform plus weights-only in the
normal selector; oldest-first in diagnostics; add the selected deck/proxy
baseline when the experiments identify it as the practical comparator. Display
names below are readable UI defaults for 12 to encode. This does not select a final validated default.

Use four ordinary choices initially, using readable names with A/B retained
in the detail text so exports and experiments can be matched:

| Choice | Short explanation |
| --- | --- |
| Rediscovery B (initial provisional default) | Reserves scattered opportunities for songs waiting for coverage, while keeping a weighted random order. |
| Rediscovery A | Uses a more conservative early coverage guard with weighted randomness. |
| Fresh uniform | Makes a new equally random order each Shuffle; does not protect long-unheard songs. |
| Weights only | Uses listening/preference weights without the candidates' reserved coverage positions. |

Oldest first stays under diagnostic options and is described as ordered by
listening age, not a realistic random default. Do not port Candidate C or
unselected deck/proxy controls for the first personal APK. If 18/10 selects deck
or proxy as the strongest practical baseline, 12/21 must include that selected
baseline before study readiness; no need to port every experiment mode. If the
selection happens after 12, revise the brief and parity fixtures explicitly.

Manual algorithm selection lives in the options menu rather than a row of mode
buttons on Now Playing, per Kirill's revised direction below. One tap on an
option arms and persists Next Shuffle. The active queue's
mode/version remains immutable. Preference edits affect future generation only.
A started formal study later controls assignments; normal mode changes are
disabled inside it with an explanation and become available on leaving it.
Do not use the Windows fixed neutral-code map as a blinding guarantee.

Failure/empty pool preserves the old queue and armed choice, with explanation/
retry. Explicit Shuffle commits/activates the new order; mode choice alone never
starts audio or increments history. Preserve active mode, armed mode, queue edits
and position across restart. Cross-mode listening history remains global; uniform
stays uniform, without a hidden recency filter. Queue appearance alone is not heard.

App-choose prioritizes normal supported modes with the least meaningful evidence.
Concrete deterministic policy: initial-incomplete first by increasing U/K; then
initial-complete/broader-incomplete by qualifying-day count; then broader-complete.
Break ties by valid algorithm-attributable playback seconds under D7's provenance
rule (manual/replay listening stays separate), then stable algorithm ID. Avoid
the active mode if an alternative exists; otherwise explain no alternative. Never
auto-pick diagnostics. D7 defines exact counters/scope. Record policy version,
counter inputs, chosen mode and arm result; an arm is not a listen. This scheduling
default implements the approved priority, not a formal randomized assignment.
No automatic mode change, popup, queue replacement or forced switch.

### D6. Optional feedback

Confirmed by Kirill on 2026-11-29: rate the listening experience during the
current queue, with an optional link to a particular song, using Very poor /
Poor / Okay / Good / Very good. This rates the shuffle experience separately
from the song's explicit preference. The following technical defaults implement that feedback contract.

Use the prompt “How did this listening period feel?” with five labelled
choices: Very poor, Poor, Okay, Good, Very good. Default is no rating. A comment
box is independent. Save requires a rating or nonblank comment. No prompt appears
automatically after a song, skip, elapsed time or queue completion.

Entry: Give feedback in Now Playing options, the expanded evidence indicator
and Test Data. The default target is the current queue's
listening period since its start or the previous submitted period boundary.
The form shows that range and lets the user choose the whole current queue
instead; it does not imply unreached entries were heard. If there is no queue,
save general app feedback without an algorithm claim. Linking the currently
shown song is a separate optional choice. Never change a track preference as a
side effect of submitting a rating.

Capture context when the form opens, not when Save eventually runs. If the queue
changes while typing, show “About your earlier queue” and retain that context.
Record interval boundaries, source, app/algorithm/config versions and queue
revision references automatically. Include the encountered version/revision set
if relevant history spans more than one. Saved submissions are immutable, with
explicit corrections. An unsaved draft survives navigation and app restart until
Save or Discard; cancellation never creates a submitted-feedback event.

Example: “About this queue · Rediscovery B · since 14:20. Rating: optional.
Comment: optional. Link [current song]: off. [Save feedback]. Saved on this phone.”
Feedback is observational and self-selected, not blinded, representative or a
replacement for the later formal study. A simpler three-choice scale is easier
to answer but loses intensity; mandatory per-song rating is outside scope.

Confirmed by Kirill on 2026-11-29: add the quick skip-reason action. Offer
Add skip reason on a skipped encounter in History, with Heard too recently,
Not in the mood, and Other plus optional text. No automatic prompt and no required
answer. Link the explicit response to that encounter and prior-listening context;
retain unanswered as unknown. Intended analysis: distinguish self-reported repeat
fatigue from mood among answered skips, while reporting missingness and avoiding
generalisation to all skips. Keep the general linked-comment feedback as well.
Reasons are explicit encounter-level feedback, separately identifiable in exports
and counts; they do not infer causes, change preferences, require skip quotas or
define a study. Cancel creates no submitted reason; corrections retain the audit
trail under 13. Verify that a reason entered after a track/mode change remains
attached to the selected historical encounter rather than the currently playing song.

### D7. Exploratory evidence indicator and meaningful checklist

Kirill explicitly approved the concrete checkpoint proposal on 2026-11-29:
initial after 10 distinct qualifying listens with intact records; broader after
that amount on each of 3 different days. Ratings/comments remain optional with
absence shown separately. No skip/half-listen quota; switching always allowed.
Version as exploration/1. These are product exploration milestones, not powered
sample sizes, proof of superiority or a pass of 06.

Scope evidence by installation/epoch, exact algorithm+config version, observation-
semantics version and eligible pool-member snapshot hash. Do not pool different
libraries, versions, testers or practice/genuine stores. Shared history remains
global; bucket changes never erase prior events, which stay in details.
For N eligible logical tracks, K=min(10,N). Empty pool shows Add songs/no milestone.
For N<10 explicitly show Small pool, K and N; this finite-pool adjustment prevents
impossible targets without claiming large-library representativeness.

| Counter/state | Meaning |
| --- | --- |
| Eligible transition | Version-aware listened transition in scope with positive delivered time, intact required encounter/input evidence and eligible algorithm provenance below; deduplicate event/transition identities |
| U | Distinct TrackIds with eligible transitions anywhere in this scope; repeats cannot fill distinct slots |
| Day | Recorded local date in the named zone fixed at epoch start; persist zone/date and never silently re-bucket after travel/clock edits |
| Qualifying day | At least K distinct eligible tracks on that date; one transition has one recorded date, not every date a long encounter spans |
| Initial milestone | U >= K with required integrity checks satisfied |
| Broader milestone | At least 3 qualifying dates, each meeting K; songs may repeat on different dates, while overall distinct count remains visible |
| Subjective lane | Context-linked ratings/comments/skip reasons; no target/imputed answers; missing impressions separate |
| Health lane | Sequence/snapshot/write/schema/replay/identity problems identify affected ineligible records; show known amounts as lower bounds where gaps can hide data |

Algorithm provenance: the entry must originate in the generated order, belong
to its exact scoped pool snapshot, and be reached by generated-queue activation
or sequential playback/normal Next transport. Explicit song selection/jump,
Play Next/Add, manual replay, repeat-mode replay and user-moved entries are manual
context, even if the queue still displays B and the TrackId also occurs in its
generated list. Preserve origin and encounter-start cause across edits/restart.
Such encounters still update genuine global history and descriptive manual totals,
but do not advance algorithm U/qualifying dates or its tie-break playback seconds.
Unchanged generated entries reached normally remain eligible after unrelated
edits; log the edited revision as context, not proof of a controlled comparison.

Use approved 18 semantics; do not relabel historical v1 exposures or adopt pending
corrections silently. Earlier cross-mode partial history persists, but delivered
time stays attributed to the actual mode. A transition caused by accumulated
cross-mode exposures never transfers all that prior time to the threshold-crossing
mode. Record carryover; these counters do not make a causal comparison.

Only finalized/recoverably checkpointed records supply eligible transitions. Crash
tails stay unknown. Verified unaffected records may count, but unbounded integrity
uncertainty blocks an intact milestone until recovery/replay establishes its
boundary. Past gaps remain visible after writes resume. Corrected/invalidated
records recalculate progress with explanation, without changing raw evidence or
retaining an unearned badge. A failed write that cannot record its own failure
must still surface through live health, then record the gap on recovery.

Broader means repeated natural use on 3 dates, not independent experimental
replications, a completed coverage cycle or a stable preference. More listening
remains useful. Use literal Initial listening sample / Broader listening sample;
no percent validated, winner or confidence badge.

| Checklist | Named use |
| --- | --- |
| Distinct qualifying tracks, U/K | Experience beyond a repeatedly played single song |
| Qualifying dates, 0/3 to 3/3 | Revisiting the mode across days, not proof of independence |
| Optional impressions, recorded/missing | Subjective information unavailable from playback logs; no response gate |
| Health and affected ranges | Whether recorded evidence is trustworthy and what can recover |

Skips/partials/full listens/selections/errors remain descriptive context where
supported; never ask people to manufacture behaviours. Automated bookkeeping
checks belong to 10/19, not human listening tasks. 22/27 keeps formal quantities,
assignment, blinding and inference; ordinary observations are not silently made
scored sessions. No new study or weakening of 06 is approved here.

Illustrative Now Playing (mockup counts must be labelled illustrative):

```text
Playing: [song title]
[Initial listening sample: 6/10 different songs >]   [Options]
[Previous] [Play/Pause] [Next]     [Shuffle] [Queue]

Expanded:
Current queue: Candidate B - All songs
Next Shuffle: Candidate B
Initial sample: 6/10 different qualifying songs
Broader sample: 0/3 qualifying days
Optional impressions: none saved     Recording: healthy
[Give feedback] [Choose next algorithm] [Details]
Chosen mode starts at next Shuffle; this queue stays unchanged.
Exploratory checkpoints, not validation. You may keep listening.
```

The indicator updates at milestones without a popup. Choose/manual switching is
always available, never unlocked by targets or a rating. Future blinded-study UI
must hide identifying arm details under 22; ordinary unblinded copy is not its
blinding policy.

| State | Example shown to the tester |
| --- | --- |
| First use | “Playback information stays on this phone. We record queue choices, delivered playback time, actions, feedback and errors. We do not record audio. Sharing is optional.” Link What is recorded. |
| Ordinary use | “Recorded: 2 h 10 min of playback; 31 qualifying listens; 26 different tracks; 2 feedback entries.” Expandable mode/version coverage. “These records cannot tell us whether the shuffle felt good. Feedback is optional.” |
| Missing information | “No feedback saved for this period. Playback records still exist. You can add a rating, a comment, or neither.” No target comment count or completion percentage. |
| Recording failure | “Some playback information could not be saved. Music can continue. Evidence for this period is incomplete.” Details identifies affected interval, recovery and exportable data. Clearing the error does not retroactively repair the gap. |
| No study | “Formal listening study: Not configured. You can use the player normally. No study tasks are required.” No Start study button linked to the Windows protocol. |
| Future collection | “Study collection in progress.” Only after 22/27 supplies approved requirements: show required type/amount, recorded amount, missing information and next action without exposing hidden assignments. |
| Future analysis | “Collection complete. Analysis pending.” Later verified analysis may report a gate result; collection alone never becomes “validated”. |

Recording health and study completion are separate. Optional feedback and study
responses have separate sections and evidence kinds. Detailed timelines use
ordinary labels; technical IDs/raw inspection remain in developer mode. A write
failure that prevents even a failure event must surface through live health and
be recorded as a gap when persistence recovers. Do not silently show healthy.

Use a simple Material layout in system light/dark mode, scalable text, labelled
TalkBack controls, at least 48 dp touch targets and at least 4.5:1 normal-text
contrast. Selection, preference and errors need text/icon cues beyond colour.
Queue reordering also has accessible Move up/down actions. Large fonts must not
hide playback controls, mode state or Save. Respect reduced-motion settings.
Deep-sea styling remains deferred in 14; no visual theme approval is implied.

#### Evidence rationale and alternatives

Focused research inspected 2026-11-29: project 06/13/18 and primary methodology,
including counter-searches about arbitrary pilot heuristics and inference limits.

| Question | Finding / consequence |
| --- | --- |
| Universal song count proving superiority? | No justification established. Sample-size reasoning depends on intended claim/precision/power or explicit practical limits; no validation verdict here. |
| Progression versus effectiveness? | Pilot methodology distinguishes purpose-specific progression from effectiveness testing. This is an analogy, not a music sample-size standard. |
| Why 10 and 3? | Ten borrows 06's track-based session unit; 3 dates is an approved engineering heuristic encouraging revisiting. Neither is statistically derived for this app. |

[Lakens (2022), publisher PDF](https://pure.tue.nl/ws/files/214011492/collabra_2022_8_1_33267.pdf)
discusses claim-dependent justification and limits of heuristics; the inspected
[author chapter](https://lakens.github.io/statistical_inferences/08-samplesizejustification.html)
is the same origin, not independent corroboration. [Eldridge et al. (2016)](https://pmc.ncbi.nlm.nih.gov/articles/PMC5154046/)
supports purpose-specific pilot progression and cautions against effectiveness
claims from pilot sizes. Clinical-trial numbers are not transferred to songs.
Neither source empirically validates our 10/3 values.

Alternatives presented to Kirill: amounts only until formal study planning, or
listener-marked enough experience. He selected the explicit exploratory rule.
This approval does not approve 18's quantitative policies or formal-study changes.

### D8. Contribution timing and destination

Confirmed by Kirill on 2026-11-29: manual export is sufficient for the first
personal release, including transfer with the phone connected to the computer.
He does not currently need to contribute while away from the computer. Defer
26's direct private send until friend testing. Do not include a working-looking
Send button without a destination. Say “Direct sending is not configured” in
details if needed. A deliberate OS share is not automatic upload.

The app must create a consistent portable export in a user-selected location
that can be accessed for cable transfer, and display the exported filename and
location. Verify the actual phone-to-computer transfer and package checksum in
21's device checks. Do not depend on debugging access to private app storage or
copy a live database over the cable. Transfer stays explicit, with the normal
disclosure; connection alone never triggers export, upload or deletion. A copied
file is not automatically an acknowledged submission or a proven restorable backup.

Before export, disclose readable track metadata, playback/actions/errors,
feedback and approximate size; provide the already agreed ID-only alternative.
Never include audio, ordinary file paths or credentials. ID-only is a reduced
disclosure option, not a promise of complete anonymisation. Produce a consistent
checksummed package with prerequisite snapshots and an independent verifier.
Manual export/share is not a verified remote receipt, so it does not mark ranges
acknowledged or authorize automatic compaction. Preserve all unsent evidence.


26 stays deferred until friend testing needs direct contribution, not a personal
release prerequisite. No provider is selected. Future free managed private or
existing self-hosted options need current official terms/privacy/auth/quota/
operations research before selection. Require install-scoped/revocable credentials,
no privileged APK secret, idempotent retry and checksum receipt before acknowledging.
Keep tester-chosen nickname/no product account, prerequisite snapshots, manual
fallback and 13 retention. No automatic upload or paid fallback is approved.

### D9. Installation, recovery and proposed budgets

Use sideloaded APKs, stable application ID `org.kirill.freshshuffle` (proposed),
and a separately identified test application `org.kirill.freshshuffle.testapp`.
12 verifies uniqueness and pins IDs before the first install. Keep personal
signing continuity across updates, with the keystore outside Git and a protected
backup. Loss of the key must never silently trigger uninstall/reinstall.
Provide a linked APK, version, checksum and acceptance report. Store publication
is deferred. No launcher file and no foreground browser are needed.

Upgrade tests must preserve journal, preferences, identities, pools, active queue,
position, feedback and armed mode. No destructive migration fallback. Before
migration, checkpoint and verify a recoverable database/snapshot copy; retain it
until the new schema/export passes. Reject unsupported downgrades with an
explanation rather than rewriting history. Test recovery on disposable data.

Confirmed by Kirill on 2026-11-29: explicit manual restorable backup is sufficient
for now, with automatic cloud backup disabled. It can be copied to the computer
over the same cable workflow. Exclude journal, identity/queue database,
preferences and credentials from cloud backup. Explicitly exclude sensitive state from automatic device
transfer too, so it cannot bypass deliberate restore and locator reconciliation;
this is a technical application of manual restore, not proof about every OEM tool. Android backup and transfer rules differ; `allowBackup=false` alone is
not proof across OEM transfer tools. Verify rules on the target. App removal or
OS Clear data can erase private records and is explained in the backup/reset UI.
See [Android backup rules](https://developer.android.com/identity/data/autobackup).

A backup is distinct from a sharing export: include the history/journal, feedback,
portable logical identity, preferences, pools and recoverable queue/settings,
with a manifest and checksum. Music files, signing/upload credentials and reusable OS grants are not part of
this app-state backup. Restore paused, never into a still-playing encounter.
Restore on a clean installation validates schema/checksums first, requests fresh
media access, then reconciles local locators; it never merges into another epoch
silently. Until restore is verified, do not label an evidence export a backup.
No automatic cross-device history merge is included.

Usage-data reset follows 13: offer export, require explicit confirmation, end the
queue, begin a new epoch and clear journal-derived history/exposure/coverage/
feedback/failures while preserving library and explicit preferences. Reset
everything is separately confirmed. Test/practice uses its own app and stores;
never a mode that sends synthetic events to the genuine database.

Keep compact evidence and state without automatic expiry. Preserve 13's 250 MB
detailed-history soft budget. Only checksum/receipt-verified acknowledged detail
may be compacted beyond it, with recorded ranges/checksums; never unsent events,
active queue/state or study evidence by an incidental cleanup. Explain growing
storage on Test Data without interrupting music. No provider means no automatic
receipt-based compaction in the first release.

Engineering acceptance targets, subject to measurement, not observed results.
Use the actual inventory and a 10,000-track fixture. Larger actual libraries need
recorded results, not a silent size cap. 12 specifies harness/percentiles/setup:

| Area | Acceptance budget and measurement |
| --- | --- |
| Scan | On the actual A35 local library up to 10,000 tracks: first browseable batch within 3 s, metadata inventory within 60 s, completed identity reconciliation within 5 min. Separately report SAF vs MediaStore and cold vs incremental timings; benchmark larger actual libraries before claiming support. Scan is cancellable and never blocks audio. |
| UI | Warm browse/search/control response p95 <=200 ms over 30 actions, excluding deliberate debounce. Cold restored player visible within 2 s over five launches. |
| Audio | Local ready-file Play to audio p95 <=500 ms over 30 trials; no unexplained stalls in a 30 min screen-off run. Report observed audio separately from internal callback timing. |
| Shuffle | 10,000-track queue activation <=2 s over ten runs per shipped mode; no audio interruption while generating. Failure/cancel preserves prior queue. Study timing has a separate owner in 18/22. |
| Memory | Steady total PSS <=200 MB, scan/generation peak <=300 MB on the target with 10,000 metadata rows and bounded artwork cache. Report actual phone library size alongside measurements. |
| Battery | Three repeated 1 h screen-off local-playback runs on fixed output/volume, no scan/network; median drain <=3 percentage points/hour and <=1 point/hour above a local-player reference under matched conditions. Record noise/thermal/idle factors; inconclusive measurements stay pending. |
| Crash loss | Checkpoint delivered time/position at most every 15 s while playing, plus transitions and orderly pause/stop. Abrupt process loss may leave at most 15 s uncommitted. Do not invent the missing interval or replay it as known listening. Committed queues/events/feedback survive; uncertain time is marked. |

If a budget fails, profile and return evidence and an explicit revised choice;
do not quietly reduce the declared supported library or skip physical checks.
Storage exhaustion may exceed the crash-loss bound for evidence and must show a
recording gap, rather than fabricating successful persistence. Playback can
continue while recording is degraded, but cannot silently create an unjournaled
new queue or claim evidence integrity for that period.

### Physical-device acceptance matrix

All rows are pending. A document review or emulator pass does not satisfy a
physical-phone row. 19 performs the narrow integrated tracer first; 20/21 repeat
and extend it for the personal release. Capture build/version, device/API, pool
snapshot, method, expected/observed result and sanitized export/checksum evidence.

| Check | Required observed result | Owner |
| --- | --- | --- |
| Device/setup | Read model, API/build and storage facts; install correctly signed APK without screen takeover. Record actual library size/formats. | 19 with Kirill for physical access |
| Permission | Grant, deny, retry, revoke and regrant without data loss; no forbidden permission requested. | 19/20 |
| Integrated tracer | Phone song -> generated queue -> screen-off playback -> qualified listening -> restart restore -> independently verified export. | 19, after passing 10.M1 |
| Storage/access | Internal media plus selected SAF folder; if SD is used, unmount/remount. No false deletion after failed scan, and no library writes. Absent SD is explicitly not tested, not a pass. | 20 |
| Identity | Rename, move, tag edit, combined move/tag edit, duplicate copies, overlapping sources and locator reuse. Preserve or surface conflicts under D4; no silent merge/history reset. | 19 proof, 20 full fixtures |
| Formats | Real examples of all five promised families, plus every additional phone format being claimed. Reject corrupt/mislabelled data without crash; record unsupported files. | 19 sample, 20 coverage |
| Playback lifecycle | Screen off, app switch, lock screen, system/headset/Bluetooth play/pause/next/previous, call/focus loss, disconnect, user stop, process kill and reboot. Stable queue and correct resume policy. | 20 |
| Android 17 | User-started background playback and supported external resume under audio hardening; no silent failure. Observe target OS behaviour; document OEM restrictions actually encountered. | 19/20 |
| Queue/mode | Arm A while B plays, restart, verify same order and next A; explicit Shuffle activates A. Test edits, repeat, end, empty pool, missing files and all-unavailable stop. | 20/21 |
| Listening | Seek forward/back banks no jump; pause/buffer/mute don't count; sub-checkpoint skip finalizes time; natural end of short song qualifies; crash never reconstructs unknown time as heard. | 19/20 plus fixture parity |
| Feedback/evidence | Rating-only, comment-only, correction, cancel/draft restore and changed-queue context. Export matches saved context; no-study, missing-feedback and recording-failure screens stay truthful. | 21 |
| Indicator | Distinct/date boundaries, dedup, small/empty pools, version/pool changes, gaps/corrections; no rating gate/popup; explicit choose/arm preserves queue. | 21 |
| Recovery/privacy | Data-preserving signed update; failed migration; full disk/write error; reset choices; verified backup/restore and export checksums; no network dependency, file paths or audio in ordinary export. | 20/21 |
| Usability/performance | TalkBack, large font, contrast and accessible queue editing; scan/UI/audio/shuffle/PSS/battery/crash-loss budgets measured on the actual device. | 20/21 |

A bounded physical acceptance run establishes player capability, not the genuine
listening study or final algorithm validity. No study is started in this ticket.

### Deterministic fixtures and build handoff

12 must use 18/10.M1's versioned portable-fixture interface, not matching Python
and Kotlin seeds by assumption. Fixtures carry logical pool membership, global
history, per-pool claims, explicit preferences, clocks, algorithm/config version,
random-input specification, tie breaks, full expected queue/diagnostics and replay
events/expected projections. Include empty/small pools, exhausted claims, overlap,
missing tracks, ties, preference bounds, partial encounters, seeks, crashes,
clock changes, mode arming and queue edits. The exposure semantics decision from
18 is versioned and reflected in expected results, not copied from a code comment.

Run fixtures on temporary Python stores and the JVM domain; use isolated Android
test app/database and disposable copied/generated media for mutation scenarios.
Hardware playback examples may read the genuine library but never manufacture
genuine listening events as automated test setup. Export/replay must distinguish
test/practice epochs. Never run migration/reset/failure injection on live history.

Required first milestone: 19 connects catalog -> stable committed queue -> service
audio -> countable-time journal -> restart -> export verifier on the phone, with
the D4 identity feasibility probe. 20 then completes daily use and recovery; 21
adds the approved selector, optional feedback and evidence page. This order is
already authorized by the map once their prerequisites and separate requests exist.

Exploratory fixtures: 9 distinct => initial false; 10 => true; ten plays of one ID
cannot fill distinct slots; 2 qualifying dates => broader false; 3 => true; ten
total across dates with fewer than ten each => initial true/broader false. Test
small-pool K, zero pool, corrected/gapped records, clock-zone handling, carried
time attribution and absent-feedback/manual switching. No inference from skips.
Include ten manually selected/inserted songs while B is active: history/manual
totals advance, B's sample/ranking does not. Check direct jumps to originally
generated entries, out-of-pool additions, moved/replayed entries, normal Next,
restart provenance and subsequent unchanged generated entries separately.

## Handoff, acceptance and closure

| Work | Owner / effect |
| --- | --- |
| Exact pins/parser/paths/types/transaction recovery/commands | 12 after approved 18; encode KMP/Compose contract and per-requirement checks |
| Semantics and portable correctness | 18 defines; 10.M1 proves before 19 |
| Personal Android | 19 tracer, 20 daily use, 21 modes/feedback/indicator/export; first useful release includes all three |
| Formal validation/default | 10 quantitative campaign; 22-24 later approved phone method/evidence; 25 final default; provisional use is not validation |
| Direct sending | 26 deferred until friend testing; provider approval returns to 11/12 |
| iOS | After working/polished Android and resources; no new tickets or implementation authorized here |
| Other exclusions | 14 theme; no music-file editing/network artwork/equalizer/contextual mixes/streaming catalog/account playback/cloud sync |

18 retains independent D1-D6 approval. Its descriptive counters remain source of
truth; this approved exploration overlay extends their presentation, not the
formal gates. 12 remains blocked until 18 approval and needs a separate request;
19 additionally needs the actual passing 10.M1 artifact. No later-study or iOS
hardware dependency cycle blocks useful Android delivery.

| Ticket acceptance | Coverage |
| --- | --- |
| All nine areas reviewed | Decision table, explicit conversation approvals and 10/3 approval; technical contracts below each area |
| Decisions/deferred/unknown distinct | Decision table, unknown setup facts and named handoff owners |
| Screen/state examples | D5-D7 stable mode/feedback/healthy/missing/failure/no-study examples |
| Phone independent of Windows | D2/D4 actual library/new epoch/no count or path assumptions |
| Release and physical matrix | D1 + pending 19-21 observations, never claimed passed here |
| Specific architecture/identity/interfaces/fixtures | D3/D4/D7 and portable-fixture handoff to 12 |
| Deferred effects/owners | Handoff table; no hidden provider/study/iOS prerequisite |

## Task record and verification

Baseline: main at ef14c0540369f618e8118e05b82a05775d99ee7b, index empty. Modified
01-16/map/README/prototype and untracked later tickets/study/test/spec files
pre-existed. Source was snapshotted outside the repo before final consolidation.
This task changes planning/spec records only; no product/live-history/staging/
commit/cloud/runnable artifact. No personal preferences changed in this closeout.

Milestones: inspect requirements/approvals; inspect primary evidence and obtain
explicit exploratory choice; consolidate/reconcile downstream records; verify
links/consistency/deterministic examples and independent Standards/Spec review;
resolve local planning ticket only after review passes.

### Standards

PASS. Independent read-only review of seven immutable snapshots and the
attributable diff, followed by a narrow provenance-repair recheck. No documented
standard violation or advisory finding. Review excluded unrelated concurrent
ticket-18 semantic/deck edits and preserved them in the working tree.

### Spec

SPEC-1 (blocking, corrected): manual selections/additions could satisfy an
algorithm's exploration milestone just because its queue was active. D7 now
requires generated-entry, scoped-membership and encounter-start provenance;
manual/jump/replay/moved contexts retain shared history but cannot inflate the
algorithm sample or ranking. Added the ten-manual-songs regression example and
21's implementation check. Independent recheck cleared SPEC-1 with no remaining
blockers or newly introduced contract issues.

Standards: 0 blocking, 0 advisory
Spec: 0 blocking

### Verification and resolution: 2026-11-29

Resolved as a planning ticket after Kirill's recorded product/architecture and
explicit exploratory-checkpoint approvals, his request to finish the remaining
consolidation, and the independent review/recheck above. No blanket approval was
substituted for those decisions. Technical defaults are the handoff contract;
measured feasibility remains explicitly pending, not a passed implementation.

Checks passed: seven-document Markdown tables/fences and 44 relative links;
nine D areas and acceptance mapping; no new em dashes; 17 executable arithmetic/
health/provenance examples and two ranking-order boundaries for the document
policy. These are specification sanity checks, not application tests. Scoped
git diff --check passed. No product code, genuine data or personal guidance was
changed during final consolidation; no staging, commit, cloud resource or app
build. Full source/review snapshots and hashes were retained in the external
checkpoint at C:/Users/dream/AppData/Local/Temp/music-ticket11-closeout-qg1xrsdx.

18 remains open for its remaining independent decisions; this closure approves
neither the full campaign nor unreviewed semantics. Physical checks, real parser
proof, performance and iOS compatibility remain pending with their named owners.
Next: finish 18, then separately request 12 (a suitable fresh-chat boundary).
Android construction starts only after its specification and 10.M1 gates.
