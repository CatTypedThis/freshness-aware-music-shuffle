# Define the Validation Standard

Type: grilling
Status: resolved
Claimed by: Codex
Blocked by: 01, 02, 05

## Question

Which baselines, synthetic simulations, real-session metrics, listening
protocol, and pass/fail thresholds will provide sufficient evidence that the
new shuffle is measurably and subjectively better?

## Comments

The resolved [Define the Freshness-Aware Shuffle Contract](05-define-shuffle-contract.md)
requires validation to compare hybrid recency decay with time-only and
listen-count-only variants, nearby horizons and ratios around the `10/30` and
`25/70` defaults, and full versus partial cross-pool coverage satisfaction.
Pass/fail rules must also bound long waiting tails because the contract makes a
cohort coverage guarantee rather than a fixed per-track shuffle deadline.

## Answer

### Validation decision

Validation uses three independent gates rather than a composite score:

1. **Contract integrity:** the algorithm and prototype preserve every settled
   queue, history, recency, coverage, and preference invariant.
2. **Quantitative evidence:** controlled simulation shows materially better
   freshness and bounded waiting tails without collapsing into predictable
   oldest-first behavior.
3. **Real listening evidence:** label-hidden use shows that the improvement is
   perceptible and does not make surprise, enjoyment, or preference balance
   worse.

All three gates must pass. Strong results in one gate cannot compensate for a
failure in another, and an inconclusive result does not pass.

### Comparison suite

Run identical paired seeds, histories, and listener-behavior traces against:

- **Fresh uniform permutation**, the ordinary-shuffle control;
- **Persistent uniform deck**, which isolates persistence and coverage from
  recency weighting;
- **Oldest-first order**, used only as a high-coverage, low-surprise diagnostic
  extreme rather than a baseline the candidate must beat on freshness;
- **Weights-only permutation**, which tests probabilistic recency and preference
  weighting without protected coverage entitlement; and
- **Spotify-style best-of-several permutations**, explicitly labelled as a
  proxy because Spotify's exact candidate count and scoring are unpublished.

The coverage hybrid is the candidate. Its required experimental variants are
not additional baselines:

- hybrid, time-only, and listen-count-only recency, calibrated to the same
  `7 days / 30 qualifying listens` anchors;
- coverage density at fixed horizons: low (`8/30`, `20/70`), default (`10/30`,
  `25/70`), and high (`12/30`, `30/70`);
- coverage horizons at fixed counts: earlier (`10/25`, `25/60`), default
  (`10/30`, `25/70`), and later (`10/40`, `25/80`); and
- full versus source-pool-only cross-pool satisfaction.

Full satisfaction closes a listened track's active claim in every pool that
contains it. Source-pool-only satisfaction closes only the claim belonging to
the pool from which playback originated; other pool claims remain open while
global recency still follows the track. Do not introduce fractional claims.

The five distinct coverage configurations, three recency models, and two
cross-pool rules produce 30 screening combinations. Screen them on a
preregistered 60% of paired seeds and advance only Pareto-efficient finalists.
Run the full pass/fail and robustness suites on the untouched 40%. Retuning
after inspecting holdout results requires a new algorithm version and fresh
holdout seeds.

### Synthetic simulations

Use four layers of evidence:

1. A deterministic **contract suite** covers queue uniqueness and stability,
   coverage floors, hard recency, small-pool relaxation, skips and accumulated
   exposure, explicit duplicate entries, pool changes, cross-pool claims, and
   replay from persisted state and seeds.
2. Paired **core Monte Carlo** scenarios use 2,429-track libraries, cold and
   mature histories, session lengths of 5, 20, 50, and 100 listened tracks,
   frequent reshuffling, and 0%, 5%, and 20% explicitly preferred tracks.
3. A **robustness suite** uses 30-, 100-, 2,000-, and 10,000-track pools,
   concentrated artists and albums, heavy skipping, repeated short sessions,
   imports and deletions, and adversarial histories designed to expose buried
   tracks.
4. The finalists run against the audited 2,429-track primary library shape and
   metadata, followed by the real listening protocol below.

Mature-history scenarios run for at least three complete coverage-cycle
equivalents. Use at least 200 paired seeds per core scenario and 100 per
robustness scenario, increasing the count when confidence intervals remain too
wide. Persist every configuration, seed, generated queue, state transition,
listener event, fallback, and failure so results are exactly replayable.

### Quantitative scorecard

Report raw distributions as well as summaries for:

- invariant, deterministic-replay, hard-recency, queue-stability,
  queue-uniqueness, and queue-only history-mutation failures;
- coverage-floor satisfaction, fallback counts, every-prefix open-claim and
  long-unheard yield, recent-repeat rate, and coverage-cycle completion;
- median, p95, p99, and maximum **satisfaction wait**, measured as other
  qualifying listens while a claim remains open;
- median, p95, p99, and maximum **queue burial**, measured as regenerated
  queues in which an open claim remains outside the reached prefix;
- repeated-prefix overlap and cross-seed rank variability;
- matched-track rank and exposure lift for Favorite, Liked, Neutral, and Less
  Often states, plus any protected-coverage displacement;
- adjacent same-artist rate, artist-gap distribution, album runs, and diversity
  constraint relaxations;
- Jain's index over normalized per-track exposure, always paired with the
  waiting-tail distribution; and
- generation time, persistence/reload correctness, memory use, and
  scanner/identity failures on the real library.

### Quantitative pass thresholds

The quantitative gate requires all of the following:

- zero invariant, replay, hard-recency, uniqueness, stability, or history
  bookkeeping violations;
- coverage floors in 100% of feasible queues, with every relaxation logged and
  proven mathematically necessary from the available candidates;
- under controlled full-listen behavior, p99 satisfaction wait no greater than
  `2.5 x pool size` other qualifying listens and observed maximum no greater
  than `3 x pool size`;
- at least a 20% improvement over weights-only in both p99 and maximum
  satisfaction wait;
- at least a 30% reduction from fresh uniform in early recent-repeat rate
  through position 70;
- at prefixes 30 and 70, at least half of the longest-unheard yield improvement
  available between uniform and oldest-first;
- repeated-prefix overlap and rank variability remain on the uniform side of
  the midpoint between uniform and oldest-first;
- matched exposure is monotonic (`Favorite > Liked > Neutral > Less Often`),
  configured weight caps are never exceeded, and preference never weakens a
  protected coverage floor;
- artist and album clustering is no worse than uniform; and
- generation-time p95 is below 250 ms at 2,429 tracks and below 2 seconds at
  10,000 tracks on the recorded validation machine.

Every comparative claim must meet both its practical margin and a paired 95%
bootstrap confidence interval that excludes failure. When a comparison has no
attainable headroom or its interval remains too wide, record it as inapplicable
or inconclusive rather than silently counting it as a pass.

### Real listening protocol

Use a single-listener, label-hidden, randomized crossover study comparing the
tuned candidate, the strongest practical simulation baseline, and fresh
uniform:

- complete 18 valid sessions, six per algorithm, arranged into six randomized
  balanced blocks;
- require each valid session to last at least 45 minutes or reach 10 qualifying
  listened tracks;
- keep the real-library shuffle pool fixed and use shared global history,
  generating each queue immediately before its session;
- allow and log natural skips, pauses, queue edits, manual selections, and
  early reshuffles;
- hide algorithm names and diagnostics until the session's ratings have been
  submitted;
- spread sessions across at least two weeks and record listening context,
  device/output, duration, and interruptions; and
- replace rather than score a session invalidated by technical failure or an
  unavoidable interruption, recording the exclusion before unblinding it.

After each session, collect 7-point ratings for **felt fresh**, **pleasantly
surprising**, **too predictable**, **overall enjoyment**, and **would keep
listening**. Also collect a bipolar Favorite-balance rating, a yes/no
**something repeated too soon** flag with an optional track, and one optional
free-text note. After each three-session block, require a label-hidden choice
of the queue behavior preferred for everyday use.

Automatically record brief skips, meaningful exposures, listened tracks,
early exits, reshuffles, queue edits, manual selections, and time before each
action. These events explain ratings; they must not be interpreted
automatically as taste or dislike.

### Real-listening pass thresholds

The listening gate requires:

- the candidate is the everyday-use choice in at least four of six blocks;
- its median felt-fresh rating is at least one point above both the strongest
  practical baseline and uniform;
- overall enjoyment and would-keep-listening are each no more than 0.5 points
  below the strongest practical baseline;
- pleasant surprise is no more than 0.5 points worse and predictability no more
  than 0.5 points higher than that baseline;
- no algorithm-caused hard recent-repeat violation, excluding an explicit
  replay or manual selection;
- median Favorite balance remains within one point of neutral;
- brief-skip rate is no more than 10 percentage points above the strongest
  practical baseline; and
- early exits and reshuffles show no repeated adverse pattern attributable to
  the candidate.

If exactly one non-safety threshold is inconclusive, run one preregistered
extension of six sessions, two per algorithm. A safety failure or clear
label-hidden preference for a baseline fails immediately.

### Selecting the validated variant

Among variants that pass every gate, prefer in order:

1. stronger label-hidden everyday-use preference;
2. better p99 and maximum waiting tails when ratings are practically tied
   within 0.5 points;
3. stronger early freshness when tails are tied within 5%; and
4. the simpler default: hybrid recency, `10/30` and `25/70`, and full
   cross-pool satisfaction.

Depart from the defaults only for a material improvement. If no variant passes
all three gates, the outcome is **not validated**; do not select the least-bad
variant as the MVP behavior.
