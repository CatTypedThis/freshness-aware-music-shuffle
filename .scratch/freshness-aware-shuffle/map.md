# Freshness-Aware Shuffle Prototype and MVP Plan

Label: wayfinder:map

## Destination

Produce a working Windows prototype that validates freshness-aware shuffle
against a real local music library, then use the evidence to produce a
decision-complete specification and implementation plan for an Android-first,
eventually cross-platform mobile MVP.

## Notes

- This map explicitly carries execution through a throwaway validation
  prototype. It does not carry execution into the production mobile app.
- The prototype is Windows-only, uses the user's real library read-only, and
  may supplement it with synthetic libraries for controlled experiments.
- The product is a standalone local music player. Its core playback, history,
  queue, and shuffle functions work offline without an account or cloud
  service.
- A shuffle creates a stable queue over a chosen shuffle pool. Global listening
  history follows a track across pools.
- Being queued is not being listened to. Previous queue position and the
  portion of the queue actually reached must remain distinguishable.
- Validation requires both measurable improvement over baselines and positive
  real-session listening feedback.
- The MVP focuses on local playback, freshness-aware shuffle, history, queue
  control, shuffle pools, and bounded preference boosts.
- Use `background-research` for research tickets, `prototype` for prototype
  tickets, and `grilling` plus `domain-modeling` for product decisions.
- Refer to the project glossary in `CONTEXT.md`.

## Decisions so far

<!-- Resolved ticket pointers are appended here. -->

- [Audit the Real Music Library](issues/04-audit-real-library.md) — the 2,429-track
  primary real-world library is the validation pool; a smaller secondary
  library remains available as a robustness fixture for scanner, identity,
  artwork, and media edge cases.

- [Define the Freshness-Aware Shuffle Contract](issues/05-define-shuffle-contract.md)
  — the full stable queue remains freshness-aware while actual listening drives
  recency and persistent coverage, protected by `10/30` and `25/70` early
  floors and bounded explicit preferences.

- [Define the Validation Standard](issues/06-define-validation-standard.md) —
  the shuffle must pass independent contract, quantitative, and label-hidden
  listening gates against five causal baselines, with preregistered holdouts
  and explicit waiting-tail bounds.

- [Prototype Candidate Shuffle Behavior](issues/07-prototype-shuffle-behavior.md)
  — Candidate B is the provisional high-signal testing treatment, Candidate A
  is the conservative endpoint, and a one-press algorithm selector remains an
  MVP testing capability until empirical validation settles the default.

- [Prototype the Player and Queue Experience](issues/08-prototype-player-experience.md)
  — Use the player-first hierarchy; neutral one-press mode selection arms the
  next explicit Shuffle while the active stable queue remains unchanged.

- [Define the Observability and Usage-Event Contract](issues/13-define-observability-and-usage-event-contract.md)
  — an authoritative local usage journal preserves replayable queues, partial
  playback, decisions, feedback, and failures while rich mobile testing remains
  consumer-first, private by default, and simple to contribute.

- [Build the Windows Validation Prototype](issues/09-build-windows-validation-prototype.md)
  — a read-only local player indexes and plays the real validation library across all
  five formats, runs Candidate B/A plus the three controls with the
  arms-the-next-Shuffle selector, and records the replayable append-only usage
  journal; verified headless against the 2,429-track library.

- [Fix Seek-Inflation and Sub-Checkpoint Countable-Time Loss](issues/15-fix-seek-and-subcheckpoint-listening-bugs.md)
  — seeks are now flagged by the frontend and bank zero countable time, and the
  final partial interval before a skip/stop is banked via the real stop
  position; both verified by regression tests against the live server.

## Not yet specified

- Further candidate-specific failure modes or controls may emerge only after
  the now-specified scored-session harness enables genuine listening sessions.
- The production implementation plan's detailed module seams, performance
  budgets, and migration path depend on Android research and prototype
  evidence.
- The later-feature roadmap can be sharpened after the shuffle-focused MVP
  boundary has been validated.

## Out of scope

- Building and releasing the production Android or iOS app; this effort ends
  with its validated MVP specification and implementation plan.
- Implementing cover-art search, metadata correction, cutting, equalization,
  or other modification of music files.
- Implementing contextual mixes such as Calm, Morning, Gym, or Sleep.
- Accounts, cloud sync, streaming catalogues, and online-dependent core
  playback.
- [Prototype the Deep-Sea Mobile Visual Direction](issues/14-prototype-deep-sea-mobile-visual-direction.md)
  — deferred beyond this effort; the supplied theme remains tentative
  inspiration until visual identity becomes a material concern.
