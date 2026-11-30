# Freshness-Aware Music Shuffle

An experimental local music player that tests a different answer to a familiar
shuffle problem: how can a large library feel surprising without repeatedly
hiding the tracks you have not heard in a long time?

This repository currently contains the Windows validation prototype. It scans
a local music library read-only, creates stable freshness-aware queues, plays
audio in the browser, and records a replayable local journal for evaluating the
shuffle behavior. The eventual product target is an Android-first mobile app,
with Android as the main daily-use/test platform. iOS is planned for friends and
testers after Android is working with some polish, without waiting for its finalization.

> **Status:** active prototype validation. The player is usable, while the
> shuffle candidates and measurement approach are still being tested against a
> real library.

![Freshness-Aware Music Shuffle prototype showing the Now Playing view](docs/assets/prototype-now-playing.png)

## Why this exists

Uniform random shuffle is fair per draw, but it can still produce repetition
and leave parts of a large collection effectively invisible. This project
explores a coverage-aware model with three constraints:

- keep the queue unpredictable rather than sorting by age
- protect recently heard tracks from immediate repetition
- give long-unheard tracks bounded opportunities to return

Explicit preferences can adjust priority, but no preference silently removes a
track from coverage.

## Prototype highlights

- read-only scanning for MP3, M4A/AAC, Opus, FLAC, and WAV libraries
- deterministic, seed-stable queue generation for paired comparisons
- two freshness-aware candidates plus uniform and weighted control modes
- stable queues that survive restarts and do not reorder when modes change
- countable playback measurement that excludes pauses and forward seeks
- append-only SQLite event journal for replayable validation evidence
- plain Python HTTP server and framework-free HTML, CSS, and JavaScript UI

The detailed implementation notes live in [the prototype README](prototype/README.md).
The evolving terminology and behavioral model are captured in
[CONTEXT.md](CONTEXT.md), while the research and resolved work items remain in
[the project map](.scratch/freshness-aware-shuffle/map.md).

## Run locally

Requires Python 3.13 or newer.

```powershell
python -m pip install -r requirements.txt
python prototype/app/server.py --library-root "C:\path\to\Music"
```

Then open `http://127.0.0.1:8765`. The server binds only to localhost. Runtime
state, library metadata, and listening history stay in `prototype/data/` and
are deliberately excluded from Git.

You can instead set `MUSIC_LIBRARY_ROOT`; without either setting, a fresh clone
defaults to the current user's `Music` folder.

## Verification

Focused regression and flow checks are included in `prototype/`:

```powershell
python prototype/ticket15_regression_test.py
python prototype/persistence_test.py
python prototype/e2e_flow_test.py
python prototype/study_harness_test.py
python prototype/evidence_path_test.py
python prototype/journal_migration_test.py
```

Every suite boots its own server on a temporary data directory and an
ephemeral port, so none of them writes to the listening history in
`prototype/data/`. The suites that need tracks scan the real library read-only;
set `MUSIC_LIBRARY_ROOT` to choose it explicitly.

`prototype/smoke_test.py` is the original large-library validation harness. It
expects `MUSIC_LIBRARY_ROOT` to point to a representative validation library
containing all five supported audio formats.

The prototype also carries the scored-session listening study that the
validation standard requires: preregistered balanced blocks, label-hidden
until each block's everyday-use choice, with an export package and a standalone
verifier. It records evidence for the study; it does not evaluate the
listening gate. See the prototype README.

## Project direction

The next work is to plan and build a useful Android player. Basic correctness
and replay checks come first; the larger automated algorithm comparisons can
proceed separately. The first app records ordinary use and offers optional
ratings/comments without interrupting playback or requiring per-track responses.
It scans the phone's actual music library rather than assuming the Windows one.

Algorithm options and an evidence page are required. The page distinguishes
recorded data, missing information and a later formal study. Formal listening
validation is planned after the phone app is useful. The algorithm remains
provisional until all validation gates pass.

See [the current project map](.scratch/freshness-aware-shuffle/map.md) and
[the ticket review and confirmed decisions](.scratch/freshness-aware-shuffle/ticket-redesign-20261129.md).
Tickets distinguish planning that needs user input, GLM execution and actual
user listening. No Android build or device result exists yet.

Ticket 12's [Android specification](specs/android-mvp.md) and
[build contracts](specs/android-execution.md) passed independent review. Ticket 12
is resolved; testing storage/size targets are approved. The focused saved-history
repair in ticket 10 passed with its independent review.

Ticket 19, the first Android slice, is in progress under [`mobile/`](mobile/).
Its toolchain scripts, an independent export verifier and a first port of the
shared rules to Kotlin exist; none of the Kotlin has been compiled yet. Its
status and pending steps are in the ticket's Execution record and in
[the checkpoint handoff](handoffs/20261130-182600-ticket-19-android-tracer-checkpoint.md).
The full comparison campaign remains separate.
