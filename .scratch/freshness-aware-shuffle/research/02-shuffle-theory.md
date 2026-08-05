# Shuffle Theory for a Freshness-Aware Stable Queue

Research completed 2026-07-30. Sources are original papers, official
specifications, or authoritative reference implementations.

## Executive answer

No single established shuffle algorithm provides all of the desired behavior.
The strongest prototype candidate is a layered design:

1. **Persist listening state across Shuffle presses.** Only a qualifying
   listening event changes freshness or coverage state. Merely placing a track
   in a queue changes nothing.
2. **Reserve part of every early prefix for a persistent coverage deck.** A
   track leaves that deck only when it is actually listened to. This is the
   layer that can prevent unreached tracks from being forgotten across
   reshuffles.
3. **Order candidates with exact weighted sampling without replacement.**
   Gumbel-top-\(k\), equivalently exponential keys, produces a stable weighted
   permutation with no duplicates. Freshness and a capped favorite multiplier
   can be expressed as positive weights.
4. **Apply bounded local diversity constraints while materializing the early
   queue.** Prefer a simple artist/album spacing reranker with an explicit
   relaxation rule. DPPs are principled but unnecessarily complex for an MVP
   without reliable audio-similarity features.
5. **Materialize and persist the queue, seed, algorithm version, and input-state
   revision.** Do not recompute weights while that shuffle session is active.

Weighted randomness is useful for surprise, but it has no finite starvation
bound: a positive-weight track can lose repeatedly. A shuffle bag gives a
coverage guarantee, but a pure 2,000-track bag suppresses favorites until an
entire cycle finishes. A protected coverage lane plus a bounded flexible lane
combines the useful parts of both.

The prototype should compare at least four models: a new uniform permutation
on every Shuffle, a persistent uniform deck, a freshness-weighted permutation,
and the coverage-lane hybrid. The last model is the recommended lead candidate,
not a settled product choice.

## Required distinction: queue state is not listening state

The mathematical techniques below allocate *positions*. The product's source
of truth must instead record *qualified listening events*. Queue generation,
inspection, seeking past a track, app termination, and replacing a queue must
not update `last_listened`, exposure debt, or coverage-deck membership.

This distinction is essential. If queue position were treated as exposure, a
track at position 700 would be marked “served” even when the listener stopped
at position 20. Every fairness guarantee in this report is conditional on
updating state from actual listening rather than queue inclusion.

The playback threshold, skip semantics, and treatment of partial plays remain
product decisions for the shuffle-contract ticket.

## What the established techniques actually guarantee

### 1. Uniform permutation and shuffle bags

Fisher-Yates generates a uniformly random permutation in linear time, assuming
unbiased random choices at each swap. NIST's algorithm specification describes
swapping each item with a uniformly chosen item from the remaining suffix and
gives \(O(N)\) running time ([NIST, “Fisher-Yates shuffle”][1]).

A materialized permutation already satisfies two important properties:

- every eligible track appears exactly once;
- its order is stable until the queue is replaced.

Android Media3 uses this same product shape: shuffle mode plays a precomputed
random order, plays every item once, and preserves the existing order as far as
possible when playlist items change ([Android Media3 playlist
documentation][2]). This is a useful playback integration contract, but it does
not define cross-session freshness.

A **shuffle bag** persists which values remain rather than drawing afresh each
time. Apple's `GKShuffledDistribution` formally specifies the characteristic
property: no value repeats until all possible values have been used
([Apple GameplayKit documentation][3]).

**Guarantee:** a persistent bag gives no repeat before exhaustion, provided a
draw really consumes the item.

**Limitation for this app:** recreating a fresh permutation every time Shuffle
is pressed discards the bag guarantee. A pure persistent bag spanning 2,000+
tracks may also be too rigid: a favorite already heard in the current cycle
cannot return until every other track has been heard. Skips and permanently
unwanted tracks can prevent exhaustion unless their semantics are explicit.

### 2. Weighted sampling without replacement

Efraimidis and Spirakis define successive weighted sampling without replacement
so that, at each draw, item \(i\) has probability

\[
P(i\text{ next}) = \frac{w_i}{\sum_{j\in R}w_j}
\]

among the remaining set \(R\). Their key-based algorithm independently draws
\(u_i\sim U(0,1)\), computes \(u_i^{1/w_i}\), and takes the largest keys
([Efraimidis and Spirakis][4]). A numerically safer equivalent is:

\[
t_i = \frac{-\ln u_i}{w_i}
\]

and sorting by increasing \(t_i\).

The Gumbel-top-\(k\) formulation computes

\[
s_i = \log w_i + g_i,\qquad g_i\sim \operatorname{Gumbel}(0,1)
\]

and takes the largest \(k\) scores. Kool, van Hoof, and Welling prove that this
is an exact sample without replacement ([Kool et al.][5]). With \(k=N\), the
result is a complete weighted permutation; with equal weights it reduces to a
uniform permutation.

For this app, the full permutation is attractive because:

- tracks do not repeat inside one queue;
- weighting changes early rank rather than whether a track exists in the
  queue;
- the queue can be reproduced from a state snapshot and random seed;
- an \(O(N\log N)\) sort for roughly 2,000 tracks is operationally trivial.

**Mathematical guarantee:** each next position is a probability-proportional-
to-weight draw from the remaining tracks. Every track appears once in a full
permutation.

**Non-guarantee:** positive weights do not bound waiting time across independently
regenerated queues. Even a very old track can randomly remain below the
listener's stopping point many times. Increasing age weights makes this less
likely, not impossible.

**Bounded boost:** if the user preference component is a multiplier
\(m_i\in[1,B]\), it can increase the first-draw odds of otherwise identical
tracks by at most \(B\). That cap is an odds guarantee within this sampling
layer; it is not a guarantee about final rank after coverage and diversity
constraints.

### 3. Fair scheduling and persistent debt

Resource schedulers solve an analogous problem: repeated allocations should
track target shares without allowing an active client to be forgotten.

Lottery scheduling gives clients tickets and allocates service in proportion
to ticket counts, but it is probabilistic and can vary substantially over short
intervals. Stride scheduling instead selects the smallest virtual `pass` value
and advances it by a stride inversely proportional to the client's tickets.
Waldspurger reports bounded pairwise relative error for stride scheduling and
also documents the caveat that ordinary stride scheduling can have
\(O(n)\) absolute error for highly skewed allocations; a hierarchical form
reduces that bound to \(O(\log n)\) ([Waldspurger][6]).

The Linux Completely Fair Scheduler is a practical reference implementation of
the same useful idea: account actual service in a per-task virtual runtime and
choose the task with the smallest virtual runtime, i.e. the task that has
received the least normalized service ([Linux kernel documentation][7]).

Deficit round robin demonstrates another relevant pattern: unused entitlement
is carried forward as a deficit and added to the next round's quantum. Its
original analysis gives constant-time work and a fairness discrepancy bounded
independently of interval length ([Shreedhar and Varghese][8]).

These scheduler guarantees do **not** transfer automatically to music. A CPU
quantum or packet is fungible; songs differ in duration and subjective value,
and a listener can skip or end a session. The transferable design principles
are:

- persist unserved credit;
- debit only actual service;
- cap the influence of priority weights;
- use a deterministic entitlement layer if starvation must be impossible;
- add randomness only within the freedom left by that entitlement.

A queue sorted only by least virtual runtime would maximize fairness but would
feel like “oldest/least-played first,” not shuffle. Virtual service or deficit
is therefore better used to define a protected candidate set or quota, with
random order inside it.

### 4. Diversity constraints

Maximal Marginal Relevance (MMR) greedily reranks candidates by a convex
combination of relevance and dissimilarity to already selected items.
Goldstein and Carbonell explicitly define the endpoints: one extreme is the
ordinary relevance ranking, the other maximal diversity
([Goldstein and Carbonell][9]). Translated here, “relevance” can be shuffle
priority and “similarity” can be same artist, same album, genre proximity, or
later an audio embedding.

Determinantal point processes (DPPs) are probabilistic subset models with
negative correlations, providing a principled quality-versus-diversity model
and exact inference. However, fixed-size DPP sampling has materially higher
cost, and the cited monograph gives \(O(Nk^3)\) sampling cost after kernel
decomposition for the general method ([Kulesza and Taskar][10]). More
importantly, an MVP with inconsistent local metadata has no trustworthy
similarity kernel.

**Recommendation:** use an MMR-like greedy reranker or simpler spacing rule for
the first \(H\) positions:

- avoid the same track unconditionally;
- avoid the same artist within \(g_a\) positions when feasible;
- optionally avoid the same album within \(g_b\) positions;
- if no feasible candidate exists, relax album first, then artist, and record
  the relaxation.

Hard spacing can be impossible in small or artist-dominated pools. Therefore
the relaxation order is part of the product contract. The hypothesis that
artist/album spacing improves perceived variety must be listening-tested; the
theory guarantees only the stated spacing when feasible.

### 5. Exploration versus exploitation

Multi-armed bandits formalize choosing between uncertain alternatives while
learning their reward. UCB1 combines empirical reward with an uncertainty bonus
and has a logarithmic expected-regret bound under bounded, stationary reward
distributions ([Auer, Cesa-Bianchi, and Fischer][11]).

That theorem is a poor direct fit for the MVP:

- a song's reward depends on context and mood rather than a stationary
  per-track distribution;
- 2,000+ tracks make feedback sparse;
- skips can mean dislike, interruption, or a desire for a different moment;
- explicit favorite boosts already express the requested preference without
  inference.

Bandits are therefore a later research direction for contextual mixes or
learned preferences, not the core freshness mechanism. If tried later, the app
must expose the learned behavior and allow reset/disable; it should not silently
convert ambiguous skips into permanent dislike.

## Recommended prototype model: protected coverage plus weighted surprise

This section is a **product hypothesis derived from the evidence**, not a
published algorithm with an off-the-shelf music guarantee.

### Persistent state

For each track in a shuffle pool, retain at least:

- stable track identity;
- last qualifying listen event/time;
- number of qualifying listens;
- membership in the current coverage epoch;
- explicit preference boost;
- optional recent skip/presentation state, kept separate from listens.

Global listening history should follow the track across pools. Coverage-epoch
membership may be pool-specific because “cover this album folder” and “cover
the whole library” are different promises; that choice belongs in the shuffle
contract.

### Queue construction

1. Snapshot the pool and listening state.
2. Define a recent-listen cooldown for the protected early horizon \(H\).
   Recently listened tracks are barred from that horizon when enough other
   tracks exist; the fallback for small pools must be explicit.
3. Maintain a persistent **coverage set** of tracks not yet listened to in the
   current coverage epoch. Queue placement does not remove a track.
4. Use a low-discrepancy interleaving rule so at least
   \(\lfloor \rho k\rfloor\) of the first \(k\) lane assignments come from the
   coverage set, while it is nonempty. The remaining fraction \(1-\rho\) is a
   flexible lane in which already-covered favorites may return.
5. Generate each lane's candidate order with Gumbel weighted sampling without
   replacement. Use a saturating freshness weight and a capped explicit
   preference multiplier. Do not allow zero final weights unless “never play”
   is an explicit user state.
6. Merge with deduplication, then apply bounded artist/album spacing.
7. Append all remaining pool tracks exactly once to form the complete stable
   queue.
8. Persist the resulting order, seed, algorithm version, pool revision, and
   state revision. No history changes occur until playback emits a qualifying
   listen.

Candidate freshness functions should be monotone but saturating, for example
piecewise age buckets or `1 + a*log1p(age)`, rather than an unbounded
exponential. The exact function is a tuning hypothesis. Saturation prevents
one extremely old track from making the queue nearly deterministic.

### Conditional guarantee supplied by the coverage lane

If:

- the pool remains fixed at \(N\) tracks;
- every protected coverage position reached by playback becomes a qualifying
  listen;
- skipped tracks are handled by a separately defined policy; and
- the interleaver supplies at least a fraction \(\rho\) of actual positions
  from the still-unheard coverage set,

then one coverage epoch finishes within at most

\[
\left\lceil \frac{N}{\rho}\right\rceil
\]

qualifying listened positions (up to the interleaver's rounding convention).
Only the remaining fraction \(1-\rho\) can be spent on tracks already heard in
that epoch. This is a derived counting guarantee, not a claim from the cited
scheduling papers.

The guarantee fails if the listener repeatedly skips a protected track, stops
before a protected position, changes the pool, or the implementation counts
queue placement as listening. Those cases require explicit contract rules.

### Why not just sort by last-played date?

An oldest-first sort supplies excellent coverage but almost no surprise. It
also creates a predictable boundary where recently imported or timestamp-poor
tracks dominate. The proposed hybrid makes coverage entitlement deterministic
while randomizing *which* entitled track comes next.

### Why not just increase old-track weights?

Weighting only changes probabilities. It cannot make “this unreached track will
eventually enter an actually heard prefix” true. The protected lane provides
that progress mechanism; weights control the order within the permitted set.

## Mathematical guarantees versus product hypotheses

| Claim | Classification | Conditions / caveat |
|---|---|---|
| Fisher-Yates yields a uniform full permutation | Established guarantee | Unbiased random integer selection |
| A materialized full queue has no duplicate tracks | Structural guarantee | Stable pool identity and correct implementation |
| Gumbel/exponential keys produce exact weighted sampling without replacement | Established guarantee | Independent random draws and strictly positive finite weights |
| A boost cap \(B\) caps first-draw odds between otherwise identical tracks at \(B\) | Derived guarantee | Before later constraints and only for the multiplicative boost component |
| Weighted random permutation prevents starvation | **False** | It lowers risk but supplies no finite bound |
| A persistent bag prevents repeats before exhaustion | Established guarantee | Only actual consumption removes items; membership changes need rules |
| The proposed \(\rho\)-coverage lane bounds completion by \(\lceil N/\rho\rceil\) listens | Derived conditional guarantee | Fixed pool, fulfilled protected positions, defined skip handling |
| Freshness weights make the queue feel fresher | Product hypothesis | Requires simulation and real listening |
| Artist/album spacing improves perceived variety | Product hypothesis | May hurt coherent album listening; requires testing |
| Completion and skip feedback reveal stable taste | Product hypothesis | Context-dependent and unsafe to assume in MVP |
| 2,000 tracks are computationally difficult to order | **False for these methods** | \(O(N)\) or \(O(N\log N)\) is small; behavioral correctness is the challenge |

## Evaluation plan for the validation ticket

### Baselines and candidates

Run identical histories and session lengths against:

1. **Fresh uniform:** regenerate a Fisher-Yates permutation on every Shuffle.
2. **Persistent uniform deck:** remove only listened tracks; refill on
   exhaustion.
3. **Recency sort:** oldest/never listened first, random tie breaks.
4. **Weighted permutation:** Gumbel order from freshness and capped preference
   weights.
5. **Coverage hybrid:** protected coverage lane plus weighted flexible lane and
   diversity reranking.

The first baseline isolates the reported failure. The second tests whether the
extra weighting is necessary. The third gives a high-coverage/low-surprise
extreme. The fourth reveals whether probabilities alone suffice. The fifth
tests the proposed balance.

### Synthetic simulations

At minimum simulate:

- 2,000 and 10,000-track pools;
- cold start and mature histories;
- fixed and variable session lengths such as 5, 20, 50, and 100 listened
  tracks;
- frequent reshuffling after short prefixes;
- 0%, 5%, and 20% boosted tracks;
- concentrated artist catalogues;
- skips, partial plays, new imports, deletions, and pool membership changes.

Use deterministic seeds and save every event so failures are replayable.

### Metrics

Measure early prefixes at \(K=10,25,50,100\), plus cumulative actual listening:

- **qualified-listen coverage:** unique tracks heard after \(T\) qualifying
  listens;
- **coverage completion:** listens needed to hear 50%, 90%, 95%, and 100% of
  the eligible pool;
- **overdue yield:** share of the first \(K\) drawn from never-heard or
  long-unheard cohorts;
- **recent-repeat violation rate:** early-prefix tracks heard within the last
  \(R\) qualifying listens;
- **waiting tail:** median, p95, p99, and maximum qualifying listens between a
  track's appearances;
- **favorite lift:** change in median rank and first-\(K\) exposure for boosted
  tracks versus matched unboosted tracks;
- **exposure concentration:** per-track actual exposure divided by target
  exposure;
- **diversity:** adjacent same-artist rate, artist gap distribution, same-album
  runs, and constraint-relaxation count;
- **stability/invariants:** duplicates, order mutations after queue creation,
  queue-only history mutations, and deterministic replay failures.

For exposure concentration, Jain's index

\[
J(x)=\frac{(\sum_i x_i)^2}{n\sum_i x_i^2}
\]

is bounded between 0 and 1 and is scale-independent
([Jain, Chiu, and Hawe][12]). Apply it to *normalized* exposure
\(x_i=\text{actual}_i/\text{target}_i\), not raw play counts, or intended
favorite boosts would be incorrectly labeled unfair. Always pair this aggregate
index with p95/p99/max waiting: a high average fairness score can hide one
buried track.

### Real listening evidence

Use paired, label-hidden sessions where practical. Alternate algorithms over
comparable pools and session lengths, then collect compact ratings for:

- “felt fresh”;
- “pleasantly surprising”;
- “too predictable”;
- “repeated something too soon”;
- “favorites dominated” or “favorites never appeared”;
- manual skips, queue edits, and early reshuffles.

The algorithm should not pass merely because it beats uniform shuffle on
coverage. It must also avoid collapsing toward deterministic oldest-first
ordering and must improve or preserve the user's listening ratings. Exact
pass/fail thresholds should be chosen by the validation-standard ticket after
baseline simulations expose the attainable ranges.

## Decisions the next tickets must make

The research supports the following decisions but does not settle their values:

- what playback threshold creates a qualifying listen;
- whether a manual skip consumes, postpones, penalizes, or quarantines a track;
- whether coverage epochs are global, per pool, or projected from global
  history;
- the protected fraction \(\rho\) and early horizon \(H\);
- the recent cooldown length \(R\) and small-pool fallback;
- the maximum explicit boost \(B\);
- freshness weight shape and saturation;
- artist/album spacing distances and relaxation order;
- how new imports and removed/re-added tracks enter a coverage epoch;
- when a permanently disliked track becomes excluded instead of repeatedly
  “owed” service.

## Decision-relevant conclusion

Use exact weighted sampling without replacement as the random ordering
primitive, not as the fairness mechanism. Preserve a coverage/debt state that
changes only on actual listening, then reserve a testable fraction of every
early prefix for that state. Keep favorite influence both multiplicatively
capped and lane-budgeted. Add simple diversity reranking after the fairness
selection, persist the queue, and compare the hybrid against uniform, bag,
recency-sort, and weights-only baselines.

The prototype's central question is therefore not “which weight formula is
best?” It is “how much deterministic coverage entitlement can be mixed with
weighted randomness before shuffle stops feeling surprising?”

## Primary sources

[1]: https://xlinux.nist.gov/dads/HTML/fisherYatesShuffle.html
[2]: https://developer.android.com/media/media3/exoplayer/playlists#shuffle_mode
[3]: https://developer.apple.com/documentation/gameplaykit/gkshuffleddistribution
[4]: https://utopia.duth.gr/~pefraimi/research/data/2007EncOfAlg.pdf
[5]: https://arxiv.org/abs/1903.06059
[6]: https://publications.csail.mit.edu/lcs/pubs/pdf/MIT-LCS-TR-667.pdf
[7]: https://docs.kernel.org/scheduler/sched-design-CFS.html
[8]: https://iqua.ece.toronto.edu/baochun/ece1771f/papers/deficitrr.pdf
[9]: https://www.cs.cmu.edu/~jgc/publication/The_Use_MMR_Diversity_Based_LTMIR_1998.pdf
[10]: https://arxiv.org/abs/1207.6083
[11]: https://doi.org/10.1023/A:1013689704352
[12]: https://www.cs.wustl.edu/~jain/papers/ftp/fairness.pdf
