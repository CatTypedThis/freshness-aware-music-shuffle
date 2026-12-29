# Freshness-Aware Music Shuffle

An experimental local music player that tests a different answer to a familiar
shuffle problem: how can a large library feel surprising without repeatedly
hiding the tracks you have not heard in a long time?

The [Windows prototype](prototype/README.md) tests queue generation and listening
history in a browser. The [Android player](mobile/) is in development. It shares
shuffle and listening rules across platforms through Kotlin Multiplatform and
uses native Android services for media access and playback.

**Project status.** [GitHub Issues](https://github.com/CatTypedThis/freshness-aware-music-shuffle/issues) tracks work and dependencies.
The [Android integration](https://github.com/CatTypedThis/freshness-aware-music-shuffle/issues/2) is in progress. The shuffle default
remains provisional pending quantitative comparisons and a listening study.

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

The [prototype README](prototype/README.md) describes the implementation.
[Domain terms](CONTEXT.md) and the [shuffle rules](.scratch/freshness-aware-shuffle/issues/05-define-shuffle-contract.md)
explain how coverage, recency and preferences interact.

## Run the Windows prototype locally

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

## Windows prototype checks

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

## Android player

The [product specification](specs/android-mvp.md) covers offline listening,
queue behaviour, storage limits and optional feedback. The [implementation
contracts](specs/android-execution.md) describe the planned interfaces and
acceptance checks. They predate the first Android implementation.

At the [12 December checkpoint](https://github.com/CatTypedThis/freshness-aware-music-shuffle/commit/70d01b10787769f7ffd71f9952ad2315a50e0305),
the Kotlin core compiled and 27 of 28 JVM tests passed. One replay test found
differences in five fixtures. The Android build and phone checks remain
unverified. The [integration issue](https://github.com/CatTypedThis/freshness-aware-music-shuffle/issues/2) tracks the remaining work.

## Shuffle validation

The [reviewed correctness run](validation/runs/av3-m1-scoped-history/independent-review.md)
covers the Python implementation and saved listening history. These checks
inspect the committed evidence and replay the portable fixtures locally.

```powershell
python mobile/tools/inspect_m1.py --result validation/runs/av3-m1-scoped-history/m1.json --require-scoped-history
python -m validation.replay --all
```

[Automated comparisons](https://github.com/CatTypedThis/freshness-aware-music-shuffle/issues/1) and the
[phone listening study](https://github.com/CatTypedThis/freshness-aware-music-shuffle/issues/5) address different questions.
Ordinary listening and optional comments can inform the study design.
Choosing a validated default requires the full set of checks in the
[validation standard](.scratch/freshness-aware-shuffle/issues/06-define-validation-standard.md).
