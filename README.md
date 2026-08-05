# Freshness-Aware Music Shuffle

An experimental local music player that tests a different answer to a familiar
shuffle problem: how can a large library feel surprising without repeatedly
hiding the tracks you have not heard in a long time?

This repository currently contains the Windows validation prototype. It scans
a local music library read-only, creates stable freshness-aware queues, plays
audio in the browser, and records a replayable local journal for evaluating the
shuffle behavior. The eventual product target is an Android-first mobile app,
with iOS planned after the core model is validated.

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
```

`prototype/smoke_test.py` is the original large-library validation harness. It
expects `MUSIC_LIBRARY_ROOT` to point to a representative validation library
containing all five supported audio formats.

## Project direction

The immediate work is to complete real-world prototype testing, compare the
candidate shuffle strategies, and use that evidence to choose the mobile MVP
behavior. The issue documents under `.scratch/freshness-aware-shuffle/issues/`
record resolved decisions and the remaining path rather than presenting the
prototype as a finished product.
