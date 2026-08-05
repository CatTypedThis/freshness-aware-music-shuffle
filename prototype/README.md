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
smoke_test.py    headless pipeline test against the real library
server_smoke.py  server + audio range-serving test
e2e_flow_test.py end-to-end user-flow test over the HTTP API (run before handoff)
ticket15_regression_test.py  regression tests for the seek/sub-checkpoint fixes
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
consumes, but it does **not** run the full three-gate study itself — that is
[Run Real-Library Validation](../.scratch/freshness-aware-shuffle/issues/10-run-real-library-validation.md).
What it provides:

- deterministic, seed-stable queue generation for paired-seed comparison
- per-position decision evidence (lane, coverage, preference weight,
  protections, alternatives) recorded for every generated queue
- the five-algorithm comparison surface (B, A, fresh uniform, weights-only,
  oldest-first) with blinded labels for label-hidden sessions
- the replayable journal from which every queue revision, playback encounter,
  threshold transition, and failure can be reconstructed exactly
