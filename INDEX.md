# Freshness-Aware Music Shuffle

[GitHub Issues](https://github.com/CatTypedThis/freshness-aware-music-shuffle/issues) · [Product overview](README.md) · [Vocabulary](CONTEXT.md)

## Android player

| Question | Where to look |
|---|---|
| What should the offline player do? | [Requirements and storage limits](specs/android-mvp.md) · [Design decisions](.scratch/freshness-aware-shuffle/issues/11-decide-mobile-mvp-design.md) |
| How do the modules fit together? | [Architecture and build contracts](specs/android-execution.md) · [Android runtime](mobile/androidApp/src/main/kotlin/org/kirill/freshshuffle/TracerRuntime.kt) |
| Where are shuffle and listening rules implemented? | [Queue generation](mobile/core/src/commonMain/kotlin/org/kirill/freshshuffle/shuffle/ShuffleEngine.kt) · [Listening history](mobile/core/src/commonMain/kotlin/org/kirill/freshshuffle/history/) |
| Where are the controls and playback service? | [Shared screens](mobile/sharedUi/src/commonMain/kotlin/org/kirill/freshshuffle/ui/) · [Android playback](mobile/androidApp/src/main/kotlin/org/kirill/freshshuffle/playback/) |
| How does the app find music and save state? | [Media catalogue](mobile/androidApp/src/main/kotlin/org/kirill/freshshuffle/catalog/) · [Local storage](mobile/androidApp/src/main/kotlin/org/kirill/freshshuffle/storage/) · [Evidence export](mobile/androidApp/src/main/kotlin/org/kirill/freshshuffle/transfer/EvidenceExporter.kt) |
| How is the build checked? | [Build and test tools](mobile/tools/) · [Core tests](mobile/core/src/commonTest/kotlin/org/kirill/freshshuffle/) · [Device tests](mobile/androidApp/src/androidTest/kotlin/org/kirill/freshshuffle/TracerInstrumentedTest.kt) |

## Shuffle rules and evidence

- [Shuffle contract](.scratch/freshness-aware-shuffle/issues/05-define-shuffle-contract.md) · [Listening records](.scratch/freshness-aware-shuffle/issues/13-define-observability-and-usage-event-contract.md) · [Validation standard](.scratch/freshness-aware-shuffle/issues/06-define-validation-standard.md)
- [Python reference implementation](validation/methods.py) · [Saved-history tests](validation/tests/test_scoped_history.py) · [Portable fixtures](validation/fixtures/portable-v3/)
- [Correctness and replay commands](README.md#shuffle-validation) · [Reviewed results](validation/runs/av3-m1-scoped-history/independent-review.md) · [Snapshot comparison plan](specs/automated-validation-snapshot.md)

## Windows prototype

- [Setup and checks](README.md#run-the-windows-prototype-locally) · [Implementation notes](prototype/README.md) · [Local server](prototype/app/server.py) · [Browser interface](prototype/app/static/)
- [Queue generation](prototype/app/shuffle.py) · [Listening time](prototype/app/listening.py) · [Event journal](prototype/app/journal.py) · [Study harness](prototype/app/study.py)

## Background

[Research](.scratch/freshness-aware-shuffle/research/) · [Early prototypes](.scratch/freshness-aware-shuffle/prototypes/) · [Completed decisions and work](.scratch/freshness-aware-shuffle/issues/)
