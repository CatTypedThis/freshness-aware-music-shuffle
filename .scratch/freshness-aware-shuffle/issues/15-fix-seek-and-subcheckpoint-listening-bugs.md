# Fix Seek-Inflation and Sub-Checkpoint Countable-Time Loss

Delivery lane: GLM execution
Readiness: complete; historical work, no action requested
User participation: No action requested; execution is complete

Type: task
Status: resolved
Blocked by: (none — surfaced by 09, independent fix)

## Question

Two bugs in the Windows prototype's countable-playback accounting corrupt the
listening evidence before validation can rely on it. How precisely should each
be fixed so the recorded countable playback time matches the contract's
definition of delivered audio?

## Comments

Surfaced during hands-on testing of the prototype built in
[Build the Windows Validation Prototype](09-build-windows-validation-prototype.md).
Reproduced against the live server on 2026-08-05.

### Bug 1 — Forward seeks are counted as delivered audio (inflates exposure)

Reproduction: play a track 0→10s, seek to 40s, play to 45s. True audible time
is 15s. The journal recorded `countable_seconds: 45.0`, counting the 30-second
seek jump as playback.

Root cause: `listening.py:apply_checkpoint` derives the countable interval from
`position_delta = position_seconds - last_position_seconds`. A forward seek
produces a positive delta indistinguishable from continuous playback. The
glossary and contract (ticket 05) are explicit: **"Seeking contributes no
audible time."** Seeking must zero the interval that contains it.

A backward seek produces a negative delta (already dropped by the `max(0, ...)`
guard), so it does not inflate — but the *forward* case is unhandled.

### Bug 2 — Playback shorter than the first checkpoint interval loses all raw data

Reproduction: play 20s then skip before any `timeupdate` checkpoint fires. The
journal recorded `countable_seconds: 0.0`; the 20s of audio delivery vanished.

Root cause: the frontend checkpoints only every ~15s via `timeupdate` and at
state changes. If the encounter ends (skip/stop) before the first checkpoint,
no countable time was ever banked, and `end_encounter` records zero. Short
listens that end early lose their raw audio-delivery evidence entirely.

This does not affect *derived* listening state (a 20s listen is correctly a
brief skip under the glossary), but it loses the raw evidence the journal
contract (ticket 13) requires: "progress checkpoints about every 15 seconds and
at state changes... the final encounter event carries the exact normal-path
total."

### Deliberate (not a bug) — sub-30s listens are not "listened"

Partial listens below 30s correctly do **not** appear as listened or
meaningfully-exposed in the derived state. This is the contract working as
intended: under 30s is a brief skip that "changes neither freshness nor
coverage." The History tab is a view of derived listening state, not a raw play
log. The raw encounter is still in the journal — but the bugs above corrupt
that raw data, which is why the deliberate behavior looks broken in practice.

## Answer

Both bugs fixed and verified by `prototype/ticket15_regression_test.py` (5
checks, all passing) plus the full smoke and e2e suites.

### Bug 1 — forward seeks no longer count as delivered audio

**Fix:** seeks are now reported explicitly by the frontend rather than detected
heuristically. The browser's `seeking` event fires before the position jumps
(while `currentTime` is still the old value), so the pre-seek interval is
banked as real playback; the `seeked` event fires after the jump and sends a
checkpoint with `seeked: true`, which `apply_checkpoint` recognizes by banking
zero countable time for that interval while still advancing the position
cursor. This is exact, not a wall-clock heuristic — it cannot false-positive
on fast continuous playback or false-negative on slow seeks.

**Verified:** play 0→10s, seek to 40s, play to 45s now records exactly 15.0s
(was 45.0s). Continuous playback of 50s with no seek still records 50.0s.

### Bug 2 — short listens no longer lose their final interval

**Fix:** `end_encounter` now accepts a `final_position_seconds` parameter and
banks the interval between the last checkpoint and the real stop position.
The frontend's skip, previous, and ended handlers all pass `audio.currentTime`
as the final position. The server route threads it through to
`AppState.end_encounter` → `listening.end_encounter`.

**Verified:** a 20s listen that ends in a skip before any 15s checkpoint now
records exactly 20.0s (was 0.0s).

### What stayed deliberate

Sub-30s listens still do not become "listened" or "meaningfully exposed" in
derived state — that is the glossary contract, not a bug. But the raw
audio-delivery evidence is now accurate, so a 20s listen is correctly recorded
as 20s of countable playback (a brief skip) rather than vanishing entirely.
