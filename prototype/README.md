# Freshness-Aware Shuffle — Windows Validation Prototype

A read-only local music player built to validate freshness-aware shuffle
against the user's real library, while recording the evidence the validation
standard requires. This is the **throwaway validation prototype** the wayfinder
map carries execution through; it is not the production mobile app.

## What it does

- **Indexes a real validation library** read-only: MP3, M4A/AAC, Opus, FLAC, WAV,
  with long-path- and Unicode-safe scanning, stable track IDs that survive tag
  edits, container validation (a mislabeled HTML page is skipped), and lazy
  artwork. See ticket [Audit the Real Music Library](../.scratch/freshness-aware-shuffle/issues/04-audit-real-library.md).
- **Generates freshness-aware queues** with Candidate B (random reserved
  coverage slots) as the high-signal treatment, Candidate A (adaptive guard)
  as the conservative endpoint, and Fresh Uniform / Weights-Only / Oldest-First
  as diagnostic controls. Coverage floors (10/30, 25/70), hard recency, and
  bounded explicit preferences all hold. See ticket [Define the Freshness-Aware
  Shuffle Contract](../.scratch/freshness-aware-shuffle/issues/05-define-shuffle-contract.md).
- **Plays with a player-first hierarchy**: Now Playing + stable Up Next are the
  primary workspace. The algorithm selector **arms the next Shuffle** — the
  active queue keeps its own visible mode and is never reordered by selecting a
  different one. The current track's Less Often / Neutral / Liked / Favorite
  preference is directly on the playback surface. See ticket [Prototype the
  Player and Queue Experience](../.scratch/freshness-aware-shuffle/issues/08-prototype-player-experience.md).
- **Records a replayable usage journal**: an append-only SQLite database
  capturing lifecycle, library, pool, shuffle-decision, queue, playback,
  friction, and failure events. Countable playback time drives the
  meaningful-exposure and listened thresholds; the journal never captures audio
  or ordinary file paths. See ticket [Define the Observability and Usage-Event
  Contract](../.scratch/freshness-aware-shuffle/issues/13-define-observability-and-usage-event-contract.md).
- **Runs the scored-session listening study**: six preregistered balanced
  randomized blocks over Candidate B, Weights-Only, and Fresh Uniform with a
  label-hidden everyday-use choice per block, an exact validity rule,
  exclusions and corrections that never rewrite evidence, and an export
  package with a standalone verifier. See ticket
  [Complete the Scored-Session Validation Harness](../.scratch/freshness-aware-shuffle/issues/16-complete-scored-session-validation-harness.md)
  and the section below.

## Run it

```bash
# from the prototype/ directory
python app/server.py
# then open http://127.0.0.1:8765
```

The server is local-only (binds to 127.0.0.1). On first use, press
**Scan library** in the Library view, then open the testing controls to create
a pool and press **Shuffle**.

Dependencies: Python 3.13+, `mutagen` (`pip install mutagen`). No other
frameworks; the frontend is plain HTML/CSS/JS.

The first start after the study harness was added applies one additive
migration to an existing usage journal: a nullable `scored_session_id` column
and its index. No stored event is rewritten, but the journal file's bytes
change. See `journal_migration_test.py`.

## Listening study harness

The **Study** tab carries the scored-session study that
[Define the Validation Standard](../.scratch/freshness-aware-shuffle/issues/06-define-validation-standard.md)
calls for. It never evaluates the listening gate itself. Under the revised
[project map](../.scratch/freshness-aware-shuffle/map.md), ticket 10 covers automated
validation. A genuine study is deferred to the useful Android app and is planned
in 22, built in 27, approved for launch in 28, performed in 23 and analysed in 24.
The first phone app needs only ordinary records and optional feedback.

- **Evidence class is a property of the data directory.** Only the live
  `prototype/data` records genuine evidence. Any other data directory is a
  practice instance: its banner says so, and a synthetic store can never be
  reopened as genuine.
- **Assignments are preregistered** before the first session: one recorded
  seed, six blocks of three sessions, each block a random permutation of the
  three behaviors, with an optional two-block extension. The schedule is
  never regenerated.
- **Blinding.** A session shows only a neutral code such as `Q01`. The
  assigned behavior leaves the store only through that block's reveal, and an
  export omits the seed and the schedule of every block not yet revealed.
- **Validity.** A session counts once it spans 45 minutes or has 10 distinct
  qualifying listened tracks. Interruptions, restarts, failed required
  writes, and replay mismatches are recorded; a session whose evidence cannot
  be trusted is unscorable and its slot is offered again.
- **Evidence.** The study store is a separate append-only, hash-chained
  SQLite file. Every journal event inside a session is linked to the scored
  session and the shuffle session and anchored on the chain. Corrections and
  exclusions are appended events; the original answers stay readable.
- **Export.** `/api/study/export` returns a zip with the scorecard, the raw
  study and usage events, track snapshots, and checksums. It contains no
  audio and no file paths. `study_export.verify_package` replays a package on
  its own and checks it against its own claims.

To try it without touching genuine evidence, run a second instance on another
data directory:

```bash
python app/server.py --port 8790 --data-dir "<TEMP>\shuffle_study_practice"
# then open http://127.0.0.1:8790/#study
```

Three assumptions are recorded rather than proven: `weights_only` stands in
for the "strongest practical baseline" that the standard names only by role;
the 45 minutes are the wall-clock span, pauses included; and the reveal is
per block, only after the label-hidden everyday-use choice. Changing the
baseline changes the protocol fingerprint, so the study would be set up anew.

## Structure

```
app/
  library.py     read-only scanner: 5 formats, stable IDs, validation, artwork
  listening.py   countable playback → meaningful exposure → listened → coverage
  shuffle.py     Candidate A/B + controls, contract floors, decision evidence
  journal.py     append-only SQLite event store (thread-safe, replayable)
  state.py       app state: pools, sessions, queue revisions, encounters, prefs
  server.py      local HTTP server: JSON API, range-request audio, artwork
  static/        player-first frontend (index.html, styles.css, app.js)
  clock.py       clock seam, so tests can move time
  study.py       the harness: lifecycle, validity, feedback, blinding, export material
  study_protocol.py  protocol constants, schedule, validity rule, answer checks
  study_store.py append-only hash-chained study store (scored_study.db)
  study_replay.py  re-derives threshold transitions from raw usage events
  study_export.py  export package, scorecard, standalone package verifier
  static/study.js, study.css  the Study view (renders only; filters nothing)
smoke_test.py    headless pipeline test against the real library
server_smoke.py  server + audio range-serving test (isolated instance)
e2e_flow_test.py end-to-end user-flow test over the HTTP API (run before handoff)
ticket15_regression_test.py  regression tests for the seek/sub-checkpoint fixes
study_harness_test.py        study harness over the HTTP API on a fixture library
evidence_path_test.py        replay, anchors, integrity, export and verifier cases
journal_migration_test.py    old-schema journals open and keep their events
persistence_test.py, layout_regression_test.py
test_harness.py  boots isolated servers: temp data dir, never the live port
study_test_support.py  fixture library, fake clock, client for the study suites
study_ui_check.py, .mjs  headless-browser run of the participant screens
study_ui_shim_check.py, .mjs  the Study view's own handlers driven in Node, no browser
```

## Tests

Every suite runs against a disposable instance: a temporary data directory,
an ephemeral port, and a process marker that makes the app refuse the live
data directory at all. The real-library suites scan the library read-only.
Run them from `prototype/`:

```bash
python study_harness_test.py
python evidence_path_test.py
python journal_migration_test.py
python persistence_test.py
python layout_regression_test.py
python ticket15_regression_test.py
python e2e_flow_test.py
python server_smoke.py
python smoke_test.py            # needs MUSIC_LIBRARY_ROOT
python study_ui_shim_check.py   # needs Node 22+; no browser
python study_ui_check.py        # needs Node 22+ and Microsoft Edge; headless
```

## Resolved bugs (previously known)

Two countable-playback accounting bugs were fixed in
[Fix Seek-Inflation and Sub-Checkpoint Countable-Time Loss](../.scratch/freshness-aware-shuffle/issues/15-fix-seek-and-subcheckpoint-listening-bugs.md):

1. **Forward seeks no longer count as delivered audio.** The frontend flags
   seeks via the browser's `seeking`/`seeked` events; a seeked checkpoint banks
   zero countable time. Play 10s → seek to 40s → play to 45s now records 15s.
2. **Short listens no longer lose their final interval.** `end_encounter` banks
   the interval up to the real stop position (passed as `final_position`). A
   20s listen that skips before the first checkpoint now records 20s.

Sub-30s listens not appearing as "listened" in the History tab remains
**deliberate** per the glossary (under 30s is a brief skip, not a listen).

## Validation hooks

This prototype produces the evidence the validation standard (ticket 06)
consumes, but it does **not** run the full three-gate study itself.
[Automated validation](../.scratch/freshness-aware-shuffle/issues/10-run-real-library-validation.md)
belongs to ticket 10; future real phone study work is split across 22/27/28/23/24.
The Windows harness remains a reference instrument, not a requirement to listen
on Windows before building Android.
What it provides:

- deterministic, seed-stable queue generation for paired-seed comparison
- per-position decision evidence (lane, coverage, preference weight,
  protections, alternatives) recorded for every generated queue
- the five-algorithm comparison surface (B, A, fresh uniform, weights-only,
  oldest-first) with blinded labels for label-hidden sessions
- the replayable journal from which every queue revision, playback encounter,
  threshold transition, and failure can be reconstructed exactly
