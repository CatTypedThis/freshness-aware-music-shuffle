# Scoped automated validation: correctness and snapshot comparison

Status: approved by Kirill; ticket 18 resolved, 2026-11-30.
Version: `av/3-scoped`; manifest: `av-manifest/3`.

Kirill accepted the heard-return guardrail and the small-snapshot direction.
Kirill approved the exact scoped contract and stop limits when closing ticket18
on 2026-11-30. Approval record: [ticket18 closure](../.scratch/freshness-aware-shuffle/issues/18-plan-automated-validation.md).
Implementation/execution still requires a separate request; no validation result
is established by this planning approval.

## 1. Active scope and precedence

This profile supersedes the campaign scope, seed allocation, runner interfaces
and resource proposals in sections 2, 5, 6, 8 and 10 of
[the consolidated contract](automated-validation.md) where they conflict.
Keep its section 3 product/listening/routing semantics, section 4 definitions
for the five methods used here, section 9 correctness/portable fixtures and
section 11 ordinary-use counter/timing definitions. M1 is mandatory; snapshots
are exploratory engineering evidence. Neither passes the full 06 standard.

The 184-scenario/28,000-or-70,000-unit proposal, old 15-minute cost pilot,
30-setting screening, proxy build and full screen/holdout runner are deferred.
They are not required machinery for this scope. Historical av/2 JSON is in
`specs/archive/automated-validation-av2.*`; it carries no execution approval.
Retain every 06 gate and threshold for any later full-validation claim. No
complete quantitative or strongest-practical-baseline claim may follow here.
Future work in 10 needs a versioned, useful, costed scope before execution.

## 2. Decision value and milestones

| Work | Concrete risk/decision | Result and action |
| --- | --- | --- |
| M1 correctness/replay | Mobile must not inherit incorrect listening, routing, history or queues | Any failure blocks the M1 pass; repair and preserve its reproducer |
| M2 snapshot comparison | Does coverage suppress already-heard tracks too strongly, improve unheard yield, or approach predictable oldest-first order? | Report A/B tradeoffs; a failed guardrail or invariant requires a versioned repair or review of the less intrusive candidate before relying on that behavior |
| Deferred longitudinal checks | Repeated reshuffle/skip/partial/membership behavior may bury songs over time | Ordinary use and targeted fixtures can expose problems; a later controlled long-history scope is required before claiming tail bounds |

M1 first connects the real engine, simulated playback, persisted state and a
fresh-process independent replay, then covers all correctness requirements in
consolidated section 9. Zero applicable failures, complete declared fixtures and
isolation are required. Its machine-readable result distinguishes correctness
from quantitative and listening status, both `not_run`. M1 covers A/B/uniform
and shared listening/routing; weights-only/oldest-first own-rule checks precede
M2. M1 plus approved 12 and 19's other prerequisites can unblock Android.

M2 adds only snapshot fixture expansion, the five already-defined methods,
paired queue generation, metrics, compressed evidence and stop/resume/replay.
Start with a connected one-case run through archive, reload and report before
expanding the grid. This small check and all setup/analysis belong to the same
M2 resource allowance; do not run an extra 15-minute pilot or unbounded retries.
Required regression and M1 correctness checks are separate from that allowance.
No engineering-hours estimate is available. The current code lacks parts of the
approved listening/routing semantics and a snapshot runner; projection of queue
runtime is not an estimate of the implementation work.

## 3. Frozen snapshot grid

Use default hybrid recency, floors `10/30` and `25/70`, product full-authorized
claim closure, a single destination with direct listening only and unchanged
metadata. All Songs import is off as approved. Routing variants remain required
in M1, not an uncounted comparison expansion.

- Sizes: 2,429 and 10,000 tracks.
- States: mixed claims (floor(N/2) closed); near completion (25 open).
- Positive preference shares: 0%, 5%, 20%.
- Seeds: 200 paired queue seeds per snapshot.
- Methods: A, B, fresh uniform, weights-only, oldest-first diagnostic.

That is 12 frozen snapshots x 200 seed groups x 5 methods = **12,000 queues**.
No listening trajectory, cold case, extra horizon/density/recency setting,
best-of-several proxy or real-library import is hidden inside that count.
These are synthetic shape fixtures, not a validation of the actual library.

Deterministic fixture construction, version `av-snapshots/1`:

1. For zero-based i=0..N-1, use ID `t` plus i padded to five decimal digits,
   artist `a` plus floor(i/10), album `b` plus floor(i/5), and duration
   180+(i mod 121) seconds. These are the metadata construction rules recorded
   in `.scratch/freshness-aware-shuffle/estimates/18-existing-kernel-cost-20261130.json`.
   Record the builder and canonical metadata hashes. Preferences and history
   below intentionally differ from the timing fixture; v2 also differs from
   the measured v1 kernel. The old result is only a rough projection.
2. Fix observation time T=`2026-01-01T00:00:00Z`. Start with a direct-listening
   source event sequence: finish one full natural delivery for every sorted track
   between T-180 days and T-120 days (inclusive, evenly spaced completion times).
   The last qualification opens cycle 2. For the designated closed tracks, finish
   one further natural delivery per track between T-90 days and T-8 days, again
   evenly spaced. Each encounter starts its duration before its completion time;
   emit qualification at the actual threshold during delivery, not falsely at
   completion. Replay natural playback, logical clock gaps, event ordering and
   cycle transitions, not assignments to flags that cannot be replayed. Assert
   non-overlapping encounters and sufficient delivery time. At N=10000 the
   first-cycle completion spacing exceeds 518 seconds and the densest second
   pass exceeds 710 seconds, both above the maximum 300-second duration.
   For mixed claims choose the first floor(N/2) IDs of a deterministic hash
   permutation; near completion uses the same ordering and closes its first
   N-25 IDs. Preserve actual timestamps and qualification ordinals. All tracks
   have a previous listen; all closed claims are recency-cleared at T.
3. The ID permutation is sorted by SHA-256 of UTF-8
   `av-snapshots/1|claim|<N>|<track_id>`, with ID tie break. Preferences use an
   independent hash permutation with `preference` replacing `claim` and exclude
   the state name, so both states share the assignment. Set floor(p*N) positive
   IDs, alternating Favorite and Liked starting with Favorite, others Neutral.
   The 0/5/20% positive sets are nested. No Less Often efficacy claim is made.
4. Construct each N/state source sequence once, project via M1's checked reducer,
   clone it for preference assignments and method/seed runs. Record original
   events, metadata, clocks, preferences, projection hash and closed/open IDs
   once per shared content digest. State setup is O(N) actual synthetic events,
   not repeated per seed/method. Do not mutate it while generating queues.

The snapshot is deliberately favorable to observing cleared familiar returns;
it does not test performance while a large recent cohort is protected. Keep
that limitation visible rather than adding uncosted snapshot families.

## 4. Pairing, computation and honest conclusions

Use allocation version `av-snapshot-seeds/1`, with separate namespaces for
fixture assignment, per-snapshot seed groups, per-method draws and bootstrap.
A seed group fixes the exact snapshot and replication index for all five methods.
Derive deterministic method substreams and archive exact portable inputs under
consolidated section 9. Pair by snapshot/replication, not identical output or
assumed identical RNG consumption. Canonical inputs and immutable hashes let a
future method version reproduce a failure. Do not use these seeds as a later
untouched confirmatory holdout.

At horizons 30/70, record open-claim yield, longest-unheard yield, hard-recent
presence, cohort H opportunity, preferred-track representation, artist/album
adjacency and prefix overlap. Compute prefix overlap and rank variation across disjoint seed pairs
(0,1), (2,3), ..., (198,199) on the same snapshot. There are 100 independent
seed-pair observations for overlap/rank metrics: bootstrap those pairs jointly
across methods, never their individual members or 200 assumed independent pair
observations. Per-queue yield and guardrail inference instead resamples the
200 seed groups jointly across methods. Publish generation timings,
encoding/compression/save/reload timings, actual process-tree RSS and disk bytes
separately. Candidate hard-recency and feasible floor violations are failures;
do not impose candidate promises on uniform or oldest-first.

For accepted familiar-return guardrail, H is current-cycle closed-claim tracks
whose hard-recency protection cleared. C and W are H fractions in candidate and
matched weights-only prefixes. Compute per-seed margin C-((k-c)/k)*W using each
queue's feasible k,c. Here all cases have the full default feasible counts.
Report mean margin and a paired two-sided 95% percentile bootstrap interval
(10,000 resamples of seed groups, linear quantiles). Lower bound >=0 supports
this check for that snapshot; upper bound <0 fails it; otherwise inconclusive.
Apply the original structural-N/A and empirical-scarcity rules. Do not infer a
family-wide statistical pass from pointwise intervals or select a validated
winner. Report H by Neutral/Liked/Favorite and effective-listen-age bins
[7,30), [30,60), [60,120), [120,infinity) days, including empty groups. Recompute
cohort opportunity and margin for each stratum; these remain exploratory and
cannot prove a per-track return bound. Report track counts, nonzero-opportunity
seed counts and intervals rather than invent a minimum sample threshold; empty
or empirically uninformative groups are N/A only with structural proof, otherwise
inconclusive. A mean cannot establish no individual is buried.
No per-track return wait can be estimated from a frozen snapshot. Such waits,
recency-release waits and censored nonreturns remain required in subsequent
longitudinal evidence, not invented from queue positions.

Use consolidated section 7 definitions and existing 06 practical margins where
computable, labeled exploratory. Report all snapshots and methods, including
unfavorable and inconclusive results. Pairwise ordinal/rank comparisons are
not subjective surprise/enjoyment. This pilot does not prove 06's strict matched
preference lift, all-prefix artist gaps, actual long-run exposure, return waits,
p99/max bounds, comparative tail improvements or the timing p95 procedure.
Any raw queue timing quantiles here are descriptive, not the specified 06 pass.
No new default or parameter change is automatic. Retuning creates a new source/
configuration version. Future confirmatory work requires fresh untouched seeds.

## 5. One resource envelope and replayable evidence

Approved M2 stop limits: **60 aggregate wall minutes, one worker, 2 GiB process-
tree RSS, 2 GiB total run evidence; require 4 GiB free before starting.** All
M2 fixture setup, connected check, generation, encoding/compression, disk writes,
bootstrap and report work counts. Pauses between processes do not consume active
wall time; every active run/resume attempt does. Limits never reset on resume.
Count pending/temp files toward disk use; check before allocating another chunk.
A real monitor must validate memory readings; unavailable is not zero usage.
Stop if a required resource limit cannot be enforced. Stop safely with partial
results, not a smaller undeclared successful sample. Resume within remaining
allowance only; an increase needs a concrete scope/resource amendment.

Existing-v1 projection: 22 minutes generation plus 4 minutes JSON encoding,
about 670 MiB compressed queue records. Setup, new semantics, RNG tapes,
compression CPU, I/O, monitoring, bootstrap and reports are unmeasured. Full
uncompressed queue JSON would be about 16.3 GiB: compress bounded chunks while
writing, never stage all JSON before compression. No full completion promise.
The 2 GiB allowance applies to this development run, not phone storage.

Share immutable metadata/state/tapes by content digest. Retain full generated
orders and necessary replay inputs; per-position diagnostics may be compressed
and deduplicated, never silently omitted to fit the envelope. Keep all failures,
partial counts and stop reasons. Unit identity is manifest/source/snapshot/seed/
method. Hash-check chunks and atomically mark committed units; retries cannot
count twice. A fresh process must replay archived inputs without live stores.
Preserve the original immutable manifest plus execution source/spec hashes.
The source input index pins both this profile and the consolidated shared
semantics, fixture builder, metadata, source events and portable fixture hashes;
`spec_sha256` is the hash of a canonical sorted path/hash index for both active
specifications. `tree_sha256` identifies the complete effective source, including
uncommitted files, rather than the Git commit alone. Code, snapshot or manifest
changes require a new run identity.

## 6. Manifest, commands and handoff

`automated-validation.manifest.schema.json` and `automated-validation.example.json`
now describe this av/3 scope. The example remains a proposed preparation template: it points to the real
planning approval but leaves unknown source/input digests null. It cannot
authorize work merely by validating.
Proposed commands, to be implemented by ticket 10 from the repository root:

```powershell
python -m validation.runner validate --manifest specs/automated-validation.example.json
python -m validation.runner m1 --manifest specs/automated-validation.example.json --run-id av3-m1
python -m validation.runner snapshot --manifest specs/automated-validation.example.json --run-id av3-snapshot
python -m validation.runner resume --run validation/runs/av3-snapshot
python -m validation.runner replay --run validation/runs/av3-snapshot --unit mixed-n2429-p0-s0000-candidate_a
python -m validation.runner report --run validation/runs/av3-snapshot
```

Only `validate` is read-only. Other commands require the approved contract and a
separate implementation/execution request; manifest shape is not authorization.
The snapshot command additionally requires an actual passing M1 result for the
same semantic/source identity and the controls' own-rule checks. No screen,
holdout, proxy selection or full campaign commands are in the active interface.

Paths remain `validation/{runner,manifest,methods,listener,metrics,inference,
replay,store}.py`, tests under `validation/tests/`, fixtures under
`validation/fixtures/portable-v3/`, results beneath `validation/runs/<run-id>/`.
Runtime stores are isolated beneath each run's `synthetic/` directory. Resolve
paths and reject traversal, symlink/junction escapes, genuine data directories,
live endpoints and server startup, including aliases to `prototype/data`.
No real media inventory is needed for this synthetic scope. No runner exists
merely because this plan names it.

`m1.json` follows consolidated section 9. `snapshot.json` records source/spec/
manifest/fixture digests, machine and resource counters, per-cell complete and
missing seed counts, failure/stop evidence, pointwise exploratory intervals,
N/A witnesses and all unsupported claims. `quantitative_status` is always
`not_established`, `listening_status` is `not_run`, and `validated` is false.
An incomplete run remains incomplete even if finished cells look favorable.

10 implements/runs these milestones after separate request. 12 can compile the
phone contract using approved18, while 19 still waits for an actual passing M1.
21's approved exploration/1 indicator remains unchanged. 12 owns phone storage
and replay-retention tradeoffs before the mobile persistence/evidence build;
20/21 verify it, 26 handles later contribution. 22 owns later study decisions.
No phone storage decision or new Wayfinder ticket is needed to finish this plan.

## 7. Full-standard requirement-to-stage map

This table preserves the 06 requirements without presenting partial evidence as
completion. Consolidated section 7 retains the full computation definitions.

| 06 requirement | Current evidence and remaining stage |
| --- | --- |
| Zero queue/history/recency/replay/isolation failures | M1, applicable algorithms/rules; snapshot violations also fail their own checks |
| Feasible coverage floors and necessary fallback witnesses | M1 deterministic fixtures; M2 checks each candidate queue |
| p99/max satisfaction and burial waits, absolute bounds and 20% weights-only improvement | Deferred controlled longitudinal scope in 10; ordinary use may reveal counterexamples, not establish these gates |
| 30% early-repeat reduction versus uniform | Deferred applicable comparison in 10; these cleared snapshots have structural absence of hard-recent tracks and cannot demonstrate this advantage |
| Longest-unheard improvement at 30/70 | M2 exploratory matched-snapshot estimate; full confirmation remains deferred |
| Uniform-side overlap/rank variation margins | M2 exploratory disjoint-pair estimate; full confirmation remains deferred |
| Preference monotonic exposure, caps, protected floor | Caps/floor invariants in M1; representation by preference in M2; strict matched-track efficacy and longitudinal exposure deferred |
| Artist/album clustering no worse than uniform, gaps and relaxations | M1 necessity witnesses; M2 descriptive adjacency/run measures; full quantitative/diversity gate deferred |
| Jain exposure index, cycle completion, actual returns, skipped/partial/membership stress | Applicable transition correctness in M1; longitudinal measurements and bounded stress scope deferred in 10 |
| Generation-time p95 and memory/persistence/scan/identity measures | M1 persistence/identity fixtures; M2 descriptive time/RSS; formal 06 timing procedure and actual-library checks deferred, phone budgets in 12 and verification in 19/20 |
| Four full-suite controls, 30 settings, cold/mature/session/preference/robustness/actual-shape matrix, 60/40 untouched holdout | Deferred full scope in 10; no proxy build, holdout or original seed-minimum claim in the snapshot pilot |
| Paired intervals, practical margins, reproducible raw evidence, N/A/inconclusive | M2 pointwise exploratory intervals and raw evidence only; full inferential scope/minima remain deferred |
| Strongest practical baseline and validated-variant selection | Deferred until applicable quantitative evidence; snapshots do not choose the phone-study baseline or validated default |
| All real-listening protocol and experience thresholds | 22 plans after useful phone use, 27 builds, 28 approves launch, 23 collects, 24 analyzes, 25 decides |

Ticket 18's original proxy/calibration/30-setting/long-trajectory definitions are
retained in the consolidated document as deferred reference. They are not added
back to M2 through this table. Ordinary-use counter semantics and future phone
timing measurement remain in consolidated section 11 and do not require the full
campaign runner. 12/21 consume the approved exploration/1 overlay without new
feedback quotas. No feature or final-validation requirement is silently removed.
