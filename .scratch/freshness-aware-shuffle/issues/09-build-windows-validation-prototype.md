# Build the Windows Validation Prototype

Delivery lane: GLM execution
Readiness: complete; historical work, no action requested
User participation: No action requested; execution is complete

Type: task
Status: resolved
Blocked by: 04, 07, 08, 13

## Current use after the 2026-11-29 redesign

This remains a completed Windows instrument. It is not the phone product or a
requirement to listen on Windows. Ticket 10 now owns automated experiments; 19-21
build the useful Android app. Future phone study work is 22/27/28/23/24. Historical
implementation claims below are not evidence that a validation gate passed.

## Question

Can the selected shuffle behavior and player experience be combined into a
safe read-only Windows prototype that indexes and plays the user's real music
library while recording the evidence needed for validation?

## Comments

Implement the testing strategy from
[Prototype Candidate Shuffle Behavior](07-prototype-shuffle-behavior.md): use
Candidate B as the initial high-signal treatment without treating it as the
final winner, and provide the algorithm-switching control specified by
[Prototype the Player and Queue Experience](08-prototype-player-experience.md).
Every generated queue and listening event must record the actual algorithm and
version even when the visible test label is blinded.

Implement the player-first hierarchy and transition settled in
[Prototype the Player and Queue Experience](08-prototype-player-experience.md):
algorithm selection arms the next explicit Shuffle, while the active stable
queue retains its own visible mode and never changes order merely because a
different mode was selected.

## Answer

### Built and verified against the real library

The prototype lives in `prototype/` and is a read-only local music player:
`python app/server.py` from that directory opens a local-only web UI on
`127.0.0.1:8765`. It was validated against an audited 2,429-track real-world
library, not a synthetic fixture.

**Library (ticket 04):** recursive long-path- and Unicode-safe scanning handles
all five valid formats (MP3, M4A/AAC, Opus, FLAC, WAV), validates containers
(the mislabeled HTML page is skipped), reads duration/tags/artwork via
mutagen, and assigns stable content-hash track IDs that survive tag edits. A
re-scan produces identical IDs. Artwork is lazy-loaded.

**Shuffle (tickets 05, 07):** Candidate B (random reserved coverage slots) is
the default high-signal treatment; Candidate A (adaptive guard) is the
conservative endpoint; fresh uniform, weights-only, and oldest-first are the
diagnostic controls — all reachable through the one-press selector with
blinded neutral codes for label-hidden sessions. Every algorithm produces a
unique, full queue; the 10/30 and 25/70 coverage floors hold; hard recency
excludes a just-listened track from positions 1-30; preference multipliers are
bounded (Less 0.5×, Neutral 1×, Liked 1.5×, Favorite 2×). Generation is
seed-stable and deterministic.

**Player experience (ticket 08):** player-first hierarchy with Now Playing +
stable Up Next as the primary workspace. The algorithm selector **arms the
next Shuffle**; the active stable queue keeps its own visible mode and is never
reordered by selecting another — verified by an explicit invariant test. The
current track's Less Often / Neutral / Liked / Favorite control sits directly
on the playback surface; testing controls live in a compact inspector.

**Observability (ticket 13):** an append-only, thread-safe SQLite usage journal
is the authoritative record. It captures the required event families —
testing-epoch and app-run lifecycle, library scan, pool snapshot, algorithm
armed, shuffle requested, queue generated (with full order and per-position
decision evidence), queue activated, queue edits, position changes, playback
start/checkpoint/state/transition/end, preference changes, and failures — with
gap-free sequence numbers. Countable playback time accrues from forward
playback position (not wall-clock), so pauses stop audio delivery exactly as
the contract specifies; it drives the meaningful-exposure (≥30s) and listened
(half-duration, 30s min / 4min max) thresholds. The journal never records
audio content or ordinary file paths.

**Audio serving:** HTTP Range support so the browser audio element can seek
(verified with two slice requests returning correct 206 / Content-Range).

**Verification:** `smoke_test.py` (9 sections, all green) and
`server_smoke.py` (6 endpoint checks, all green) exercise the full pipeline
headlessly against the real library. See `prototype/README.md`.

### Boundary

This ticket built the evidence-capturing instrument; it did not run the
three-gate validation study itself. That is
[Run Real-Library Validation](https://github.com/CatTypedThis/freshness-aware-music-shuffle/issues/1), which this
prototype now unblocks. The prototype is a throwaway validation tool, not the
production mobile app.
