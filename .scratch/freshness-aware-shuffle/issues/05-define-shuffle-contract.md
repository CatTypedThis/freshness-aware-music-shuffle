# Define the Freshness-Aware Shuffle Contract

Delivery lane: Planning: user participation
Readiness: complete; historical work, no action requested
User participation: No action requested; historical planning is complete

Type: grilling
Status: resolved
Claimed by: Codex
Blocked by: 01, 02

## Question

What precise promises should one stable shuffle session make about listened
recency, unreached tracks from prior queues, pool membership, skips, repeats,
long-unheard coverage, and bounded user preference boosts?

## Comments

## Answer

### Subsequent product amendment: 2026-11-30

Ticket 18 now records Kirill's approved listening-history routing controls.
All Songs ignores separate-playlist listening by default; optional imports use
the existing partial-exposure treatment, with a dependent full-listen option.
Per-playlist exceptions override general defaults. Changes affect future
listening unless the user selects the saved-history checkbox. Preserve source
facts and active queues. See [18's current specification](../../../specs/automated-validation.md)
section 3 for the authoritative current policy and remaining technical work.
The unconditional global-history wording below records the original design;
do not port it as the current app default. The required full/source-only
experimental comparisons remain requirements of 06, to be reconciled in 18.

### Stable queue and pool

- A shuffle session snapshots its selected shuffle pool and listening state at
  generation time. Every eligible track appears exactly once in the generated
  queue.
- The whole queue is freshness-aware. Positions after the protected early
  horizon remain weighted by coverage, recency, explicit preference, surprise,
  and diversity; they do not become a uniformly random remainder.
- Listening events never reorder the active queue. The generated order,
  explicit queue edits, and current position survive app restarts until the
  user explicitly replaces the queue.
- `Play Next`, `Add to Queue`, replay, and repeat actions may explicitly add
  duplicate entries. They do not reorder the remaining generated entries.
- Changes to the source pool apply to the next shuffle. Unavailable files may
  be skipped or removed without reordering the remainder.

### Listening, skips, and repeats

- Playback shorter than 30 seconds is a brief skip: it changes neither
  freshness nor coverage and never implies dislike.
- An encounter with at least 30 seconds of actual audible playback is a
  meaningful exposure. It receives a partial recency effect but does not by
  itself satisfy coverage.
- Meaningful exposures accumulate within the current coverage cycle. A track
  becomes listened when the accumulated exposure reaches half its duration,
  subject to a 30-second minimum and four-minute maximum. A track shorter than
  30 seconds qualifies when heard to its natural end. Seeking contributes no
  audible time.
- Explicit repeats create genuine listening events and refresh recency, but a
  track has only one coverage claim per active cycle and repeats never infer a
  preference.

### Persistent coverage and long-unheard behavior

- Every track in a pool retains a coverage claim until it becomes listened.
  Merely being queued, remaining unreached in an abandoned queue, or receiving
  one meaningful exposure does not satisfy the claim. Unreached tracks gain no
  additional queue debt.
- The prototype must place at least 10 open coverage claims in positions 1-30
  and at least 25 in positions 1-70. The longest-unheard candidates receive the
  strongest advantage earliest; freshness-aware influence continues throughout
  the remaining queue without rigid later quotas.
- These are cohort-level guarantees. No named track is promised an early
  position by a fixed shuffle count, because that would require queue debt or
  increasingly deterministic oldest-first ordering. Validation must measure
  long waiting tails and reject algorithms that repeatedly bury a subset.
- A full listen initially satisfies the track's active coverage claims across
  every pool containing it. Validation must compare partial cross-pool
  satisfaction before this becomes a final product rule.

### Recency

- Recency decays through both elapsed time and subsequent qualifying listening.
  This hybrid is the prototype default and a validation hypothesis, not a
  settled long-term curve.
- After a full listen, the track is excluded from positions 1-30 until either
  seven days pass or 30 other tracks become listened. Positions 31-70 apply a
  strong fading penalty.
- A meaningful exposure applies half the soft recency penalty but creates no
  hard exclusion.
- When a small pool cannot fill the protected prefix, use all non-recent tracks
  first, then relax the exclusion from least recent to most recent with
  weighted randomness among similar candidates. Never create automatic
  duplicates. Reduce a coverage quota only when too few open claims exist, and
  record every fallback for validation.

### Explicit preference

Each track has one explicit, non-stacking preference state:

- Less Often: `0.5x` ordinary weighting;
- Neutral: `1x`;
- Liked: at most `1.5x`;
- Favorite: at most `2x`.

Skips, repeats, and play counts never infer these states. Preference affects
weighted selection but cannot break queue uniqueness or stability, displace
the protected coverage floors, or override hard recency protection. Less Often
reduces opportunity without removing eligibility or the coverage claim;
removing the track from a pool is the separate exclusion mechanism.

### Pool membership and global history

- A genuinely new track receives an open claim and becomes eligible in the
  next shuffle.
- Removing a track removes that pool's outstanding obligation. Re-adding the
  same identified track restores its global listening history rather than
  making it artificially new; an already-satisfied claim in the current cycle
  is not recreated.
- If the pool starts a new cycle while the track is absent, the re-added track
  enters that current cycle with an open claim.
- Global listening history follows track identity across pools. Pool-specific
  membership never resets recency.

### Required validation variants

The downstream validation must compare the hybrid recency model with time-only
and listen-count-only decay, test nearby prefix horizons and ratios around the
`10/30` and `25/70` defaults, and compare full versus partial cross-pool claim
satisfaction. These are tuning hypotheses around the contract's stable queue,
actual-listening, explicit-preference, and persistent-coverage promises.
