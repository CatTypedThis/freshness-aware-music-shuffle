# Define the Observability and Usage-Event Contract

**Mobile testing amendment, 2026-11-30 (approved by Kirill in 12):**
[android-mvp section 8](../../../specs/android-mvp.md#8-approved-testing-retention-and-engineering-budgets-r-resource)
supersedes this record's no-unsent-deletion/250 MB soft-budget mobile rule for
ordinary inactive queue/checkpoint/decision detail. Expire after 30 days or at
128 MiB, oldest complete inactive bundles first, without requiring upload.
Keep essential original source/history-reapplication facts and input operations,
current queue dependencies, feedback/corrections and study-protected evidence.
Record compaction ranges/checksums and unavailable old-queue replay honestly.
Windows retention is unchanged. Manual export/cable copy still is not receipt;
future study/contribution policies require their named review. Historical text
below does not override this scoped amendment.

Delivery lane: Planning: user participation
Readiness: complete; historical work, no action requested
User participation: No action requested; historical planning is complete

Type: grilling
Status: resolved
Claimed by: Codex
Blocked by: 06

## Presentation and rollout extension: 2026-11-29

The first Android app records ordinary use and provides optional ratings/comments.
No intrusive prompts, forced per-track ratings or required response to continue
playback. Ticket 11 decides feedback scale/scope and evidence-page presentation;
18 defines ordinary measures; 21 implements them. The page must explain recorded
amounts/types and missing information without inventing a normal-use target.

A future formal method is planned in 22 and built in 27. Its page must show exact
required information/amounts, recorded progress and missing actions without leaking
assignments. Collection complete does not mean validation passed. These user-facing
progress labels extend the Test Data presentation, not raw diagnostic chrome.
Direct contribution remains in 26; 11 decides rollout/provider. Nothing here
permits automatic upload or deletion of unsent evidence.

## Question

Which playback, queue, shuffle-decision, friction, feedback, and failure events
must the Windows prototype capture in a replayable local log, and what event
schema, decision diagnostics, retention, privacy, export/reset, versioning, and
reduced mobile-MVP subset should govern that usage data?

## Comments

### Confirmed decisions in progress

- **Track identity and readability:** stable internal track IDs are authoritative,
  while events also retain readable snapshots of title, artist, album, duration,
  and track/disc metadata. Tag or filename changes do not change identity.
  Ordinary journal data excludes file paths. Testing exports are readable by
  default, show a pre-export disclosure, and require explicit consent; an
  anonymous ID-only export remains available. Audio content is never captured.
- **Common event shape:** every journal entry records a unique identity, its
  event kind and format version, its definitive order, both human-readable time
  and clock-change-safe elapsed time, the applicable app run, shuffle session,
  queue revision, playback encounter, track, and queue entry, the action that
  caused it when applicable, and event-specific details. Optional identities
  are omitted when irrelevant rather than represented by one oversized schema.
- **Human-readable access:** internal envelope names remain stable and
  developer-facing. The journal viewer uses ordinary labels such as When, What
  happened, Track, Listening time, Queue position, Why, Algorithm, and Error,
  with technical details hidden by default. An export contains the untouched
  machine-readable evidence plus a human-readable session report generated on
  demand; the report is not stored as a duplicate journal or maintained during
  playback.
- **Storage and interchange:** the working journal is an append-only SQLite
  database so event writes are transactional and crash-resistant. Portable
  exports contain versioned newline-delimited JSON, a manifest, referenced
  snapshots, checksums, and the on-demand readable report. Large optional
  exhaustive shuffle traces are stored as separate compressed attachments
  referenced by the journal.
- **Windows-prototype retention:** compact core evidence has no automatic
  expiry and remains until an explicit user reset. The app reports storage use
  and warns as it grows. Optional exhaustive tracing stops at a configurable
  cap rather than deleting existing evidence, while core logging continues.
  Scored testing sessions are never removed automatically; archived evidence
  is exported and checksum-verified before deliberate removal.
- **Reset semantics:** the normal usage-data reset offers export first,
  requires confirmation, ends the active shuffle session, clears its queue,
  deletes journal-derived listening, exposure, coverage, feedback, and failure
  state, and begins a newly identified testing epoch. It preserves the scanned
  library and explicit Less Often, Liked, and Favorite choices. A separate
  reset-everything action may also remove preferences and the library index.
- **Playback events:** each playback encounter records its start and source;
  progress checkpoints about every 15 seconds and at state changes; pause,
  resume, seek, and known audibility changes; its exact final countable playback
  time and end reason; meaningful-exposure and listened-threshold transitions;
  and playback failures and recoveries. Countable playback time excludes
  paused, seeking, buffering, and known-muted intervals, measures audio delivery
  rather than attention, and records unknown audibility without guessing.
- **Queue events:** record an algorithm choice armed for the next Shuffle, the
  Shuffle request, full generated order, successful activation, requested and
  applied or rejected Play Next/Add/remove/reorder edits, current-position
  changes with causes, restart restoration, replacement or natural ending, and
  queued tracks becoming unavailable. The initial full queue plus incremental
  edits reconstruct every queue revision without duplicating the full queue.
- **Shuffle decision trace:** every generated queue records its immutable input
  snapshot, full output, algorithm and configuration versions, and seed. Every
  position records the chosen track's coverage, recency, preference, and
  diversity components plus applicable protections, fallbacks, and relaxations.
  Positions 1-70 also retain a small ranked alternative set. Exhaustive rejected
  candidate traces are opt-in attachments; normal replay recomputes them from
  the preserved inputs.
- **Friction evidence:** record visits to the main player surfaces; meaningful
  playback, Shuffle, queue, preference, and pool actions; whether each action
  succeeded, was rejected, or made no change; action-to-result time; loading,
  stalls, interruptions, dialogs, and recovery; and app background, exit,
  restart, and crash recovery. Analysis may derive retries, abandoned flows,
  early reshuffles, repeated skips, and delays, but the journal never infers
  frustration, taste, or dislike. Mouse movement, raw keystrokes, and unrelated
  operating-system activity are excluded.
- **Feedback events:** record test-session boundaries, protocol version,
  randomized block, visible blinded label, actual hidden algorithm/version,
  tester-supplied context and output category, questionnaire presentation or
  omission, every rating and optional note required by the validation standard,
  the optional implicated too-soon track, each block-level everyday-use choice,
  exclusions declared before unblinding, and algorithm reveal. A submitted
  response is immutable; later corrections link to it, while readable reports
  show the latest corrected answer and preserve the audit trail.
- **Failures and evidence integrity:** failure events identify the operation and
  stage, stable category/code, affected domain identities, user-visible effect,
  severity and recoverability, attempted recovery and outcome, and sanitized
  technical context with app and algorithm versions. Optional local attachments
  may retain stack traces, but credentials, memory dumps, and ordinary file paths
  are excluded. A failed required journal write, broken sequence, checksum
  failure, or replay mismatch automatically marks the affected testing session
  unscorable; playback may continue, but incomplete evidence cannot validate it.
- **Replay input events:** record library-scan start/completion/failure; immutable
  library snapshots with compact added/changed/unavailable/restored/removed
  differences; track-identity conflicts and resolutions; shuffle-pool creation,
  change, deletion, and snapshotting; explicit preference changes with old and
  new states; history import; and testing-epoch start. Checksum-addressed
  snapshot attachments avoid emitting unchanged tracks repeatedly, and every
  queue references the exact inputs on which its decision was based.
- **Versioning:** separately version each event type, the journal/export package,
  and the immutable algorithm plus configuration fingerprint because they evolve
  independently. Raw evidence is never rewritten during an upgrade; internal
  compatibility readers interpret older events and represent absent facts as
  unknown. Derived views and reports may be rebuilt. An unknown required version
  makes replay explicitly unsupported rather than allowing events to be skipped
  or a validation result to be claimed.
- **Mobile capture and developer diagnostics:** use one rich, compact local
  journal by default rather than separate ordinary and tester logging tiers.
  It records the agreed playback, queue, shuffle, meaningful-action, friction,
  feedback, state-input, and failure evidence without automatic upload. Only
  unusually expensive or specialized facilities--exhaustive candidate traces,
  live raw-event inspection, replay tooling, and full sanitized stack traces--
  require developer mode. Scored-study questionnaires and blinding are a study
  workflow, not a different capture tier, and behavioral evidence is never
  treated automatically as subjective feedback.
- **One-click contribution:** after a clear initial disclosure, a tester can use
  Send test data to package data not acknowledged by an earlier successful send,
  include prerequisite snapshots, transmit it to the configured destination,
  verify receipt, and mark the transmitted range. The page states the included
  categories and approximate size, so the deliberate button press supplies
  informed consent without a second confirmation dialog. Sending is optional
  and never affects offline playback.
- **Consumer-first presentation:** normal playback surfaces contain no event
  names, technical IDs, diagnostics, developer controls, or persistent logging
  indicators. A separate Test Data page shows sessions recorded, storage use,
  last successful send, sharing categories, an optional note, and the send
  action. Its expandable detailed view shows readable timelines, queues, partial
  listening, and errors; raw evidence and specialist tools remain in developer
  mode. Questionnaires appear only in deliberately started scored studies.
- **Mobile retention:** never automatically delete unsent evidence or compact
  state required for history, coverage, preferences, and the active queue. Use
  a 250 MB soft budget for detailed history; after receipt and checksum
  verification, compact oldest acknowledged detail beyond that budget while
  recording the removed event range and checksums. If unsent data reaches the
  budget, core recording continues and storage is flagged only on the Test Data
  page. A tester may opt to keep all local evidence.
- **Tester recognition:** before the first send, require a familiar name or
  nickname chosen by the tester, retain it for later submissions, and keep it
  editable on the Test Data page. Use that name as the primary label in received
  packages without requiring an account, email, or system username. An invisible
  installation identity may prevent accidental merging of duplicate names or
  multiple devices but is not exposed as tester-facing terminology.
- **Contribution transport:** use file export plus the operating-system share
  flow for the Windows prototype, while keeping the send interface independent
  of any provider. For streamlined mobile testing, target direct upload to
  managed private storage with non-interactive installation authentication,
  checksum acknowledgement, idempotent retry, and manual file/share export as a
  fallback. Choosing Supabase, Firebase, a serverless upload broker, or another
  provider belongs to the downstream mobile architecture decision rather than
  this event contract.

## Answer

### Contract boundary

The Windows prototype uses an append-only **usage journal** as its authoritative
validation record. Replaying the journal with its checksum-addressed library,
pool, history, configuration, and trace snapshots must reconstruct shuffle
sessions, every queue revision, playback-derived history, coverage state,
feedback, and failures exactly. Disposable state snapshots may accelerate
startup, but they are caches rather than competing evidence.

The journal records information only. It never captures audio. Partial playback
is retained as **countable playback time**: time during which the player delivers
track audio while not paused, seeking, buffering, or known to be muted. It does
not claim that the listener attended to or physically heard the output; uncertain
audibility is recorded as unknown rather than guessed.

### Common event schema

Every event uses a compact envelope and a separately versioned typed payload:

| Field | Contract |
| --- | --- |
| `event_id` | Globally unique immutable event identity. |
| `event_type`, `event_version` | Stable event kind and the version of that kind's meaning and payload. |
| `sequence_number` | Gap-detectable definitive order within one journal/testing epoch. |
| `occurred_at_utc` | Human-correlatable wall-clock time. |
| `monotonic_time_ms` | Clock-change-safe elapsed time within the app run. |
| `app_version`, `app_run_id`, `testing_epoch_id` | Software and lifecycle context. |
| `shuffle_session_id`, `queue_revision` | Present when an event concerns a stable shuffled queue. |
| `playback_encounter_id` | Present when an event belongs to one continuous playback attempt. |
| `track_id`, `queue_entry_id` | Stable track identity and the distinct generated or explicitly added queue occurrence. |
| `cause_event_id` | Links an outcome to the action or system event that caused it. |
| `payload` | Only the fields required by that event type; irrelevant identities are omitted. |

Technical field names stay internal. The journal viewer presents ordinary labels
such as **When**, **What happened**, **Track**, **Listening time**, **Queue
position**, **Why**, **Algorithm**, and **Error**, with raw fields hidden by
default.

Stable internal track IDs remain authoritative across filename or tag changes.
Track-referencing evidence also retains a readable metadata snapshot containing
title, artist, album, duration, and available disc/track numbers. Ordinary
journal entries do not contain full file paths.

### Required event families

#### Lifecycle and replay inputs

Record:

- testing-epoch and app-run start/end, background/foreground, clean exit, and
  crash recovery;
- library-scan start/completion/failure;
- immutable library snapshots with compact added, changed, unavailable,
  restored, and removed differences;
- track-identity conflicts and their resolution;
- shuffle-pool creation, change, deletion, and immutable snapshots;
- explicit preference changes with old and new Less Often, Neutral, Liked, or
  Favorite state;
- history import and usage-data reset.

Unchanged tracks are not re-emitted individually after every scan. Large library
and pool state lives in immutable checksum-addressed attachments, and each queue
references the exact snapshots used to decide it.

#### Shuffle and queue

Record:

- algorithm choice armed for the next explicit Shuffle;
- Shuffle requested, including chosen pool snapshot and armed mode;
- queue generated, with the full order and decision evidence below;
- queue activated, separately from generation so activation/persistence failure
  cannot masquerade as a replaced stable queue;
- Play Next, Add to Queue, remove, and reorder requested, applied, or rejected,
  retaining explicit duplicate queue-entry identities;
- current-position changes and their cause;
- queue restored after restart;
- queue replaced or naturally ended, including reached and unreached entries;
- a queued track becoming unavailable and the resulting skip/removal.

The journal stores the complete generated queue once and records later edits as
ordered changes. Replay reconstructs each queue revision without writing another
full queue after every edit.

#### Playback

For every playback encounter, record:

- start, track, queue entry, starting position, and source: queue, manual choice,
  replay, or repeat;
- progress checkpoints approximately every 15 seconds and at state boundaries,
  including current position and newly accumulated countable playback time;
- pause, resume, seek positions, buffering, known mute/output loss, and restored
  audibility;
- end, exact countable playback total, and reason: natural completion, brief
  skip, manual change, queue replacement, app exit, unavailable file, or failure;
- the system-derived meaningful-exposure and listened-threshold transitions that
  mutate recency or coverage;
- playback failure, interruption duration, recovery attempt, and outcome.

Replay independently re-derives both thresholds and treats disagreement with the
recorded transition as a bookkeeping failure. Checkpoints bound crash-time loss;
the final encounter event carries the exact normal-path total.

#### Friction and meaningful interaction

Record visits to the main Now Playing, Queue, History, Pool, and testing surfaces;
meaningful playback, Shuffle, queue, preference, and pool actions; success,
rejection, or no-change outcomes; action-to-visible-result time; loading, stalls,
interruptions, dialogs, and recovery; and app background, exit, restart, and
crash recovery.

Analysis may derive rapid retries, abandoned flows, early reshuffles, repeated
brief skips, or unusual latency. It must not infer frustration, taste, or dislike.
Mouse movement, raw keystrokes, and unrelated operating-system activity are never
recorded.

#### Feedback and scored studies

Record scored-session boundaries, protocol version, randomized block, visible
blinded label, actual hidden algorithm/version, tester-supplied context and
output category, questionnaire shown/submitted/skipped, all ratings and optional
notes required by the validation standard, any implicated too-soon track,
block-level everyday-use choices, exclusions declared before unblinding, and
algorithm reveal.

Submitted feedback is immutable. A correction links to the original submission;
the readable report shows the corrected current answer while preserving the
audit trail. Ordinary behavioral data never substitutes for subjective feedback.

#### Failure and evidence integrity

Failure events carry operation and stage, stable category/code, affected domain
identities, user-visible effect, severity, recoverability, attempted recovery and
outcome, sanitized technical context, and app/algorithm versions. Optional local
developer attachments may retain sanitized stack traces. Credentials, raw memory
dumps, ordinary full file paths, and unrelated device data are excluded.

A failed required write, broken sequence, checksum failure, or replay mismatch
marks the affected scored session **unscorable**. Playback may continue, but
incomplete evidence cannot count toward validation.

### Shuffle-decision diagnostics

Every generated queue records:

- immutable pool, history, coverage, preference, and configuration input
  snapshot references;
- actual algorithm/version, configuration fingerprint, blinded label, and seed;
- the complete resulting queue;
- at every position, the chosen track's coverage, recency, explicit-preference,
  and diversity components plus protections, exclusions, fallbacks, and
  relaxations that affected the choice;
- for positions 1-70, a small ranked set of alternative candidates; and
- references to any optional exhaustive trace attachment.

Recording every rejected candidate at every position is not the default: it is
quadratic, repetitive, and unnecessary for exact replay because preserved inputs
and code identity can recompute the candidate set. Developer mode may enable a
compressed exhaustive trace for a targeted reproduction.

### Storage, performance, and retention

The working journal is an append-only SQLite database so writes are transactional
and crash-resistant. Immutable snapshots and large optional traces are separate,
compressed, checksum-addressed attachments. Human-readable reports are generated
on demand rather than duplicated or maintained during playback. Routine logging
must remain off latency-sensitive audio/UI work, and specialist tracing must not
be required for core evidence.

For the Windows validation prototype:

- compact core evidence has no automatic expiry;
- storage use is visible and warnings precede material growth;
- exhaustive tracing stops at its configurable cap rather than deleting evidence;
- core logging continues when optional tracing stops;
- scored sessions are never automatically removed; and
- evidence is exported and checksum-verified before deliberate removal.

For long-running mobile testing:

- unsent evidence is never automatically deleted;
- state required for listening history, coverage, preferences, and the active
  queue is never compacted away;
- detailed history has a 250 MB soft local budget;
- only successfully received, checksum-verified detail may be compacted beyond
  that budget, oldest first, with removed ranges and checksums recorded;
- reaching the budget with unsent evidence produces a quiet Test Data-page flag
  while core capture continues; and
- a tester may choose to keep all evidence locally.

### Privacy, readability, and contribution

Data remains local unless the tester deliberately exports or sends it. Testing
exports are readable by default: stable IDs coexist with the approved metadata
snapshot so a human can diagnose repeats and queue behavior. A disclosure shows
the included categories and approximate size; an anonymous ID-only export remains
available. Audio content is never included.

Before the first contribution, the tester supplies a familiar name or nickname,
which remains editable and labels later packages. No account, email, advertising
identifier, system username, or device serial is required. A hidden installation
identity may prevent accidental merging of duplicate names or multiple devices,
but is not user-facing vocabulary.

An export package contains:

- a versioned manifest and covered event range;
- newline-delimited JSON events;
- referenced snapshots and optional diagnostic attachments;
- checksums for every component;
- the untouched machine-readable evidence; and
- an on-demand human-readable session report.

The Windows prototype creates this package and opens the operating-system share
flow. The provider-neutral mobile **Send test data** action packages events not
acknowledged by an earlier successful send, includes prerequisite snapshots,
uploads to managed private storage, verifies a checksum receipt, and marks the
range sent. Retries are idempotent, manual file/share export remains available,
and sending never affects offline playback. The concrete storage/provider choice
is deferred to the mobile architecture decision.

### Reset

The normal usage-data reset offers export first, requires confirmation, ends the
active shuffle session, clears its queue, removes journal-derived listening,
partial exposure, coverage, feedback, and failure history, and begins a newly
identified testing epoch. It preserves the scanned library and explicit track
preferences. A distinct reset-everything action may also remove preferences and
the library index.

### Versioning and replay compatibility

Version independently:

1. each event type's schema and meaning;
2. the journal/export packaging format; and
3. the immutable algorithm plus configuration fingerprint.

Upgrades never rewrite raw historical events. Compatibility readers interpret
known older versions, representing facts that were not recorded as unknown;
derived views and reports may be rebuilt. Encountering an unknown required event
or package version makes replay explicitly unsupported rather than silently
skipping evidence. Algorithm or holdout retuning always creates a new identity.

### Mobile-MVP subset and presentation

The mobile reduction is a reduction in expensive diagnostics and visible testing
chrome, not in useful organic evidence. The compact playback, queue, shuffle,
meaningful-action, friction, feedback, replay-input, and failure families above
remain enabled locally by default. Mobile omits synthetic-simulation artifacts,
exhaustive candidate traces, live raw-event inspection, and full stack traces
unless developer mode requests them; scored-study events exist only during an
intentionally started study.

Normal Now Playing and queue surfaces contain no event vocabulary, technical IDs,
diagnostics, developer controls, or persistent logging indicators. A separate
**Test Data** page shows sessions recorded, storage use, last successful send,
sharing categories, an optional note, and the send action. An expandable detailed
view provides readable timelines, queues, partial listening, and errors. Raw
fields, exhaustive tracing, replay tools, and live inspection stay behind
developer mode, preserving a consumer-quality experience for friends and other
organic testers.

## Lightweight requirement review input: 2026-11-30

Kirill explicitly requires lightweight ordinary operation and discussion of
feature conflicts. The mobile 250 MB soft budget above is not a hard bound:
unsent detail continues growing indefinitely. Ticket 18 must reconcile bounded
detailed evidence with essential history, retrospective routing reapplication
and replay before 12 compiles the phone contract. This records a known conflict,
not approval to delete evidence or silently change the retained policy.

Ownership clarification (Kirill, 2026-11-30): 12 owns the lightweight phone
retention recommendation and user decision before persistence/evidence build,
including unsent growth, exact old-queue replay and saved-history reapplication.
20/21 verify the adopted policy; 26 handles contribution-specific compaction
later. This supersedes the request above to resolve phone retention within 18.
Existing no-deletion rules remain until explicitly amended.
