# Freshness-Aware Music Shuffle

This context describes how the app distinguishes generated shuffle order from
what the listener actually hears.

## Language

**Shuffle session**:
The lifetime of one stable shuffled queue, from its creation until it is
explicitly replaced. Its order, queue edits, and current position survive app
restarts.
_Avoid_: Listening session

**Shuffle pool**:
The chosen set of eligible tracks from which a shuffle session is generated.
Each session retains a snapshot of that set even if the source collection later
changes.
_Avoid_: Queue, playlist

**Coverage cycle**:
A persistent rediscovery pass in which every track in a shuffle pool retains a
coverage claim until it becomes a listened track. Queue placement, unreached
status, and meaningful exposure do not satisfy the claim.
_Avoid_: Queue cycle, play count

**Queued track**:
A track placed at a position in a shuffle session, whether or not playback ever
reaches it. Generated shuffle entries are unique; explicit user actions may add
extra entries for the same track.
_Avoid_: Played track

**Unreached track**:
A queued track whose playback never begins before its shuffle session is
replaced. Its prior listening and coverage state remain unchanged.
_Avoid_: Unplayed track

**Playback encounter**:
One continuous attempt to hear a track, retaining its countable playback time even
when the track is paused, skipped, interrupted, or never listened to fully.
_Avoid_: Play, stream

**Countable playback time**:
Time during which the player delivers track audio while not paused, seeking,
buffering, or known to be muted. It measures delivered playback, not attention
or proof that the listener physically heard it.
_Avoid_: Actual audible time, elapsed track position

**Listened track**:
A track whose accumulated meaningful exposures within a coverage cycle reach
half its duration, subject to a 30-second minimum and four-minute maximum. A
track shorter than 30 seconds qualifies when heard to its natural end. It
receives the full listening-history effect; merely appearing in a queue does
not make a track listened.
_Avoid_: Recent track

**Meaningfully exposed track**:
A track with at least 30 seconds of countable playback time in an encounter whose
accumulated playback has not yet made it a listened track. It receives a
smaller future-priority reduction without immediately satisfying long-unheard
coverage. Shorter playback does not change future priority or imply dislike.
_Avoid_: Played track, listened track

**Liked track**:
A track explicitly marked for a modest positive shuffle preference, bounded at
`1.5×` ordinary weighting in flexible queue positions.
_Avoid_: Favorite, inferred preference

**Favorite track**:
A track explicitly marked for the strongest positive shuffle preference,
bounded at `2×` ordinary weighting in flexible queue positions.
_Avoid_: Liked track, inferred preference

**Less-often track**:
A track explicitly marked for a reduced shuffle preference, bounded at `0.5×`
ordinary weighting without losing eligibility or its coverage claim.
_Avoid_: Disliked track, excluded track, inferred preference

**Usage journal**:
The authoritative ordered local record used to reconstruct playback, queue,
shuffle, feedback, and failure history. It records information about listening
but never captures audio content.
_Avoid_: Analytics, audio recording, diagnostic log

## Lightweight operation requirement (confirmed 2026-11-30)

The app must remain reasonably lightweight in installed size, persistent app
data, memory and shuffle computation. Music-file storage is separate. Large
simulation archives are development evidence, not a runtime dependency.
Do not require users to retain an ever-growing archive of complete past queues
and decision traces merely to update shuffle weights and coverage. Preserve
the listening facts needed by the agreed history/routing rules. If a requested
feature conflicts with lightweight operation, explain the measured or supported
tradeoff to Kirill before settling the design. Numeric budgets remain undecided.

Kirill accepted a small snapshot comparison as the next testing direction.
Longitudinal ordinary-use evidence can accumulate gradually, with optional
future tester contributions under the existing consent/contribution contract.
Those observations do not alone establish controlled comparisons or the full
validation standard. Exact pilot limits and retention policy still need closure.
