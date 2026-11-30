# Automated experiments and evidence measures

Status: scoped contract approved by Kirill; ticket18 resolved, 2026-11-30.
Version: `av/3-scoped`. Updated: 2026-11-30. Owner: ticket 18.

**Active execution profile:** [correctness and snapshot comparison](automated-validation-snapshot.md).
Its scope, seed allocation, commands and limits supersede the older campaign
proposals in this document. The active schema/example are `av-manifest/3`.
Archived av/2 JSON under `specs/archive/` is historical, not an executable brief.
The product semantics and correctness contract below remain shared requirements.
No campaign, product implementation or test execution is authorized by this plan.
Ticket18 closed with Kirill's explicit approval on 2026-11-30. Earlier proposal/
review-status passages below preserve decision history; the approved scoped
profile controls the exact current scope and limits.

## 1. Scope, evidence and recommended route

Preserve all three gates and every threshold in [06](../.scratch/freshness-aware-shuffle/issues/06-define-validation-standard.md).
M1 proves applicable correctness and replay only. A passing M1 plus approved 12
can unblock 19 without the full campaign. Neither M1 nor ordinary-use feedback
validates the default. B is provisional; A is the conservative construction.
Formal phone study quantities and policy belong to 22, launch to 28.

Inputs inspected: [05](../.scratch/freshness-aware-shuffle/issues/05-define-shuffle-contract.md),
[07](../.scratch/freshness-aware-shuffle/issues/07-prototype-shuffle-behavior.md),
[01 research](../.scratch/freshness-aware-shuffle/research/01-existing-shuffle-approaches.md),
[02 research](../.scratch/freshness-aware-shuffle/research/02-shuffle-theory.md),
[04 audit](../.scratch/freshness-aware-shuffle/audits/04-real-library-audit.md),
[13](../.scratch/freshness-aware-shuffle/issues/13-define-observability-and-usage-event-contract.md),
[16](../.scratch/freshness-aware-shuffle/issues/16-complete-scored-session-validation-harness.md),
[17](../.scratch/freshness-aware-shuffle/issues/17-test-isolation-and-state-hygiene.md),
[CONTEXT](../CONTEXT.md), `prototype/app/{shuffle,listening,state,journal,clock,study_replay,study_protocol}.py`
and `prototype/test_harness.py`. Research reports inform the proxy, not claims
about a proprietary shipping algorithm. No new external service is required.
Use local free/open-source tools and existing hardware. No genuine data writes.

The delivery sequence is already settled: versioned correctness/replay first,
then Android can proceed while quantitative work remains separate. Do not ask
Kirill to choose that sequence again. The remaining review concerns the exact
experiment claim scope, practical-comparator eligibility and a measured resource
approval process. No source-inspection finding below is a passed runtime test.

## 2. Decision scope and review status

### Criteria and measured cost: decision history and evidence

**Approval status:** existing 05/06 rules and the recorded routing choices remain
settled. Kirill accepted the recommended heard-return guardrail on 2026-11-30.
The scoped snapshot route and resource limits were subsequently approved at
ticket18 closure. The guardrail
adds a criterion; it does not replace the existing 06 requirements.

| Decision | Required evidence and resulting action |
| --- | --- |
| Can the mobile core depend on the implementation? | Zero applicable queue/listening/routing/replay/isolation failures under deterministic fixtures. Repair failures before M1 can unblock 19. A timing result is not a correctness pass |
| Does protected coverage improve the main problem? | Keep 06's explicit waiting, early-repeat and longest-unheard margins on applicable controlled cases. If a candidate fails, retain a reproducible case and repair/review its rule rather than average the failure away |
| Does it preserve wanted returns? | Adopt a prospective noninferiority check for recency-cleared tracks with closed claims in the current cycle, alongside individual return waits, censored nonreturns and preference/age strata. Accepted computation below (2026-11-30) |
| Which existing candidate deserves the next provisional trial? | A/B versus existing uniform/weights-only on the same frozen inputs. Use coverage, return opportunity, preference balance, order variation and speed together. Results can recommend a less intrusive candidate or a versioned repair; they do not establish enjoyment or a final validated default |
| Is further comparison work worth doing? | Name an unresolved product action, estimate marginal run/storage and implementation effort, then approve that scoped work. No full campaign solely to explain/advertise the method |

**Accepted heard-return check (2026-11-30):** primary cohort H contains tracks whose claim is
closed in the current destination cycle and whose hard-recency protection has
cleared. Do not use the entire heard-ever cohort: nearly every mature-library
track could belong to it, concealing suppression of already-satisfied tracks.
On matched snapshots compute C and W as cohort fractions within the candidate
and weights-only prefixes. For each configuration's own feasible protection
horizon k with target c, let r=(k-c)/k. At default full-size horizons, r=20/30
and 45/70. Require the paired mean margin `C-r*W` to meet zero with the prescribed
paired interval excluding failure. This allows a cost bounded by the configured
coverage-slot share rather than inventing an unrelated percentage. Derive r
from each variant's feasible counts/horizons; do not reuse default fractions for
earlier/later/high-density settings. k=N, no eligible H, or structurally zero
opportunity are explicit N/A; empirical scarcity without structural proof is
inconclusive. Preserve preference/age breakdowns so an aggregate pass cannot
conceal a buried subgroup. Also retain per-track encounter/qualification return
waits, source recency-release times and censored nonreturns.

This is an **accepted empirical guardrail**, not a theorem, a per-track deadline,
or proof the resulting tradeoff feels good. The structural companion rule is
unconditional: satisfying a claim alone cannot remove a track from eligibility
or impose a whole-cycle lockout. If the guardrail fails, examine a less intrusive
candidate/coverage intervention or repair the prioritization rule. A new numeric
tail bound for wanted returns has not been approved and must not be fabricated.

**Measured cost evidence:** the isolated probe ran for 10.49 seconds on the
current i5-12400F host using synthetic in-memory libraries. It imported only
`shuffle`/`listening`, disabled bytecode writes and opened no server, actual
library, AppState, journal or genuine stores. Twenty size/history/method cells,
three generations each, measured current v1 kernels, not future v2. A/B took
about 55-65 ms at 2429 and 231-258 ms at 10000 tracks. Three repetitions are not
a stable p95 or timing confidence study. Current full decision JSON compressed
to roughly 22-24 KiB per queue at 2429, 88-95 KiB at 10000. The working-set
counter was unavailable; its initial zero values are marked unknown, not zero
RAM. Available G: space was about 210.6 GiB; the machine has 31.9 GiB RAM.

| Partial core-only projection, smaller 200-total-seed interpretation | Generated A/B queues | Generator compute at measured v1 wall medians | Compressed current queue records |
| --- | ---: | ---: | ---: |
| Default A/B only, all seeds | 170,016,000 | 2,842 single-worker hours | 3.98 decimal TB |
| Screen all 15 effective configs per A/B on 60%, confirm one finalist on 40% | 1,564,147,200 | about 26,100-26,200 hours | 36.62 decimal TB |
| All 15 effective configs per A/B run all seeds | 2,550,240,000 | 42,635 hours | 59.71 decimal TB |

The last row assumes every setting proceeds through holdout. It is a conditional
execution scenario, not unavoidable cost under Pareto screening. The 500-total-
seed draft multiplies those counts by 2.5. Mature arithmetic uses a new queue
at the warm-up/scoring boundary: ceil(3N/d)+ceil(12N/d), d=L or 5. Counts include
both 48-scenario core/shape families and remove duplicate full/source-only runs
in single-source worlds. They exclude controls, robustness, mature shared setup,
same-state/matched-preference probes, journal/state/RNG evidence, serialization,
compression CPU, disk I/O, resampling and implementation effort. These are partial
extrapolations using existing code/encoding, not measured full-run costs, future-
v2 lower bounds or calendar-time promises. Better software/encoding may reduce
them; omitted work may increase them. Both 28000/70000 logical-case proposals
need redesign before resource approval, rather than a blind choice of case count.

**Earlier snapshot proposal (exact active definition now in the scoped profile):** after M1 repairs, start with a bounded matched-
snapshot decision pilot using existing A/B, uniform, weights-only and oldest-
first reference. Use two purposeful mature states (mixed open/closed claims;
near cycle completion with only the second-floor target's count still open),
three already required preferred shares, two required sizes (2429/10000), and
200 paired queue seeds. This is 12000 queue generations, not 12000 long listening
histories. Old-kernel projection is about 22 minutes generation plus 4 minutes
JSON encoding, around 670 MiB compressed queue records. Setup, new routing,
random-input tapes, compression, disk writes and analysis remain unmeasured;
do not call it a measured 26-minute completed test. A proposed 60-minute/2-GiB
stop envelope would stop and report incomplete evidence if overhead exceeds it;
it is not yet approved and replaces neither the existing 15-minute cost-pilot
proposal nor any campaign limit without a scope decision.

This pilot can inform prefix opportunity, preference behavior, diversity and
generation cost. It cannot establish long-run p99/max waits, all 30 parameter
settings, subjective preference or 06 validation. Targeted long-history cases
remain necessary for burial/return faults and need their own count/cost proposal.
Alternatively optimize an exact simulator and reconstructible evidence storage
before a full campaign, if the still-unresolved product question warrants that
engineering effort. Do not implement the optimization or new runner here.

Cost inputs are in [the measured probe](../.scratch/freshness-aware-shuffle/estimates/18-existing-kernel-cost-20261130.json),
[phase-aware campaign projections](../.scratch/freshness-aware-shuffle/estimates/18-campaign-cost-projection-20261130.json)
and [the targeted-pilot projection](../.scratch/freshness-aware-shuffle/estimates/18-targeted-cost-projection-20261130.json).

### Snapshot direction and lightweight requirement: 2026-11-30

Kirill accepted starting with a small snapshot comparison, with longitudinal
ordinary-use evidence accumulating over time and possible future voluntary
tester contributions. This accepts the direction, not blanket execution or
every proposed count/resource limit. Reconcile one active pilot contract before
18 closes. Organic data supplements controlled checks; it does not silently
pass 06's tail/comparative gates or replace formal listening evidence.

Lightweight operation is a product requirement. Separate current algorithm
state (track/pool listening facts, coverage, preferences, active queue) from
optional historical replay/diagnostic archives. The large projected simulation
archives are not required on a user's device. Do not copy campaign evidence
retention into production as an algorithm dependency. Verify installed size,
normal-use data growth, memory and generation cost; numeric budgets are not yet
approved. Bring meaningful feature/resource conflicts to Kirill before settling
them. Historical routing reapplication must preserve its agreed semantics.

Known phone retention conflict, owned by 12 before the phone persistence/evidence
build (verification in 20/21; contribution-specific handling in 26): 13/26 currently specify a 250 MB soft budget
with no automatic deletion of unsent detail and continued recording past the
budget. That is not a storage bound for an offline solo user. The Windows
prototype also journals full queues and per-position diagnostics on each shuffle.
Neither policy establishes lightweight phone storage. 12 prepares a bounded-detail
proposal and checks its effect on historical reapplication and exact replay; do
not silently delete evidence, weaken history semantics or require uploading.
Kirill assigned these questions to the appropriate development stage; they do
not block 18's isolated simulation contract.

### Test-value check before campaign approval

Kirill approved mandatory deck removal on 2026-11-30 and requested earlier
selection of meaningful tests. The product objective takes precedence over
completing a research checklist. Greater complexity does not prove superiority;
that uncertainty also does not justify tests with no actionable consequence.
Before implementation of each substantial comparison group, record the concrete
failure risk or product decision, plausible results, action each would change,
existing evidence and projected marginal effort. Use the cost pilot for resource
facts; a test whose only benefit is explanatory/advertising material is not
mandatory work. Apply this check at planning entry, not after building the
whole campaign. This is a review of test groups, not paperwork for every seed.

| Retained work group | Concrete use of the result | Effort/approval boundary |
| --- | --- | --- |
| Contract/routing/replay/isolation | A violation yields a reproducible case and a fix before mobile depends on the shared core | Required M1 product-readiness work; no extra comparison family needed |
| Reshuffle/skip/partial/membership and listened-track return stress | Detect repeated burial, excessive suppression or broken recovery; fix the responsible rule and rerun that case | Retain targeted behavioral stress; do not require a deck result to detect failure |
| A/B versus existing uniform/weights-only | Determine whether protected coverage changes coverage/return behavior enough to prefer an existing option or propose a simpler rule; no automatic default change | Start with the decision and required precision, then justify scale using the pilot |
| Oldest-first diagnostic | Locate attainable freshness headroom and detect movement toward predictable ordering; use that evidence to reconsider intervention strength | Existing cheap reference, not an additional product mode or new study arm |
| Best-of-several proxy | Determine whether selection among complete random queues is a useful practical alternative worth porting or studying | Still part of 06's retained roster, but implementation/campaign commitment needs explicit decision-value review; an unpublished score is not automatically a stronger opponent |
| Thirty-setting/statistical campaign | Support an actual versioned parameter/default recommendation with uncertainty, not merely a favorable comparison statement | Remaining scope is proposed; approve only after identifying the decision and reviewing projected effort |
| Later genuine listening work | Resolve a specific experience/default uncertainty that computer measures cannot answer | Planned in 22 after usable phone experience; no study starts because this table exists |

Only mandatory deck evaluation has been cancelled. Retaining a row here does
not pre-approve its full experimental cost or assert its benefit is vital.
Before 18 closes, review the remaining campaign groups against this criterion;
where no action or meaningful uncertainty can be named, reduce or defer that
work through an explicit scope decision rather than simulate for completeness.

### Historical scope audit: seed-count interpretation (superseded starting scope)

The following audit explains the old design cost. Neither seed-count option is
a current user choice or active execution scope; both are deferred by the scoped
profile.

The 70,000-unit draft contains a consequential conservative expansion, not an
explicit original requirement: it applies 06's minimum 200 core/100 robustness
paired seeds to **holdout alone**, requiring 500/250 total after the 60/40 split.
06 names those minima per scenario but does not explicitly attach them to the
holdout subset. Applying them to total seeds instead gives 200/100 per scenario,
28,000 logical units (16,800 screening/11,200 holdout), with 80 core/40 robustness
holdout seeds per scenario. Distinct external tape groups would be 25,600.
The stronger draft has 2.5 times as many declared seed units; this is not a
measured runtime ratio or proof the extra evidence changes a product decision.

**Recommendation for Kirill's scope review:** use the original minima as total
starting counts, retain the 60/40 split, practical margins, paired confidence
requirements and honest inconclusive outcomes. Screening can expose inadequate
precision before holdout, prompting a preregistered size/budget amendment. After
holdout inspection, inadequate precision requires fresh untouched confirmatory
seeds under the existing versioning rule; no repeated peeking or lowering the
pass threshold. This reduces the unapproved up-front expansion but can require
another campaign if uncertainty remains. The alternative is retain the larger
holdout-minimum interpretation, paying for more initial replications without a
guarantee that intervals will be decisive. The active schema/example still
encode the larger **proposed** scope pending this decision. No counts have been
silently reduced, and no comparative claim or gate has been declared passed.

The D labels organize the proposal; they are not six questions Kirill must
answer. Carry settled requirements forward. Derive technical definitions from
those requirements and evidence, stating limitations for review. Ask only when
a consequential unresolved preference, scope or interpretation needs judgement.
The proxy feature menu discussed in chat was withdrawn: its selected
combinations were neither exhaustive nor established as the top candidates.

| Area | Status and reason |
| --- | --- |
| Listening/routing/overrides/history application | Product decisions recorded in section 3; technical definitions and conformance fixtures implement them without another preference vote |
| Deck evaluation | Removed from mandatory work by Kirill on 2026-11-30. No implementation, campaign or phone-study slot required |
| Proxy, numerical definitions and portability | Agent-recommended engineering contract with explicit approximation limits; no arbitrary scoring menu or PRNG choice required from Kirill |
| Campaign coverage | Proposed section 6 adds only the cross-pool routing worlds that introduce distinct behavior; claim scope and structural inapplicability need prospective review |
| Practical comparator | Deck removed. Weights-only/proxy shortlist and the remaining comparison effort must justify actionable product decisions before scope approval |
| Resources | Proposed bounded M2 cost pilot; M3 remains blocked until a measured campaign projection and resource allowance are approved. Unmeasured 40-hour/200-GiB draft withdrawn |
| Ordinary evidence and future study timing | Carry forward approved 11 overlay and descriptive counters. Timing measurement is technical work; masking policy stays with 22/28 after evidence |

### Evidence behind the proxy recommendation

The existing 06 roster specifically calls for a Spotify-style best-of-several
proxy. The original research distinguishes this from artist de-clumping and
preference-weighted methods. Rechecked on 2026-11-29,
[Spotify's primary engineering description](https://engineering.atspotify.com/2025/11/shuffle-making-random-feel-more-human)
describes generating random sequences, penalizing recent tracks more strongly
at earlier positions, and selecting the freshest sequence. It does not publish
the candidate count or exact scoring formula. This supports the recency-scored
mechanism in section 4; it does not establish that adding preferences and
diversity produces a stronger comparator. The broader recommendation in chat
is withdrawn. No user choice of scoring ingredients has been approved.

Keep exact count/curve choices visibly proposed engineering assumptions until
cost and sensitivity evidence support them. They do not become human questions
merely because the source omits them. A change to the proxy's experimental
purpose or a material resource expansion would need a reasoned scope decision.
Weights-only already provides a broader recency/preference/diversity control;
the final practical comparator is selected by the preregistered evidence rule,
not by calling an untested score strongest. All controls remain in the report,
including limitations that make them unsuitable product defaults.

Approval means accepting the explicit interpretations, not reporting any test
as passed. Deviations affecting semantics, method roster, inference, coverage or
budget return here for an amendment. Routine implementation details may proceed
within the approved interface. No new tickets are needed.

## 3. Shared semantic and mathematical definitions (D1)

### Listening-history routing: user clarification, 2026-11-30

This replaces the earlier interpretation of two independent controls for
partial-credit aggregation and a newly defined reduced penalty. Kirill clarified
the desired controls and All Songs default explicitly:

1. **Count listening from other playlists in All Songs:** the general default
   is off. Without an explicit playlist exception, All Songs shuffle weights/
   history are affected by its own meaningful exposures and qualifying listens, not by listening in a
   separate playlist. "Global song list" here means the All Songs shuffle
   destination, not the underlying record of all actual audio.
2. **Count qualifying imported listening as full listens:** a dependent option,
   available only when the first switch is on. Off by default: permitted imports
   use the existing partial-listen/meaningful-exposure treatment. On: a song that
   actually qualifies as listened in its source playlist can receive full-listen
   treatment in All Songs. The existing listened threshold still applies; this
   switch cannot promote a brief skip or unqualified encounter to a full listen.
3. **Per-playlist routing switches:** let the user choose whether listening in
   that playlist affects other playlists and/or the All Songs shuffle. Preserve
   these as directional source/destination choices, not an unconditional shared
   global history. Kirill approved **playlist-specific overrides** on 2026-11-30.
   A playlist initially uses the general setting. It can instead explicitly
   select no effect, partial treatment, or qualifying-full treatment. Evaluate
   an explicit exception before the general default for that route. A change
   to the general setting updates inheriting playlists only; explicit exceptions
   remain in force. Thus the general switch is a default, not a master gate.
   Show active exceptions clearly so switching the general default off does
   not misleadingly appear to disable all sharing. The same override principle
   applies to effects on other playlists, separately from effects on All Songs.

| General All Songs external-listen default | Dependent full-listen default | Effect of new eligible listening for an inheriting playlist |
| --- | --- | --- |
| Off (default) | Unavailable/inactive | No new listening-derived weight or coverage effect |
| On | Off (default after enabling imports) | Existing partial-exposure treatment, even when the source listen qualifies as full |
| On | On | Existing full-listen treatment when the source qualifies; otherwise existing partial treatment only if that encounter qualifies as meaningful exposure |

For explicit exceptions, Sleep can inherit the off default (no new All Songs
effect), Workout can select partial treatment and Favourites qualifying-full
treatment. Switching the general default on does not remove those exceptions;
Sleep follows the changed default unless it has an explicit no-effect exception.
Do not infer a user's preference state from a playlist's name.

Use 05's already settled meaningful-exposure treatment: half the soft recency
penalty, no hard early exclusion, and no claim satisfaction from the imported
partial signal alone. There is no newly adjustable "reduced penalty" to choose.
The distinction is how the destination uses a genuine source encounter, not
whether the delivered seconds or original source qualification are rewritten.
When the effective policy for that route does not permit full imports, imported
signals must not silently promote themselves
to full listens through an undocumented global partial-credit accumulator.
This is not authorization for the previously proposed independent cross-playlist
partial-credit toggle. Underlying source-cycle accumulation retains its existing
meaning; exact destination projection/reset rules must be made explicit.

Keep actual encounters, delivered seconds, source pool and real qualification in
the journal even when no other playlist imports them. Each shuffle destination
derives only the permitted history effects. In particular, ignored source events
must not advance All Songs' qualifying-listen recency clock or close its claims
through a hidden global counter. Elapsed real time still advances normally.
Never present a source full listen as factually incomplete just because All Songs
uses only its partial-priority effect. Distinguish the source observation from
the destination-applied effect in replay, exports and ordinary-use measures.

Do not infer source eligibility merely from current membership: listening via
the sleep playlist is not an All Songs-source encounter just because its file
also belongs to the library. Snapshot source and active policy at the encounter
and record generation's effective policy/version. Persist switches; changes
affect the next explicit Shuffle and do not reorder the active queue or erase
history.

**Historical application approved 2026-11-30:** changes apply only to future
listening by default, including subsequent listening in existing playlists.
Show an additional **Apply to saved listening history** checkbox when changing
the relevant sharing/counting settings. It is unchecked by default and applies
to that operation, not an always-on retrospective mode. If left unchecked,
existing applied effects remain as recorded and only subsequent source events
use the new policy. Disabling imports therefore stops new imported effects;
earlier imported effects are not removed unless the user elects historical
application. The existing playback facts and any old generated queue remain
unchanged in either case.

If checked, re-evaluate available saved encounters for the affected routes using
the chosen settings, including removing earlier imported influence if the new
policy disables it. Preserve direct destination listening and unrelated routes.
Record the selected policy, affected source/destination scope, saved-history
cutoff and outcome as a new auditable operation; never rewrite source events.
Use each encounter's original listening time, not the time the checkbox was
used, for recency. Repeated application must not double-count listening, and
missing historical source evidence cannot be invented. Make effects visible
only through a subsequent explicit Shuffle, preserving stable active queues.
For historical application, first verify original source observations under
their recorded listening/numeric policies. Reproject those unchanged facts for
the selected destinations in original event order, using the replacement route
only over the explicitly recorded saved-history range. Keep future-only policy
epochs outside that range. Build shadow destination state, verify its checksums,
then atomically publish it with the operation record. Interruption keeps the
previous complete projection; restart resumes or discards an unpublished build.
The listening/3 portable-v3/1 action contract names `history_scope.routes` as
source/destination pairs and `[start_seq, end_seq)` as saved source-fact action
ordinals, bounded by the current operation cutoff. An omitted scope selects only
effective old/new route changes over `[0, cutoff)`; explicit scope permits repeat
application of unchanged settings. Source facts retain encounter policy/epoch;
latest matching historical operations override only their selected route/range.
The Android execution contract section 1 specifies validation and persistence.
The av-manifest/3 schema accepts historical listening/2 and current listening/3
identities; M1 execution requires the declared version to match the current
engine. The current example declares listening/3.
Use original qualification timestamps and deduplicate by original source-event
ID plus destination, not by rebuild attempt. Never retroactively manufacture a
different genuine source qualification from the new destination policy.

Import only original source encounters, never an effect already imported into
another playlist, so bidirectional routes cannot circulate or multiply listens.
Destination cycle transitions follow the same chronological claim-close/reopen
rules below. Saved-history application can change derived current coverage, but
cannot rewrite source qualification facts or already-generated queue snapshots.

M1 must cover the three reachable switch states, source-specific routes, blocked
routes, mixed-pool partial listening, genuine short-track completion, no effect
from brief skips, source/destination qualification distinction, setting changes,
restart/replay and the sleep-playlist/All Songs example. Include history changes
with the checkbox left off/on, disabling previously enabled imports, repeated
history application, original-time recency, and unchanged active/old queues.
Include inherited defaults, explicit off/partial/full exceptions, changes to
the general default, reversion to inheritance, independently routed All Songs/
other-playlist effects, and no recursive or duplicated imports. Reconcile these routing
fixtures with 06's required full/source-only claim-closure comparisons; do not
drop that comparison or claim the original 30 settings cover all new controls.
The expanded quantitative scope and cost approval boundary are in sections 6/10.
Full user-adjustable weights remain deferred.

### Unified listening and destination projections

State includes stable track identity, genuine source encounter/qualification
records and explicit non-stacking preference. Each destination pool has its own
effective last-listen time/ordinal, meaningful-exposure time, qualifying counter,
membership revision, cycle ID, open/closed claims and source exposure credit.
The actual source qualification ordinal is a separate measurement clock; derived
imports never create extra actual listens. The source pool always receives its
own meaningful exposures and qualifications normally. Other destinations receive
none/partial/full effects only through the resolved route. No unconditional
global-recency state is read by a destination queue.
An immutable generation input includes these, logical UTC milliseconds, full
metadata, method/config versions and random tape. Queue output includes every
eligible ID once, per-position reasons and necessary fallback witnesses. Later
events may edit a queue explicitly; listening never reorders it. IDs and entry
IDs are distinct. Source membership changes take effect on next Shuffle.

**Settled listening rules carried forward from 05:** separate encounters shorter
than 30 seconds do not accumulate coverage credit. The earlier question asking
Kirill to choose this again is withdrawn. Code disagreement is a repair need,
not evidence that the product decision remains open.

**Listening/2 proposal:** countable delivery excludes seeking, pauses, buffering
and known mute. Delivery totals include brief encounters, but coverage credit
comes only from encounters reaching 30 seconds. At that boundary credit the
whole encounter once, then subsequent countable increments. Separate 20-second
encounters do not accumulate coverage credit. A 30-second exposure alone does
not close a claim unless the track's listened threshold is also reached.
For duration d >= 30, threshold is max(30,min(240,d/2)) seconds. Shorter tracks
qualify only at natural completion with delivered time covering duration within
1e-9 seconds, never after seeking to the end. Emit meaningful exposure only
while the track is not already listened in its source pool's cycle; a new repeat
still qualifies independently for that source's recency. One qualification per encounter;
credit for the next encounter starts at zero after qualification. A qualification
closes the applicable claim once, never creates another claim in that cycle.
Evaluate source accumulation once. Do not combine raw partial seconds from
different playlists through the withdrawn independent aggregation toggle.
Each original source meaningful exposure can produce at most one permitted
partial-priority effect per destination. A genuine source qualification can
produce either a partial-priority effect or a full destination effect according
to the route. Apply the stronger effect once, never both as duplicate listens.
Only a permitted full effect advances the destination's qualifying counter and
refreshes its hard-recency state. Partial imports never close claims or become
full through repeated imported effects. A naturally completed sub-30-second
source track is genuinely qualified: a partial-only route downgrades its effect
to the established partial-priority treatment, while its recorded source fact
remains a short-track qualification, not a fabricated 30-second exposure.
An interrupted/seek-to-end short track that did not qualify produces no such
effect. Outside-pool IDs remain outside that destination's current obligations.

The required **full/source-only experimental claim policy** applies after route
permission: full closes the source claim plus each containing destination claim
with an authorized full import; source-only closes only the source claim.
Route-disabled or partial-only destinations never receive claim closure under
either variant. Under source-only a permitted full import still updates that
destination's recency but leaves its claim open: label this an experimental
claim-policy contrast, not the product meaning of full imported treatment.
The product full-import behavior uses full authorized closure. In a fully shared
world, full has 06's original all-containing-pools meaning; in independent worlds
the two claim policies may be structurally equivalent. Preserve all 30 declared
settings, recording exact reuse rather than pretending equivalent runs differ.
Manual/replay encounters retain an explicit source pool and actual provenance;
they do not become generated algorithm-evidence encounters. Missing source
provenance is unsupported for automatic routing, never guessed from membership.

On closing/removing the last open claim of a nonempty pool, increment its cycle
immediately and reopen current members with zero credit after that event. Do not
apply the triggering event twice. Empty pools stay dormant; first insertion
starts their next cycle. Keep tombstones for removed members in the current
cycle: re-add restores closed status and retained destination history, or opens a claim if the
pool has rolled over while absent. New IDs open claims. Deletion cancels a claim,
not a successful satisfaction. No fractional claims or queue debt.

Let t_i be elapsed days and l_i other effective qualifying events in this
destination since its last effective full listen. Time always advances normally;
foreign events ignored by the route do not advance this qualifying counter.
Never-listened tracks have freshness age 1460 days and no recency penalty.
Hybrid release is **t_i >= 7 OR l_i >= 30**; hard recent is therefore
`t_i < 7 AND l_i < 30`. Other qualifying events include explicit repeats of
other IDs, not extra checkpoints for the same qualification. Hard protection is
positions 1-30 for all recency variants, independently of coverage horizons.
For calibrated soft decay define r_time=max(0,1-t_i/7),
r_count=max(0,1-l_i/30), r_hybrid=min(r_time,r_count).
Time-only uses r_time and its time-only hard guard; count-only uses r_count
and its count-only guard. Each releases at its 7-day or 30-listen anchor.

Full-listen soft multiplier at positions 31-70 is max(.05,1-.95*r).
Use that multiplier throughout flexible positions beyond 70 as well, so the
whole queue retains influence. An unqualified meaningful exposure uses half
the penalty, based on time/count since that exposure rather than a missing last
listen: max(.05,1-.475*r_exposure). Combine effects using the smaller multiplier,
not a stacking product. Hard exclusion derives only from full listens.

Age for time-only is min(730,t_i); for count-only min(730,7*l_i/30);
hybrid uses min(730,max(t_i,7*l_i/30)). Freshness base
`w_i=(1+.55*log1p(age/7))*(1.18 if claim_open else 1)`.
Never-listened uses age 1460 in that formula as the existing special case.
Flexible weight multiplies this by soft recency and preference m in
{less:.5, neutral:1, liked:1.5, favorite:2}. Coverage-lane weight omits m.
These are proposed fixed calibration formulas, not fitted curves. They use the
existing coefficients where possible and must get new fingerprints. The cap is
on the preference component before constraints, not a cap on realized rank lift.

Selection is an exponential race: draw one U in (0,1) per track/lane,
key=-ln(U)/weight; smallest key wins, ID ascending breaks exact ties.
Use the same base U for matched preference swaps. At each position consider
remaining hard-eligible tracks, then the chosen lane. Avoid an artist in the
last 3 positions and album in the last 5 if possible; relax album, then artist.
Unknown artist/album is missing, never one giant shared performer/release.
If hard eligibility cannot fill the first min(30,N), exhaust nonrecent tracks
first, then minimize r (least recent), breaking equal r by race key and ID.
Hard protection wins over coverage; coverage wins over diversity and preference.

Feasible prefix target for horizon h/count c is min(c,h,N,available_open(h)).
`available_open(h)` is the maximum open claims achievable in that prefix under
the hard guard and required least-recent fallback ordering, calculated by an
independent feasibility oracle over the input, not the generated queue.
For nested horizons check joint feasibility and retain earlier targets first.
Log candidate counts, binding constraints and the achievable maximum whenever
the requested floor is reduced. Diversity alone never reduces a floor. Report
raw requested, feasible and achieved counts, including small pools and zero claims.

## 4. Method registry, construction and controls (D1/D2)

All methods take the section 3 snapshot, seed/tape, and persistent method state,
return a stable order, next state and diagnostics. State commits only with the
queue/journal transaction. Every identity includes source-tree hash, schema,
listening, numeric, algorithm and configuration versions. v1 remains a separate
historical reader; the proposed methods below are `av1-*/v2`.

| Method | Exact order/state and applicable guarantees |
| --- | --- |
| Fresh uniform | Uniform Fisher-Yates over sorted IDs per Shuffle, no extra state. No hard-recency, coverage, preference or spacing promise |
| Oldest-first | Never-listened first, then ascending destination-effective last-listen UTC; preassigned random tie keys then ID. Diagnostic only; no candidate obligations |
| Weights-only | Section 3 flexible race with hard guard/diversity; no protected coverage positions. Weight includes open-claim factor to isolate the entitlement mechanism |
| Candidate A | Same lanes; choose flexible unless doing so makes either remaining feasible prefix target unattainable, then choose an open-claim track. No predetermined reserved slots |
| Candidate B | Uniformly reserve c1 slots among 1..h1 and c2-c1 among h1+1..h2, using feasible adjusted counts. Open claims can also win flexible positions. Apply the same feasibility guard as A when conflicts would make a floor unattainable. Both lanes continue freshness weighting through the entire queue |
| Best-of-several proxy | Generate K=32 independent full uniform permutations. Minimize S=sum over p=1..min(70,N) of ((71-p)/70)*r_hybrid(track_p). Earliest candidate index breaks equal scores. No reranking, preference, artist or album term; persist all candidate seeds/tapes, scores and winner. O(K*N+K*70) work; cap is 32 candidates, never time-dependent early stopping |

**Approved comparison-scope amendment, 2026-11-30:** mandatory persistent-deck
implementation/evaluation is removed. It is not a required synthetic control or
phone-study option. Its earlier definition/order discussion is historical, not
an outstanding implementation task. A future targeted diagnostic requires a
concrete product problem and an effort justification; informational/advertising
value alone is insufficient. The required comparison roster now has four
controls. All selected songs remain eligible in the product, and coverage must
not be implemented as a permanent lockout or effective burial of listened songs.

Kirill reaffirmed that burying listened songs recreates the original problem.
Evaluate both open-claim waiting and previously listened tracks' resurfacing.
For every qualification, record subsequent qualifying-event count and elapsed
time until the same ID is encountered and until it next qualifies, separately.
Also report residual return waits after its hard-recency protection clears,
whether by time or listening count. Keep skips distinct from lack of opportunity;
retain right-censored waits for tracks that never return during observation.
Report these distributions by preference and coverage status, with reached-prefix
opportunities as well as generated ranks. A full-pool permutation or good
open-claim tails alone cannot establish acceptable resurfacing. These are
required diagnostic measures; no new numerical pass threshold is approved by
this clarification. Any additional threshold needs prospective discussion.

For B with small pools, let H1=min(h1,N), H2=min(h2,N), and let c1/c2 be
jointly feasible adjusted targets. Reserve b1=max(c1,c2-(H2-H1)) uniform slots
in 1..H1 and c2-b1 in H1+1..H2. Empty ranges require zero draws. This reduces
to the ordinary two independent slot samples at full size; at N=30 it can place
25 reserved slots in the first 30 rather than reserving unreachable positions.

Proxy alternatives compared before selection: K=8 reduces compute fourfold
relative to 32 but searches fewer random orders; K=128 increases compute fourfold.
32 is a bounded middle setting, not an estimate of Spotify's unpublished K.
Time-only scoring misses listen-count recency; artist/preference terms would
test a broader hypothesis. Keep them out. No proxy tuning on holdout. A pilot
may measure costs but cannot select K on observed comparative outcomes.

Coverage configurations are exactly low `(8/30,20/70)`, default `(10/30,25/70)`,
high `(12/30,30/70)`, earlier `(10/25,25/60)`, later `(10/40,25/80)`.
Cartesian product with three recency models and full/source-only claims gives
30 settings **per construction**. Screen 60 A/B cells; A/B is a construction
comparison, not a 31st parameter setting. Pair A/B at each setting. Freeze all
formulas before screening. Controls run at the paired recency/cross-pool setting
where relevant, with shared output reuse when input state is identical. Keep
default-hybrid/full controls as additional named anchors.

## 5. Histories, listener policies and coupling

**Deferred campaign design:** retained as historical planning/reference, not an
active deliverable or runner requirement. The scoped profile controls the next
work. No full-validation criterion is waived by deferral.


Each seed creates one immutable external tape indexed by scenario, episode,
encounter and action, never by the ID that happens to play. It specifies durations,
skip uniforms, session breaks, reshuffles, membership/preference changes and
manual actions. Different queues necessarily produce different heard-track
histories. Pair starting snapshots and external policies/random inputs, not a
fictional identical heard sequence. Method RNG uses separate named streams.

Synthetic pool: IDs t00000 upwards; duration=180+(index mod 121) seconds;
artist=floor(index/10), album=floor(index/5). Preferred IDs are a seed-shuffled
5% or 20% (floor) of members, split equally Favorite/Liked (extra goes Liked).
Neutral otherwise. Separate preference probes use all four states.
Cold history has no listens. For a single-source scenario, mature history is produced once per seed using
three complete independent uniform permutations, fully listened for 3N
qualifying events, with 6 hours between sessions of 50 events. Session breaks
resume the permutation rather than discarding it. Store the result before
cloning to all methods: the last qualification has opened a fresh pool cycle,
so inherited initial claims have known opening ordinals and no pre-algorithm
waiting debt. This provides three complete cycles and thus meets the minimum
three coverage-cycle equivalents. At least
3N additional warm-up events per method precede mature scoring; retain warm-up
evidence. Cold scenarios score immediately from empty state with no warm-up.

For cross-pool scenarios, mature setup directly delivers three complete uniform
passes through **each** of P,Q,R, so none depends on imported listening to become
mature. Use the scenario's routing rules while deriving destination history.
At the synthetic evaluation boundary instantiate aligned fresh coverage cycles
for all evaluation pools with known zero waiting origins, preserving the mature
recency/source observations. This is an explicit synthetic initial condition,
not a reset of genuine history or a hidden cancellation during scoring. Retain
all setup inputs. Branch-specific warm-up is at least 3N actual source
qualifications in total; record per-pool exposure rather than claiming 3N per
pool. The measurement budget is 12N actual source qualifications after warm-up.

Core policies: target sessions of L=5,20,50,100 qualifying tracks; full listen
means deliver the entire track to natural completion (one qualification), with
15-second checkpoints and exact end remainder. Normal reshuffle at session
boundary; frequent reshuffle after every 5 qualifications within a session too.
Advance logical time by delivered duration and a 6-hour session break. Use
per-method qualification counts for stopping, common episode/action tape keys
for behavior. All methods measure 12N qualifying events after warm-up. Cap
attempts at 240N. There is no logical-day cap: six-hour breaks over 12N listens
can legitimately span years of simulated time, especially at L=5. Operational
CPU/storage limits still apply. Hitting the attempt cap leaves censored claims
and an inconclusive affected result. Never silently discard that seed.

Eleven robustness stresses (the first seven isolate one stress; the last four
exercise the same cross-pool trace under distinct approved routing policies):

1. Artist concentration: 80% one artist, remaining as synthetic base.
2. Album concentration: 80% one album, remaining as base.
3. Heavy skipping: skip with probability .8 after 10 seconds, otherwise full.
4. Repeated short sessions: L=5, shuffle after every qualification, 24-hour break.
5. Partial encounters: probability .4 at 20s, .4 at 40s, .2 full; stop at duration
   when shorter; natural end only on the full branch.
6. Membership: at 2N scored qualifications remove seeded 10%, at 4N re-add same
   IDs and add 10% new IDs, at 6N remove the new IDs. Original N sets event budget;
   instantaneous pool size is retained for per-claim threshold interpretation.
7. Buried history: oldest 10% (ID tie) never listened, remaining tracks listened
   in last day with 0..29 listens ago cycling; use this fixed adversarial snapshot
   after the usual maturity setup rather than an additional warm-up that erases it.
8. Cross-pool, independent: pool P=all, Q=first ceil(.6N), R=last ceil(.6N); rotate source
   P,Q,R each session, L=20, probability .1 manual/replay of last qualified ID.
   All foreign routes off, matching the app's independent default.
9. Cross-pool, partial: same trace; all foreign routes import partial treatment
   only. Source qualifications remain factual full listens, not duplicate imports.
10. Cross-pool, full: same trace; all foreign routes allow qualifying-full
    treatment, with meaningful-only source encounters still partial.
11. Cross-pool, explicit overrides: general foreign defaults off; Q->P partial,
    R->P full, Q->R explicit off, other routes inherit off. At scored 2N actual
    source qualifications enable partial general defaults for inheriting routes;
    at 4N set those defaults full, at 6N revert them off. Explicit exceptions
    survive every change. Changes use the approved future-only behavior. Saved-
    history application is covered separately by exact M1 fixtures, not guessed
    from this trajectory. No transitive import through an intermediate pool.

Route worlds are scenario factors, separate from the required two experimental
claim-closure settings. All 30 settings x A/B remain declared in every scenario.
In independent/partial worlds the two closure settings can be identical; archive
one execution only when the complete input/state/tape/output identity is proved
equal and reference it from both cells. Do not count it twice as independent
evidence. Single-source core/shape jobs have no foreign events, so no additional
routing-world copies are needed. The conclusion is not that every possible
directed routing graph has received a quantitative test: correctness covers the
policy branches; quantitative claims name these four representative worlds.

Robustness uses 5% preferred except paired 0/5/20 preference probes. Other
stresses use L=20 and normal reshuffles unless specified. Add deterministic M1
fixtures for overlapping-pool rollover, zero/one member, no claims, all recent,
seek/pause/buffer/mute, short tracks and explicit duplicates; these fixtures do
not substitute for seeded robustness coverage. Exogenous preference changes use
seeded matched IDs every 2N events, rotating states only in the preference probe.

## 6. Matrix, screening and protected holdout (D3)

**Deferred campaign design:** retained as historical planning/reference, not an
active deliverable or runner requirement. The scoped profile controls the next
work. No full-validation criterion is waived by deferral.


| Family | Scenario count | Total seeds/scenario | Screening | Holdout |
| --- | ---: | ---: | ---: | ---: |
| Synthetic core N=2429: 2 histories x 4 L x 2 shuffle frequencies x 3 preferred shares | 48 | 500 | 300 | 200 |
| Audited Windows metadata: same core factors | 48 | 500 | 300 | 200 |
| Robustness: N=30,100,2000,10000 x 2 histories x 11 stresses | 88 | 250 | 150 | 100 |

Thus 96 core/shape scenarios have 48,000 paired seed units (28,800/19,200),
robustness 22,000 (13,200/8,800). Total 70,000 (42,000/28,000) across 184 scenarios;
the routing expansion adds 6,000 paired units to the earlier 64,000-unit draft.
Minima are met
on **holdout alone**, not just total. A method/setting is another arm of the
same paired seed unit, not an independent seed. Cross construction/settings
produce many more executions. No claim that this fits the budget without pilot.

Requiring 200 core/100 robustness seeds on holdout alone is a conservative
design choice, stronger than reading 06's minima as total seeds. It avoids
reducing confirmatory evidence after a 60/40 split. This count and expanded
scope require prospective approval; they are not silently approved resources.

The 2,429-track fixture must be a read-only fresh scan pinned by snapshot hash,
including missing tags, durations and format counts from 04. If raw historical
audit JSON is unavailable, reproduce and reconcile it; unexplained differences
block the real-shape row. A changed library is a separate version, not silently
renamed 2,429. Phone shape is currently unknown. Add a distinct versioned row
with the same 48-factor/500-seed design once 19 supplies its read-only inventory;
do not substitute Windows metadata or let unknown phone shape block M1.

Seed allocation: `av-seeds/1`, ordered scenario IDs and ordinal seed indices,
screen first 60%, holdout last 40%, never chosen by outcome. Hash domain-separated
UTF-8 fields using SHA-256 with each field preceded by its unsigned 32-bit
big-endian byte length; full digest is the stream root. Allocation fields in
order: allocation version, manifest root string, phase, scenario ID, decimal
seed index. Child streams append purpose, method ID (omit for external policy),
cell ID (omit for external policy), episode index, encounter index and draw
index as separate fields. Indices are zero-based ASCII decimal without leading
zeroes, except zero itself.

For exogenous setup/action tapes, substitute `pair_group_id` for the scenario-ID
field. A single-source or non-cross-pool scenario uses its own ID as the group.
The four cross-pool worlds use a common `cross_pool_shared` stress token with
the same pool-size/history coordinates and seed index. Thus external behavior
and setup inputs are paired across worlds; policy effects and heard histories
can still diverge. Full scenario IDs remain in output/unit identities and method
configuration. There are 70,000 logical scenario-seed units but 64,000 distinct
external tape groups (38,400 screen/25,600 holdout); the additional 6,000 worlds
are not extra independent replications. Within-world paired seed bootstrap
remains valid. Any cross-world contrast jointly resamples linked pair-group/
seed clusters, retaining all four worlds rather than sampling them independently.

Store all allocations before running any comparative job. Freeze manifest,
code identity, metric formulas and selection rule with checksums. Holdout seed
files and results live in a separate directory; screen command refuses them.
Unlock requires a finalized screening report, frozen finalist IDs and hashes.
File permissions and process separation reduce accidental access, not malicious
peek resistance. Any access before freeze invalidates that holdout version.

Screen all 60 cells plus controls. Reject any observed applicable invariant
failure; do not reject merely on an inconclusive comparative screen. Use equal
scenario weights, with lower wait-p99, wait-max, repeat rate, overlap and higher
yield30, yield70, rank variability as Pareto dimensions, all normalized by N
where applicable. Cell X dominates Y only if no worse on every defined dimension
and strictly better on at least one; undefined dimensions cannot prove dominance.
Retain all nondominated cells. Default A/B anchors remain screening diagnostics
if dominated; they advance only if Pareto-efficient. No arbitrary finalist cap.
Select the confirmatory/product candidate only from nondominated cells with
**full authorized claim closure** and every approved product routing invariant.
The source-only claim-policy cells remain required experimental contrasts and
can be Pareto finalists, but cannot be relabelled as product full-import behavior
or silently ported as the default. If no product-conforming cell survives, record
no eligible product candidate and return to planning; do not rescue a dominated
cell or change its semantics under the same identity.
Select one eligible confirmatory candidate **before holdout** by lowest
mean p99/N, then max/N, then highest mean yield30/70, then B default hybrid/full,
then lexicographic cell ID. Freeze its identity; other finalists' holdout results
are exploratory and cannot rescue a failed confirmatory candidate without fresh
holdout. Report all screened cells and A/B paired differences.

If intervals remain too wide, do not peek-and-extend the same confirmatory run.
Propose a new manifest with fresh untouched holdout seeds and fixed increased
sample size, preserving the prior inconclusive report. This implements 06's
increase-count requirement without optional stopping disguised as confirmation.

## 7. Metric definitions and complete 06 traceability (D4)

All generated-prefix measures are computed for every k=1..N, separately from
actual reached-prefix / encounter measures. Primary comparisons use k=30/70,
clipped to N and explicitly annotated; small-pool values do not pretend to be
70 positions. Raw per-seed distributions and pooled descriptive distributions
are both retained; inferential units remain seeds. Normal core has no manual
entries. Robust/manual entries are separately labelled and excluded from automatic
repeat violations. Comparisons use the same scenario and paired seed IDs.

| 06 measure / rule | Computation, units and applicability |
| --- | --- |
| Invariant/replay/uniqueness/stability/history | Count each failed applicable assertion with minimal case: permutation set equality; exact unchanged generated remainder except logged edits; snapshot history hashes before/after generation; replay equality of queue, claim state and event transitions. Required count is zero, not a mean rate |
| Floors, hard guard, relaxations | For each queue check section 3 oracle targets at both horizons; 100% feasible satisfaction. Each hard/floor fallback includes candidates and necessity witness. No claims that plain uniform/proxy promise these. Candidate failures are failures even if every control also fails |
| Every-prefix open yield | Y_open(k)=number of IDs with open input claim in q[1:k]/k. Freeze input claim flags for this queue; never recompute using post-playback state |
| Longest-unheard cohort/yield | On the shared input snapshot sort by never-listened then oldest last-listen. Select at least ceil(.2N), including every track tied in listening-age status at the cutoff; never create an arbitrary favored subgroup from identical histories using IDs. Thus cold-start all-never-listened cohorts contain the whole pool. Y_old(k)=cohort IDs in prefix/k. For same-state generation probes cohort is identical for all methods; longitudinal analyses use each branch's snapshot and label that difference |
| Recent repeat through 70 | On same-state probes, R70=sum I(track in prefix is hard recent by **hybrid reference** t<7 AND l<30)/min(70,N). Freeze this reference across variants. Also report encounters starting inside that window and violations of each method's promised guard separately. Required 30% reduction: C <= .70*U. Only a structural witness makes U=0 inapplicable; an empirical zero without that witness is inconclusive |
| Half available freshness | At k=30,70 require C-U >= .5*(O-U) for Y_old, using same-state probes. Structurally absent headroom is inapplicable; a nonpositive estimated O-U without a structural explanation is inconclusive, not permission to discard a difficult comparison. Evaluate both horizons, not an averaged compensating score |
| Satisfaction wait | For each primary-cohort pool claim, including claims open at scoring start: other global qualifying events until closure, excluding the closing qualification. Same event order handles simultaneous cross-pool closures. Keep origin N, current N and pool ID. Per seed empirical nearest-rank median/p95/p99/max over fully observed claims; also censored lower bounds and survivor curve. Removed members are competing cancellations, not satisfactions |
| Tail bounds and weights-only margin | For each controlled full-listen fixed-pool scenario, pool complete primary-cohort waits over its seeds: nearest-rank p99<=2.5N and observed campaign maximum<=3N. Both pooled p99 and the observed maximum require C<=.8*W plus a paired seed-cluster interval excluding failure. Recompute each pooled statistic/max in every resample. Per-seed quantiles/maxima and their means are descriptive, never a substitute for the campaign maximum. Censoring rules still apply; an empirical W=0 without structural no-headroom proof is inconclusive |
| Censored claims | Record right censor time for every still-open claim. Primary tail cohort includes all claims open at scoring start plus those opened during first 3N scored qualifications, followed through all 12N. Retain opening ordinals from setup/warm-up and include the full wait, not just the scored residual. If a historical claim's opening age is unknown, retain its residual lower bound and prohibit a tail pass unless the bound is established independently. Require this cohort completely observed for a p99/max pass; otherwise inconclusive unless a lower bound already fails. Never estimate max from completed claims alone. Keep later claims descriptively. Membership-cancellation scenarios report separate distributions and cannot claim fixed-N bounds |
| Queue burial | Count regenerated queues during an open claim in which its ID lies beyond that queue's actually reached generated prefix (zero if reached, even if skipped); stop at closure/cancellation. Median/p95/p99/max in queues. Include censor lower bounds; this is not queue debt fed into selection |
| Coverage completion | Per cycle record global qualification counts at 50/90/95/100% satisfied current obligations, elapsed seconds and cancelled/imported membership. Fixed-pool completion rate=completed cycles/started cycles, censored cycles separate. Do not count deletion as listening |
| Repeated-prefix overlap | Two independently generated queues on the **same frozen history**: overlap_k=intersection(top-k sets)/k at 30/70; longitudinal adjacent queues separately. Compare C <= (U+O)/2 at each horizon. Structural no-separation is inapplicable; measured O<=U without that witness is inconclusive |
| Cross-seed rank variability | For fixed snapshot probe, two independent queue tapes per seed; V=mean_i(abs(rank1_i-rank2_i))/(N-1), N>1. Compare C >= (U+O)/2 when U>O. Also publish per-track rank SD across seeds (descriptive). N=1 or a structural proof of no diagnostic distinction is inapplicable; empirical U<=O alone is inconclusive |
| Matched preferences | Clone the same frozen snapshot/tape and rotate each sampled track through less/neutral/liked/favorite, other tracks neutral. Rank lift=rank_neutral-rank_state; exposure=I(rank<=k) and, longitudinally, countable seconds divided by eligible encounter opportunities. Require strict paired mean exposure Favorite>Liked>Neutral>Less at 30/70 on neutral non-protected probes. Report protected probes and all four longitudinal exposures too; no-headroom probes are inapplicable, not strict passes |
| Caps / displacement | Inspect multiplier factors exactly .5/1/1.5/2. Protected coverage lane omits preference; check feasible floors unchanged on every paired swap. Report identity changes in protected prefix separately, not as an impossible promise that chosen IDs never change |
| Artist / album clustering | Same-artist adjacent pairs / pairs with both artists known; artist-gap is positions between consecutive known occurrences. Album maximal run length distribution and fraction of known adjacent album pairs equal. Unknown metadata excluded with denominators/missingness reported. No-worse-than-uniform: adjacent artist rate, album adjacent rate and p95 album run each C<=U; report gaps descriptively. All-one-artist/album fixtures are necessary exceptions with no headroom, not passes |
| Normalized exposure / Jain | For each eligible track integrate target share over membership time: target_i=sum over qualifications while eligible m_i/sum(m_eligible). x_i=actual qualifying count_i/target_i. J=(sum x)^2/(n*sum x^2); undefined if no exposure/target. Also publish seconds and all-neutral targets as sensitivity. Constraints may prevent exact weight shares; J is descriptive, always paired with tails, never a validation substitute |
| Time / memory / persistence / scan | Warm 10 generations then 100 measured full generations per method per reference snapshot, fixed process/thread count, three process launches; retain raw timings. p95 nearest-rank over 300 calls must be <250ms at 2429, <2000ms at 10000 for candidate and eligible practical baseline. Timer covers snapshot copy, entire generation and diagnostics; report transactional save/reload and scan separately. Peak process RSS and byte storage reported, no invented memory pass threshold. Scanner parse/identity failures retained, unchanged file identities required across restart; unsupported media explicit |

Same-state probes: store snapshots at scored qualifications 0,N,2N,...,11N
of a separate uniform reference trajectory for each seed; run each method with
cloned corresponding persistent state. Rebuild destination views from the same
recorded source tape under each declared routing policy before cloning; never
splice views from an unrelated heard history. Cohort and
history inputs are identical across methods. Probes never mutate trajectory
state. All early-repeat, freshness and order-midpoint claims use these probes,
averaged equally within seed. Actual longitudinal measures remain secondary for
those claims and primary for waiting/completion. Preference matched probes
sample min(100,N) IDs by seed permutation from each snapshot, including separately
protected and nonprotected groups. If no eligible group exists, mark the result.

Inference: for each scenario and primary metric retain a vector of per-seed
paired statistics. Resample seed indices with replacement jointly across all
methods, 10,000 times, recomputing the specified paired margin each time; never sample
individual tracks/claims as independent replications. Report a two-sided 95%
percentile interval (sorted bootstrap margins, linear-interpolated 2.5/97.5
percentiles with index (B-1)*p). For mean prefix/exposure measures recompute the
mean paired margin. For tail p99/max, carry every complete primary-cohort claim
with its resampled seed, pool those claims, then recompute p99 and the maximum
for each method before forming the paired margin. This retains the observed
maximum-wait requirement rather than substituting a mean of maxima. Seed-level
inference does not require using the mean as every metric's estimator.
Bootstrap uses a separate recorded random tape.
This is a proposal using the paired percentile procedure described in the
[SciPy primary documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html),
not a requirement to add SciPy to playback. Boundary/skew sensitivity and the
limited interpretation of resampled maxima must be disclosed.

Orient every margin so positive means passing: `.7U-C`, `C-U-.5(O-U)`,
`.8W-C`, `(U+O)/2-C` for overlap, `C-(U+O)/2` for rank variation,
`U-C` for clustering, and adjacent exposure differences. Point estimate must
meet the practical threshold and CI lower endpoint must be >0 (exclude failure).
Equality with CI touching zero is inconclusive. Absolute tail bounds use the
scenario's pooled p99 and observed campaign maximum, with worst-seed diagnostics
reported too; bootstrap cannot certify an unseen population maximum. The claim is an observed
finite campaign bound. All required scenarios/metrics must pass; no averaging
across scenarios to hide failures and no multiple-comparison fishing for a
different candidate. Publish unadjusted per-comparison intervals, label them as
such; conjunctive success for the one frozen candidate is required.

Outcome vocabulary: fail for observed applicable rule/margin failure; pass for
required observed margin and CI; inapplicable for structural no headroom;
inconclusive for insufficient precision/censoring; unsupported for missing input
or unknown version. Gate aggregation is fail if any required failure, pass only
if all required applicable checks pass **and** no required evidence is absent.
Inapplicable/inconclusive/unsupported never count as passed checks.

**Applicability correction for review:** freeze input-based predicates before
screening. At k=N a full-pool permutation always has identical membership, so
prefix yield, overlap and recent-repeat membership comparisons are structurally
inapplicable. This affects N=30 at both clipped 30/70 prefixes. With no recent
history, recent-repeat reduction at that snapshot likewise has no attainable
headroom. All-tied longest-unheard cohorts cannot demonstrate an ordering-based
yield advantage. These are mathematical limits, not failed or passed advantages.
Retain every such result as inapplicable with its witness; contract integrity,
queue stability and necessary-fallback checks still apply. Evaluate each
comparative claim on its preregistered applicable inputs/scenarios, showing the
scope explicitly. Do not exclude a whole cold trajectory just because its
initial snapshot has no history: later probes may become applicable. Observed
poor performance or wide intervals cannot make an input inapplicable. If a
required claim has no applicable evidence anywhere, the gate is not established.
This replaces the draft's impossible requirement that structurally inapplicable
comparisons must nevertheless establish improvement; it does not lower any 06
margin on comparisons where improvement is possible. Review this interpretation
with the full claim-scope table before final approval.

| Claim family | Preregistered applicability and conclusion scope |
| --- | --- |
| Applicable correctness/replay/queue invariants | Every declared scenario and routing fixture, including cold/small pools; controls only owe their own promises |
| Candidate feasible floors and hard-recency rules | Every A/B queue; necessary relaxations require an oracle witness, not statistical exemption |
| Early-repeat reduction | Same-state probes with k<N and a structurally nonzero recent cohort. History-free probes or k=N are N/A; a finite observed U=0 without structural proof is inconclusive |
| Long-unheard yield margin | k<N and a longest-unheard cohort distinct from the full pool, with genuinely different ages and positive diagnostic headroom. Entire-pool/all-tied cohorts are N/A |
| Prefix overlap midpoint | k<N with distinct uniform/oldest ordering possibilities. At k=N intersection is always N, so N/A. A poor measured separation alone is inconclusive, not an exemption |
| Rank-variation midpoint | N>1 with age/history allowing oldest-first to differ from uniform; all-tied starting history is structurally N/A for this diagnostic distinction |
| Waiting-tail absolute bounds and 20% improvement | Controlled full-listen, fixed-pool core/shape trajectories. Initial and follow-up claims, censoring and worst-case bounds remain required. Cross-pool/membership runs report tails and violations without pretending their changing exposure budgets prove a fixed-pool bound |
| Matched preference exposure | Flexible, hard-eligible probes with k<N; protected probes and full-pool exposure have no strict preference-lift headroom and are reported separately |
| Artist/album clustering | Known-metadata pairs with arrangement freedom. Structurally fixed single-artist/album cases remain necessary-exception diagnostics. Missing metadata is unsupported evidence, not zero clustering |
| Cross-pool claim-policy comparison | Authorized-full and mixed routing worlds carry the full/source-only contrast; none/partial-only worlds can prove isolation/equivalence but cannot demonstrate an advantage from forbidden closure |
| Routing-option claims | Exact branch/replay fixtures for every control state; quantitative claims restricted to independent/partial/full/mixed worlds in section 5. Do not advertise every graph or historical-rebuild trajectory as quantitatively validated |

Publish the applicable probe/seed counts for each claim and scenario. Required
comparisons must retain paired seed minima after applicability; if a scenario
has applicable inputs but too few paired evaluable seeds, its claim remains
inconclusive. No scenario selection after holdout. Inapplicable counts remain
visible alongside passed/failed counts rather than increasing a pass percentage.

## 8. Strongest practical baseline (D4)

**Deferred campaign design:** retained as historical planning/reference, not an
active deliverable or runner requirement. The scoped profile controls the next
work. No full-validation criterion is waived by deferral.


**Approved scope amendment, 2026-11-30:** remove mandatory deck evaluation and
its phone-study eligibility. Retain the four-control suite amended in 06.
This closes the deck-role decision; it does not approve the remaining campaign.
The remaining practical comparison must inform a product/default decision,
not exist merely to explain or advertise the algorithm.

Proposed practical shortlist is weights-only and the fixed proxy. Fresh uniform
already has a separate study role; oldest-first is diagnostic. Freeze
candidate-independent settings: hybrid/full weights-only, K=32 proxy under the
same routing policy as the candidate. Must have zero own applicable correctness/replay
failures, full-pool unique visibility, offline operation, complete required
evidence and pass the section 7 generation budget on the recorded machine.
Do not demand candidate-specific floors, preference boosts or hard guards from
controls that never promise them. Report their absent features as tradeoffs.

Rank eligible controls on screening alone using equal-weight core/shape
scenarios: lowest mean p99 wait/N; within 5% choose lowest max/N; within 5%
choose highest mean yield30/70; within .01 absolute choose lowest repeat70;
within .01 choose lower p95 generation time; exact ties weights-only, proxy.
The 5% tail tie boundary reuses 06's practical tail-tie convention rather than
tuning a new tradeoff after results. The .01 yield/repeat ties are declared
engineering margins, not an empirically established preference threshold.
Near-tie comparisons are against the best value at each tier, preventing
nontransitive pairwise tie chains. Censored/missing primary metrics make that
baseline ineligible; do not choose it on incomplete completed-claim tails.

Freeze selected comparator before opening holdout. Holdout confirms eligibility
and reports its performance; failure means no confirmed comparator, not silently
selecting the runner-up. No qualifier means defer formal study to 22/28 with the
failure report. If implementation or selection ever produces an arm identical
to uniform or the chosen candidate, disclose duplication and require 22 to
approve a revised study design; never invent another arm automatically. The
Windows v1 hardcoded weights-only study does not select the phone baseline.

## 9. M1 audit, portability and review boundary (D1/D5)

Baseline inspected at HEAD `ef14c0540369f618e8118e05b82a05775d99ee7b`, branch main,
with extensive dirty/untracked ticket 15-17 and planning work. Audit describes
the working tree inspected on 2026-11-29, not pristine HEAD. Ticket 10 must pin
hashes of **all** input source files, including untracked completed files.

| Finding | Evidence | Required disposition in 10 before M1 passes |
| --- | --- | --- |
| Hard guard uses OR of unreleased conditions | `listening.is_hard_recent` | Proposed v2 AND for hybrid, exact day/listen boundary fixtures; preserve v1 reader |
| Brief exposures add cycle credit immediately | `listening.apply_checkpoint` increments accumulated exposure before encounter reaches 30s | Versioned pending encounter credit; 20s+20s does not qualify; 40s+40s can qualify a 160s track |
| Meaningful event emits on listened tracks | Same function lacks not-listened condition; acknowledged by 16 | Version meaningful semantics, keep raw historical counts; distinguish exposure and repeat qualification |
| Global claim bit, no pool-cycle map/rollover | `TrackListeningState`, `LibraryListening`, `state.create_pool` | Add pool claim state, full/source tests, rollover and tombstones; no global-bit mobile port |
| Soft recency and age do not use both anchors | `_freshness_weight`, `soft_recency_penalty` | Fixed section 3 formulas and new fingerprint; prove exposure-only recency works without a previous full listen |
| Small-pool/floor and diversity fallbacks lack necessity proof | `generate_queue.pick_from`, fixed `PREFIX_FLOORS`, final boolean | Independent oracle checks targets, least-recent fallback and album-before-artist relaxation. A final boolean alone cannot certify correctness |
| Python RNG, configuration fingerprint omits important semantics | `_gumbel_noise`, `_reserved_positions`, `config_fingerprint` | Portable tape and full source/config identities; new algorithms never reuse v1 identity |
| State and listening still call system clocks directly | `state._reanchor_monotonic_clocks`, `shuffle`, `listening._mark_listened`; separate `clock.py` exists | Inject logical clock for reproducible experiments; preserve elapsed-time meaning on real restart. Save/reload twice with nonzero clock origin |
| Short natural-end path trusts completion flag | `listening.end_encounter` | Seek-to-end/partial short track must not qualify as complete under v2 |

These are source-inspection findings, not claims that this turn ran regression
tests or proved every suspected failure. Ticket 10 supplies minimal reproductions,
fixes within approved D1, and independent review for the shared mobile/replay
contract. A proposed change to a settled rule returns to planning; do not
conceal the mismatch or ask again about already approved behavior.
Historical events/numeric policies are immutable. Unknown required versions are
unsupported. No genuine-store migration is authorized by this spec.

M1 connected slice: real engine + isolated journal/listener -> generate B/default
queue -> deliver countable audio simulation including one partial -> persist ->
fresh-process independent reducer -> identical queue, state and transitions.
Then cover A/B/uniform with default and variant fixtures, all section 3 invariants,
preferences, explicit duplicate edits, unreached tracks,
membership/cross-pool, clocks, interruption final intervals, seeks and recovery.
An independent reducer must not simply call the production transition function.
Proxy implementation and retained controls' own-rule/replay tests belong to M2; M1's
scope field lists A/B/uniform plus shared listening/routing only. Passing M1
does not claim those additional methods or the whole quantitative registry pass.

Portable artifacts under `validation/fixtures/portable-v2/`: JSON snapshot,
ordered actions, numeric policy, random tape, expected full queue, per-action
state and transitions, file SHA-256 manifest. Random tape records exact Fisher-
Yates integer choices/reserved sets and per-track/lane race keys as binary64 hex
strings, plus upstream uniforms for audit. Native fixture mode consumes recorded
keys, avoiding cross-language log/PRNG variation; this proves semantics for fixed
draws, not seed-only equivalence of a future native RNG. Canonical UTF-8 JSON with
sorted keys, no NaN/Infinity; identity equality exact, time/exposure tolerance
1e-9 s, weights 1e-12 absolute, rank/order exact with ID tie rule. Numerically
ambiguous race keys must not be compared with tolerances that change ordering.
Test explicit ties and adjacent representable keys. Mobile consumes these via
12/19; changes to native random generation need their own versioned conformance.

M1 result `validation/runs/<run-id>/m1.json` has schema/version/source hashes,
fixture hashes, applicable assertion counts, zero failures, replay process exit,
isolation checks, regression results and `contract_status`. It always includes
`quantitative_status: not_run` and `listening_status: not_run`. It cannot say
validated. Do not emit passing M1 while missing any required assertion/review.

## 10. Active scoped runner and handoff (D3)

Use sections 5 and 6 of [the active scoped profile](automated-validation-snapshot.md)
for the single resource envelope, commands, evidence, stop/resume and delivery.
The 15-minute full-matrix cost pilot and screen/freeze/holdout interface are
superseded starting proposals. Do not build the full campaign runner or proxy
merely to complete M1 or the snapshot comparison. None of the commands exists
merely because a planning document names it. A separate implementation request
is required after contract approval.

## 11. Ordinary-use evidence page and phone timing (D6)

Ordinary-use page shows descriptive recorded amounts, covered date/epoch and
missing/unknown reasons. On 2026-11-29 Kirill separately approved ticket
[11's exploration/1 overlay](../.scratch/freshness-aware-shuffle/issues/11-decide-mobile-mvp-design.md):
initial after 10 distinct qualifying listens; broader after that amount on each
of 3 dates, subject to 11's finite-pool/scope/health rules. These are operational
exploratory checkpoints, not statistically sufficient samples or formal completion.
No invented extra hours/skips/half-listens/comments quota or percent validated.
Feedback remains optional. Product approval does not approve this specification's
remaining experiment scope/resource policies. Before approved 22 show **Formal study: Not configured**.
Separate collection health, analysis status and validation status.

| Measure | Derivation and missing-data rule |
| --- | --- |
| Countable playback | Sum completed encounter totals plus latest cumulative checkpoint for open encounters, never sum all cumulative checkpoints; no duplicate encounter IDs. Seconds/minutes of delivered audio, not attention |
| Qualifying listens / unique tracks | Count version-aware listened transitions, and distinct qualified IDs separately. Report repeated encounters separately from unique tracks |
| Queue / mode coverage | Generated and reached queues per algorithm/config version, encountered tracks and countable seconds attributed to the active queue version. Armed selector mode is not active mode. Manual/no-queue listening is a separate bucket |
| Feedback | Number of original ratings/comments and distinct linked encounters/sessions; show latest valid correction while retaining originals. Missing optional responses are unanswered, not failed evidence |
| Recording health | Sequence/hash/write failures, unknown schema/version, missing snapshot/checkpoint ranges, replay mismatch and last successful write/replay time. Unknown crash remainder remains unknown. Show known totals as lower bounds if gaps can hide playback; do not fabricate zero |

Raw v1 meaningful-exposure totals remain labelled recorded-v1; v2 counts do not
rewrite them. Mode coverage before recordings began is unknown. No network
receipt is necessary for local history health. Optional feedback is not formal
label-hidden evidence. Future blinded pages expose only approved neutral totals,
never true arm breakdowns, future schedule or identifying timing diagnostics.

Phone timing procedure for 19/27/28: use the actual phone inventory and frozen
history; record device/OS, thermal/battery state, process state, app/algorithm
versions and output route. Measure request-to-visible-ready, engine generation,
journal commit, first audible delivery and errors separately using monotonic
time. For each arm and cold/warm process state run 100 paired trials in balanced
random order on isolated synthetic state, including 30/100/2429/10000 shapes
when supportable plus actual phone shape. Report p50/p95/p99/max, failures and
distribution overlap by arm. Repeat under background load/thermal throttling;
label unsupported size cases explicitly. Never benchmark with fake events in
genuine history, and never show identifying diagnostics to a blinded participant.

Compare: no masking (simplest, measurable cue); fixed padding to a preregistered
bound (simple but overruns and first-audio cues remain); common randomized delay
(conceals some variation, no proof of blindness); precompute from the exact
immediately-pre-session snapshot (less visible delay but stale history invalidates
the queue). Recommend measuring first, then 22 selecting a policy and an overrun
rule; 27 implements, 28 reviews. Report held-out arm-prediction accuracy from
timings against 1/number-of-arms chance and confidence intervals as a cue audit,
not proof of human blindness. Any permitted predictor/model and acceptance rule
must be preregistered by 22. A minimum delay alone is not a blind-study guarantee.

## 12. Assumptions, review and next action

Current engine semantics still require M1 fixes; phone inventory/performance
are not measured. The scoped snapshot comparison uses synthetic libraries and
makes no real-library, tail, enjoyment or full-validation claim. No assumption
of an available GLM runtime or connected phone is needed for planning.

For final 18 review, check the av/3 schema/example, negative manifest cases,
12 snapshots/2400 seed groups/12000 queues, replay/isolation and the exact claim
boundary. Map every 06 requirement as M1, exploratory snapshot, deferred
quantitative or later phone evidence. Carry accepted product semantics forward.
Independent review covers the new scope; the historical av/2 pass does not.

Final independent review passed and Kirill approved closing18 on 2026-11-30.
Next: separate requests for10.M1 and12. 19 still requires actual passing M1 and approved 12. Snapshot
execution is a later explicit step under 10, not automatic on document approval.
Phone retention questions belong in 12 before persistence/evidence build; they
do not block this synthetic experiment plan. No new ticket, campaign, commit
or push is requested.
