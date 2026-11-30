# Define the Automated Experiments and Evidence Measures

Type: planning
Status: resolved
Delivery lane: Planning: user participation
User participation: complete; scoped contract approved by Kirill on 2026-11-30
Readiness: complete; approved planning contract, no further decisions in 18
Blocked by: 01, 02, 05, 06, 07, 13, 16
Produces: approved `specs/automated-validation.md` and experiment manifest schema
Next step: separate implementation request for 10.M1; 12 prepares the phone specification and build contracts

Latest checkpoint: closed with Kirill's explicit approval, 2026-11-30.
Approved plan: [correctness and snapshot comparison](../../../specs/automated-validation-snapshot.md)
(`av/3-scoped`, `av-manifest/3`). Scope: M1 correctness/replay, then 12000
exploratory snapshot queues under the approved one-hour/2-GiB evidence envelope.
No unresolved ticket18 decisions remain. Phone storage/retention questions are
owned by12/20/21/26. Earlier checkpoints below are historical and superseded
where they describe pending approval or the old campaign as active scope.
Plan approval/closure does not start implementation or test execution.

## Objective and settled inputs

Turn 06 into a precise computer-experiment contract. The planning agent prepares
definitions and recommendations. Kirill reviews choices that change the claim,
fairness, resource scope or product behaviour; he need not invent formulas.

Keep 06's gates, thresholds, required variants and holdout rules. Its 2026-11-30
amendment removes mandatory deck evaluation: the current suite has four controls.
Keep provisional B and conservative A. Do not add comparison methods without an
actionable product question. Kirill confirmed that 10.M1, rather than the full
campaign, can unblock Android work. Mandatory deck removal is approved; the rest
of the campaign still needs decision-value and resource review.

## Definitions and decisions to prepare

1. Define each retained method's exact inputs, state, output and version. Do not
   measure a control against a candidate rule that it does not claim. Deck
   definition/evaluation is no longer mandatory under the 2026-11-30 amendment.
2. Define proxy candidate count, early-position/recency score, tie breaks,
   preference/diversity treatment and computation budget. Compare plausible
   settings before choosing; disclose the approximation. Never tune it on holdout.
3. Specify the 30 candidate settings, A/B construction comparisons and calibration
   of hybrid/time/listen-count recency. Separate construction from parameter
   settings. Define cross-pool claim handling and cycle rollover.
4. Define histories, time progression, listener traces, skips, partial listening,
   reshuffles and preferences. Pair the same external behaviour policy/random
   inputs. Different queues cannot also have an identical heard-track sequence.
5. Give each 06 measure a formula and unit: longest-unheard cohort, repeat window,
   every-prefix yield, rank variation, normalized exposure, censored claims,
   maximum wait, artist/album runs and necessary exceptions. Report absent headroom.
6. Define scenario/seed matrix, minimum counts, mature-history length, 60/40 split,
   seed versioning, screening/Pareto rules and holdout access. State whether counts
   refer to total or holdout seeds and show all 06 minima are met. Include actual
   phone-library shape when known; Windows 2,429 tracks remain a fixture.
7. Specify the confidence-interval method, paired resampling unit, resample count,
   reproducibility and failure handling. Tracks within one seed are not independent
   replications. Record inapplicable/inconclusive outcomes instead of counting passes.
8. Define strongest-practical-baseline ranking BEFORE results. Fresh uniform already
   has its own study role; oldest-first is diagnostic. Compare weights-only and
   proxy fairly. Specify eligibility, tradeoffs, ties and no-qualifier cases.
   Do not silently alter the study if the selected comparator duplicates an arm.
9. Define the M1 contract check and portable fixtures for 12/19. Audit current
   code against 05/glossary, including the known meaningful-exposure wording
   mismatch. Do not change historical meanings or port a mismatch without a
   versioned decision. A Python seed alone is not a portable random specification.
10. Define machine/time/storage budgets, stop/resume, evidence retention, exact
    proposed runner/replay commands and paths. A budget shortfall does not permit
    silently reducing coverage. Tests never use genuine stores.
11. Define ordinary-use evidence-page measures: countable playback, qualifying
    listens, unique tracks, mode/version coverage, feedback and recording health.
    There is no approved ordinary-use target of hours, tracks or comments. Do not
    invent one. Formal-study quantities/missing-data rules belong to 22.
12. Define a phone timing measurement procedure for future hidden-label studies.
    Compare possible mitigations; a minimum delay is not proof of blindness if
    some queues take longer. Final study policy belongs to 22 and execution to 27/28.

## Acceptance and boundaries

### Cross-ticket input: guided comparison, 2026-11-29

11 records Kirill's explicit approval of exploration/1: initial after 10 distinct
qualifying listens with intact evidence; broader after that amount on each of
3 dates. These are operational first/repeated-experience checkpoints, not
statistical sample sufficiency. 11 owns the exact finite-pool adjustment, scope,
health/date/correction and next-mode rules. This is an approved product overlay
on 18's descriptive counters, not approval of 18's independent D1-D6 policies.
Keep automated correctness separate, no manufactured skip/half-listen quotas,
optional subjective feedback and formal claims/assignment owned by 22.
The spec's ordinary-use section now points to that overlay. Finalize its counter
semantics under this ticket's independent review without reopening approved
product choices or using them to imply 06 passed.

- Produce a complete proposed specification, schema and example manifest.
- Map every 06 requirement/threshold to a defined computation and check.
- Give recommendations and meaningful alternatives for outstanding policy choices.
- Kirill approves choices that affect scope or interpretation. Do not move them
  into GLM code as undocumented assumptions.
- After approval, extend 10 with exact paths/commands/schemas. Only then mark it
  ready for GLM. M1's passing artifact is separate from a quantitative pass.

Do not run the full campaign or build product code here. Next: 10 and, after 11,
12. Formal-study design remains in 22.

## Proposal checkpoint: 2026-11-29

Prepared under the implement skill because the requested work is this planning
deliverable. No product implementation or campaign execution was performed.
Baseline: `main`, HEAD `ef14c0540369f618e8118e05b82a05775d99ee7b`.
The checkout already contained modified ticket 01-16/map/README/prototype files
and untracked ticket 17-28, redesign, handoff and ticket-16 implementation files.
Preserved that work; task edits are the three new specification files, this
checkpoint and a narrow map pointer. No commit or ticket closure was requested.

### Deliverables

- [Proposed specification](../../../specs/automated-validation.md)
- [Manifest schema](../../../specs/automated-validation.manifest.schema.json)
- [Proposed example manifest](../../../specs/automated-validation.example.json)

The example has no approval or invented source/inventory digests. It is not
an executable approved campaign manifest. Future runner commands are specified,
not implemented. M1 output must distinguish correctness from quantitative and
listening validation.

### Requirement coverage

| Ticket 18 item | Specification section |
| --- | --- |
| 1. Method inputs/state/outputs and deck | 3, 4 |
| 2. Proxy settings and approximation | 4, D2 |
| 3. Thirty settings, constructions, calibration, claims | 3, 4 |
| 4. Histories, listener policies, paired inputs | 5 |
| 5. Every 06 measure/formula/threshold | 7 |
| 6. Matrix, seed counts, 60/40 split, holdout | 6 |
| 7. Confidence intervals and non-pass outcomes | 7 |
| 8. Strongest practical baseline preregistration | 8 |
| 9. M1, portable fixtures and current-code audit | 9 |
| 10. Budgets, commands, paths, resume, isolation | 10 |
| 11. Ordinary-use evidence measures | 11 |
| 12. Future phone timing measurement | 11 |

### Milestones and evidence

1. Scope/source audit complete. Proposed v2 corrects exposed contract differences
   explicitly, with historical readers preserved. These are inspection findings;
   runtime regressions/fixes belong to 10 after D1 approval.
2. Complete proposal/schema/example prepared. JSON Schema Draft 2020-12
   meta-validation passed using jsonschema 4.26.0 installed into a temporary
   directory, without changing repository dependencies. Proposed example passed;
   a synthetic fully populated approved shape passed structure validation only.
   Ten negative mutations were rejected: missing approval promotion, reduced
   holdout, proxy change, changed floor, genuine output, traversal, absolute
   input path, holdout rescue, budget change and unknown key.
3. Arithmetic checks passed: 30 settings x 2 constructions; 160 scenarios;
   64,000 paired seed units, 38,400 screening and 25,600 holdout. Each family
   meets 60/40 and 06's minima on holdout alone. All 10 local spec links resolve.
4. Independent read-only proposal review completed. Corrected cold-start scoring,
   excessive logical-time limits, heavy-skip attempt limits, initial open-claim
   tail inclusion, dominated-default advancement, and coherent deck probe state.
   Recheck cleared those findings and rollover; final wait-population wording
   was aligned. Added explicit small-pool B slot clipping and mature-history
   construction so inherited uniform waiting debt does not predetermine failures.
   The final narrow recheck cleared both additional definitions with no remaining
   review blocker. Policy decisions remain Kirill's, independently of this review.

### Pending decisions and next action

Kirill reviews D1-D6 in the specification. Recommendation: versioned corrections
and portable M1 first, then the full preregistered local campaign. Material
choices are semantics, deck/proxy rules, matrix/budget, inference/baseline ranking,
portable draws, and ordinary evidence/timing procedure. Approval remains pending.
Prior-answer audit: the sub-30-second question was redundant and is withdrawn.
Ticket 05 already says brief skips change neither freshness nor coverage, and
only meaningful exposures accumulate. Carry that decision forward; do not ask
Kirill to approve it again. Current-code differences are implementation repairs.
The 2026-11-29 redesign left exact deck reshuffle behavior open. Kirill then
approved re-randomizing survivors on each explicit Shuffle ("thats fine"), after
noting that preserving order can reproduce the unwanted repeated opening this
app is meant to solve. Skipped/unreached members remain; qualifying listens alone
consume them; refill occurs only on exhaustion. This approves deck order only,
not the consumed-tail proposal, proxy settings or the rest of D2.

Subsequent clarification: Kirill rejected the recommendation to generate a
survivor-only queue. All selected tracks must remain in each full-pool shuffle;
playlist membership expresses continued interest, and listening once must not
exclude a song until thousands of other tracks qualify. Recommendation withdrawn.
This carries forward 05's full-pool rule rather than reopening it. Do not infer
approval of survivor-first tail ordering either: being present below the reached
prefix can still produce the long resurfacing gaps he objects to. Keep the
traditional no-repeat deck's role as a comparison distinct from product promises.
Kirill further confirmed that burying listened songs recreates the original
problem. Added explicit return-wait diagnostics for previously listened tracks,
including opportunities after hard-recency protection clears, preference groups
and censored nonreturns. This complements open-claim coverage measures without
inventing a new pass threshold or treating queue presence as proof of resurfacing.

After approval, update ticket 10 with the accepted version, exact paths/commands
and schema, then mark it ready for GLM. Next execution is 10.M1; 12 additionally
needs approved 11. Do not mark this ticket resolved or unlock the campaign now.

### Question-quality audit and remaining work

The D1-D6 headings organize material, not six mandatory user questions. Carry
settled rules forward, derive technical details, and bring only consequential
unresolved judgement to Kirill. The proxy scoring menu is withdrawn; no scoring
combination was approved. The original research and a fresh primary-source
check support the early-recency scored-permutation approximation. Candidate
count/formula are still labelled technical assumptions, not established optimal
settings or reasons to ask Kirill to choose arbitrary numbers.

Independent read-only audit identified: cross-pool partial-credit semantics need
a concrete product interpretation; strict-deck strengths cannot automatically
make it an acceptable practical comparator; resource ceilings need a bounded
pilot/cost projection before informed approval. Bootstrap mechanics, portable
fixture format, and settled ordinary-use measures are technical work. Future
study masking stays in 22 after timing evidence.

Corrected the proposed longest-unheard cohort to include equal-age cutoff ties,
so IDs cannot manufacture superiority between equally never-listened tracks.
Added an explicit applicability correction: whole-pool prefix comparisons
(N=30 at clipped 30/70) and history-free snapshots cannot demonstrate some
ordering improvements. Keep their inapplicable results and all correctness
checks, and freeze claim scope before results. This requires final claim-scope
review; no threshold or campaign approval is implied.

Next concrete clarification: for a 160-second track, should a meaningful
40-second encounter in P plus another in Q jointly reach the 80-second listened
threshold? Completed-listen global history and cross-pool claim closure are
settled; routing partial credit across distinct pool cycles is not explicit.
Recommend track-global accumulation, subject to reconciling the exact cycle
and reset semantics. No answer has been assumed.

Answer recorded, 2026-11-29: Kirill requested both behaviors as a user-facing
toggle and personally preferred separate playlist counting, citing small sleep
playlists whose songs he still wants to hear elsewhere. This supersedes the
recommendation to select global-only accumulation. Do not infer a product-wide
initial default from his personal preference. Need one scope clarification:
does the toggle affect only partial-credit accumulation, or also the recency
and coverage effect of a fully qualifying listen in another playlist? This
distinction matters because partial-only isolation would not prevent the
existing global hard-recency guard from suppressing those sleep tracks elsewhere.
After clarification reconcile 05/11/12 handoff, replay/fixtures, experiment
scope and evidence grouping. No engine changes or campaign expansion made here.

Follow-up answer: Kirill requested an additional setting for full versus partial
recency effect when a song was listened to in another playlist. Record two
controls: per-playlist/global partial-credit accumulation, and no/reduced/full
cross-playlist recency effect. The no-effect choice retains the separate-history
behavior; reduced/full are the requested additions. Interpret reduced effect as
a priority penalty, not fractional claims or falsified delivered listening.
Exact reduced-strength rule and initial product defaults are not yet approved.
Full user-adjustable weights are a possible later extension, not this release.
Reconcile versions/fixtures/evidence and quantitative coverage before declaring
the contract complete. Added downstream planning pointers to 12/21 so the new
controls are not lost under the older unconditional-global-history wording.

### Superseding clarification: 2026-11-30

Kirill clarified the intended controls; the previous interpretation as independent
partial-credit aggregation and no/reduced/full settings is superseded.

- By default, listening in another playlist has no effect on All Songs shuffle
  weights/history. Only that destination's own listening counts there.
- Options switch: enable counting other-playlist listening in All Songs, off
  by default. When enabled, use the existing partial/meaningful-exposure category.
- Dependent switch, available only with imports enabled: count genuinely
  qualifying source listens as full listens in All Songs. Off by default; it
  never promotes an actually unqualified encounter.
- Add per-playlist controls for effects on other playlists and/or All Songs.
- Full adjustable weights remain deferred. No newly tuned "reduced penalty"
  was requested: 05 already supplies half-soft-penalty/no-hard-exclusion partial
  treatment. Preserve real source observations separately from applied effects.

Spec section 3 now carries the clarified state table and required fixtures.
12/21 handoff wording corrected. Route precedence, reset/retroactivity and short-
track import edge cases still need precise technical definitions; these do not
reopen the user-approved switches or require choosing an arbitrary new weight.
No product implementation, experiment execution or final approval performed.
Independent narrow read-only review of the clarified spec and 18/12/21 handoff
found no actionable issue. All four records passed local-link and whitespace
checks. Earlier unconditional global-history/default language is explicitly
superseded; unresolved routing/reset details remain marked pending.

Historical-application decision, 2026-11-30: Kirill chose future listening by
default, with an optional extra checkbox to apply a setting change to saved
listening history. This includes future listening within existing playlists,
not just playlists created later. Checkbox is unchecked by default. Without it,
past applied effects remain; with it, re-evaluate available saved source events
for the affected routes using the selected policy, preserving original timestamps,
actual listening facts and stable queues. Persist the operation for replay and
avoid double-counting on repetition. 12/21 handoff updated. This closes the
retrospective-versus-future-only product choice; detailed rebuild mechanics and
route precedence still require the final technical contract.

Override-precedence decision, 2026-11-30: Kirill approved playlist-specific
overrides after the concrete Sleep/Workout/Favourites explanation. Playlists
initially inherit the general default; explicit no-effect/partial/qualifying-full
exceptions take precedence for their route. General changes affect inheriting
playlists, not explicit exceptions. The general switch is a default, not a master
gate; show exceptions clearly. Apply the same principle to other-playlist effects
separately from All Songs. Historical application retains the already approved
future-only default and optional saved-history checkbox. This closes the route-
precedence product question; it is not approval of full adjustable weights or
unresolved experiment/budget choices. Updated spec and 12/21 handoff records.
Independent narrow recheck confirmed all routing choices are faithfully recorded
and no further routing-preference question is needed. Corrected leftover master-
gate terminology, clarified that effective route overrides determine full-import
permission, and retained meaningful exposures as well as qualifying listens in
each destination's own history. Earlier pending-precedence notes are superseded
by this decision; remaining projection mechanics are agent technical work.

## Consolidated proposal checkpoint: 2026-11-30

`av/2-proposed` and `av-manifest/2` supersede the initial 64,000-unit schema/example.
Product routing/history/override choices are settled; no repeat preference vote
is needed. Reconciled formerly global recency into destination views, original
source observations versus imported effects, natural short-track downgrade,
permitted-route claim closure, original-source deduplication and atomic historical
reprojection. Historical raw events/old generated queues remain immutable.

The required 30 settings x A/B remain. Added only distinct cross-pool worlds,
expanding robustness from 8 to 11 stresses (88 scenarios). Total is now 184
scenarios, 70,000 paired seed units: 42,000 screen and 28,000 holdout. Single-
source runs are not needlessly copied; equivalent cells reference one artifact
without becoming independent evidence. Cold/mature setup and applicability
scope are explicit. Numerical margins in 06 remain unchanged where applicable.

The remaining prospective review concerns: this claim/routing coverage; strict
deck role as required synthetic contrast versus eligibility for the practical
phone comparator; and staged execution with a bounded cost pilot before M3
resource approval. The new proposal recommends synthetic-only deck eligibility
because its tail-first structure recreates the resurfacing behavior Kirill
rejected. This recommendation is not yet approved. All five synthetic controls
remain required. The unmeasured 40-CPU-hour/200-GiB budget is withdrawn. Proposed
pilot envelope is 15 wall minutes, one worker, 2 GiB RSS and 1 GiB evidence;
campaign allowance remains null until an actual cost projection is accepted.

M1 covers A/B/uniform and shared routing/listening only. M2 adds the remaining
methods, tests, runner and bounded cost pilot. M3 cannot launch under preparation-
only approval. Ticket 10 now points to the proposed exact paths/commands and
gates without being marked ready. Final independent review and Kirill's remaining
scope decisions precede closure; no new tickets, code, genuine-store writes,
campaign, commits or external actions were performed.

## Independent review: consolidated av/2 proposal

Working-tree baseline remains `main` at
`ef14c0540369f618e8118e05b82a05775d99ee7b`, with an empty index. Whole new
spec/schema/example and mixed-provenance ticket18 were reviewed; attributed
dated amendments in 05/10/12/21 and the map were distinguished from pre-existing
concurrent work. No product code was in the review target. Immutable review
copies, hashes, scoped diff and repair diff are retained at
`C:/Users/dream/AppData/Local/Temp/music-ticket18-av2-review-krru4du_`.

## Standards

PASS in the independent initial review and narrow repair recheck. No documented
standards blocker or advisory finding.

## Spec

Initial review found four blocking findings, all corrected and independently
rechecked:

- **SPEC-1:** confirmatory selection could choose a diagnostic source-only
  claim policy incompatible with the product's full-import meaning. Product
  eligibility now requires full authorized closure; all 60 screen cells and
  diagnostic contrasts remain, with no dominated rescue if none qualifies.
- **SPEC-2:** average seed maxima could pass the 20% margin while the observed
  campaign maximum failed. Gate statistics are now pooled primary-cohort p99
  and observed maximum per scenario, recomputed under paired seed resampling.
  Seed means remain descriptive. A synthetic counterexample confirmed the old
  average could pass while the actual maximum fails (290 versus required 240).
- **SPEC-3:** metric rows could incorrectly treat observed zero/reversed
  separation as structural no-headroom. All rows now require a structural
  witness for inapplicability; empirical ambiguity remains inconclusive.
- **SPEC-4:** routing worlds claimed a common trace but their seed domains
  differed. They now share exogenous pair-group IDs, keep distinct output IDs,
  and jointly resample linked worlds. Distinguish 70,000 logical scenario-seed
  units from 64,000 external tape groups (38,400 screen/25,600 holdout).

Independent repair recheck: PASS, SPEC-1 through SPEC-4 cleared, no new blocking
issue. Review acceptance does not substitute for Kirill's pending experiment
scope, comparator-role and staged resource decisions.

Verification: Draft 2020-12 schema meta-validation and av/2 example passed;
13 original negative manifest mutations plus the new product-policy, maximum-
statistic and cross-world-pairing rejection cases passed. Synthetic approved
preparation/campaign shapes tested structurally only, not actual approvals.
Arithmetic reconciled 184 scenarios, 70,000 logical units, 42,000 screen and
28,000 holdout, all per-scenario holdout minima and 30 x 2 settings. Fifteen
artifact/handoff local links, Markdown fences, whitespace and spec prose checks
passed. No campaign or application test was represented as performed.

Standards: 0 blocking, 0 advisory
Spec: 0 blocking

## Product-value review requested: 2026-11-30

**Accepted scope amendment:** Kirill approved removing mandatory full deck
evaluation. Remove it from the active runner/schema/pilot and practical-study
shortlist; no deck implementation is required. The remaining discussion below
records the rationale and is not a pending deck-choice question. Research as a
whole remains conditional on useful product information, not cancelled.

Kirill clarified that research is worthwhile when it supplies vitally useful
product information. This is not authorization to defer every experiment.
Advertising material or a richer app description alone does not justify a
mandatory campaign. Do not assume greater algorithm complexity proves better
results, or use that uncertainty to justify research without an actionable goal.

Before retaining experimental work, state the product decision, plausible result,
resulting action and expected effort. Current proposed value audit:

| Work | Product decision/action it can support | Recommendation for scope review |
| --- | --- | --- |
| Contract, routing, replay, isolation and performance checks | Repair incorrect listening, priorities, queues or persistence before relying on them | Retain as product-readiness work |
| Long-run reshuffle/skip/partial/membership stress cases, including returns of already listened tracks | Detect concrete starvation, suppression and failure/recovery cases; repair the responsible rule | Retain; do not require a deck result to detect these failures |
| Focused A/B versus already available uniform/weights-only comparisons | Decide whether protected coverage adds a useful measurable benefit and which existing method/default deserves further use | Tie each comparison to a prespecified decision before committing to a large campaign |
| Strict-deck comparison | Distinguish persistence from extra weighting; it currently has no identified implementation/default decision that outweighs the rejected resurfacing tradeoff | Do not retain a mandatory full evaluation solely to explain or advertise the algorithm; propose deferral unless an actionable question and cost justify it |
| Full statistical/variant campaign and formal listening study | Support a specific parameter/default choice or a stronger validation claim | Review marginal decision value and resource evidence; no blanket cancellation or approval |

The 70,000-unit campaign/schema remains an unapproved proposal, not a chosen
resource commitment. Prior decisions approve product settings and behavior, not
this campaign. Revisit 06/10 requirements through an explicit amendment once
the useful experimental scope is agreed; do not silently claim the original
standard passed or delete the comparison roster under an inferred instruction.

## Approved test-value amendment: 2026-11-30

Kirill agreed to remove mandatory full deck evaluation, and explicitly asked
that future tests produce meaningful, actionable information. Applied the
amendment to 06/10, the active spec, schema/example and map. Four controls remain;
no deck implementation, pilot run, quantitative comparison or phone-study slot
is required. Earlier deck-order/role proposals and pending-choice notes in this
record are superseded. No further deck preference question is needed.

The 184-scenario/70,000-logical-unit counts are unchanged because they count
scenario-seed groups, not method executions. Removing an arm reduces work, but
the saving has not been measured. All remaining campaign/resource commitments
stay proposed. Section 2 of the spec now maps retained test groups to decisions,
failure risks, result-driven actions and effort boundaries. Existing campaign
requirements are not a substitute for that review.

Added confirmed **Test value** guidance to the canonical shared
`C:/Users/dream/.agents/AGENTS.md`, in place, covering concrete risks/decisions,
result-driven actions, cost/existing evidence and early challenge of inherited
test scope. Verified all three paths still refer to the same file and have
identical bytes. No candidate preference or separate guidance source created.

The agent should have performed this value check before expanding the campaign,
rather than leaving Kirill to identify the low-value deck work late in planning.
Next agent work is the remaining experiment-value review, not implementation or
another question about already settled behavior. The previous independent review
applies to its pinned pre-removal version; the removal amendment receives its
own scoped verification, not a false claim of an unchanged review target.

## Remaining-value audit: seed scope, 2026-11-30

Confirmed a previously unapproved cost expansion: the draft treated 06's 200
core/100 robustness seed minima as holdout minima, producing 500/250 total and
70,000 logical scenario-seed units. 06 does not explicitly assign its minima
to holdout alone. Reading them as total counts yields 28,000 units after the
same routing expansion, 16,800 screening/11,200 holdout (80/40 holdout seeds per
scenario). The 2.5 factor is seed-count arithmetic, not measured runtime.

Recommend the total-minimum starting scope with unchanged confidence/margin
rules and an explicit precision review. Insufficient evidence remains
inconclusive; extra work must have an evidence-based size/budget justification.
Retaining larger holdout minima is a meaningful alternative if Kirill prefers
more up-front evidence over the risk of a later fresh campaign. This question
has not been answered by an earlier approval. Spec section 2 now presents the
concrete tradeoff; active manifest counts remain unchanged until the decision.
No runner, device or genuine history was used in this arithmetic audit.

## Criteria/cost evidence and stopping point: 2026-11-30

Kirill requested decision criteria and a cost estimate, then requested a handoff
at a suitable stopping point because this chat is nearing its context limit.

Completed an isolated, 45-second-capped timing probe (actual 10.49 seconds):
current `shuffle`/`listening` only, in-memory synthetic pools, no bytecode writes,
no server, AppState, journal, real library, genuine data, device or network.
Twenty size/history/method cells with three repetitions each. JSON evidence:
`estimates/18-existing-kernel-cost-20261130.json`; source hashes and fixture
construction recorded. v1 A/B medians about 55-65 ms at 2429 and 231-258 ms at
10000. Not a v2 correctness, p95 or quantitative-quality pass. A Windows memory
counter returned unusable zero, correctly relabelled unavailable.

Projection arithmetic was independently audited read-only. Even with 200 total
core seeds, both core/shape families alone, screening all 15 effective parameter
settings per construction (after source-only duplicate reuse) and holding out
only one product finalist projects about 1.564 billion queues, 26100-26200
existing-v1 single-worker generator hours, and 36.62 decimal TB of current
compressed queue records. All-finalist estimate is 2.550 billion/42635 hours/
59.71 TB. The earlier 42635-hour statement must not be presented as unavoidable:
it assumes every configuration runs all seeds. Costs omit many pipeline stages
and may fall with new software/evidence design, so they are partial extrapolations,
not measured future-runtime lower bounds or calendar promises. Current G: free
space about 210.6 GiB, RAM31.9 GiB. The user should not choose28k versus70k blindly.

Prepared a prospective wanted-return criterion: recency-cleared current-cycle
closed-claim cohort, retained expected prefix opportunity versus matched weights-
only at least the flexible share (default20/30,45/70), tested via paired C-rW
margin, preference/age strata and individual/censored returns. Independent
conceptual review supports it as an empirical coverage-slot-derived tradeoff,
not a theorem or per-track deadline. It is NOT user-approved. Original 06
criteria remain required unless explicitly amended.

Prepared a smaller staged route, also NOT approved: after M1 fixes, a 12000-queue
matched-snapshot pilot (two purposeful mature states,3existing preference shares,
2required sizes,200paired seeds,5existing methods), not long trajectories or
the full30-setting suite. Current-v1 generation/JSON-encoding projection about
22+4minutes and670MiB compressed queue outputs; several costs unmeasured. A
60-minute/2GiB stop envelope is only a proposal. It does not prove long-run
waits or fulfil06. Targeted long-history cases still need count/cost design.

Next: in a fresh chat, use the handoff to reconcile one criteria table, obtain
specific acceptance of the wanted-return tradeoff and useful next test scope,
then finish18's plan/schema/10/12 handoff. Do not start product work or the old
campaign. All user-approved routing/override/future-history behavior stays fixed.

## Heard-return decision and deferred idea: 2026-11-30

Kirill accepted the recommendation for question 1: preserve familiar-return
opportunity using the coverage-slot-derived guardrail in spec section 2.
The accepted cohort, per-configuration margin, uncertainty treatment, subgroup
checks and individual/censored return reporting remain as specified. This is
an additional criterion, not a full validation pass or an execution approval.

Question 2 remains unresolved. Kirill requested a simple explanation of how
the old matrix multiplies work and what its expense means. The snapshot scope
and proposed resource envelope have not been approved.

Deferred product idea, explicitly outside current scope: for frequently skipped
songs, show a prompt asking whether the listener wants that song to appear less
often. Save for a future scope discussion. Do not infer dislike or automatically
change preference from skips. Trigger thresholds and prompt behaviour are not
decided. No new ticket or implementation is requested.

## Snapshot direction and lightweight constraint accepted: 2026-11-30

Kirill accepted a small snapshot as the next comparison direction. Exact counts
and stop limits remain to be reconciled; no implementation/run was requested.
Long-run ordinary-use evidence can accumulate gradually, potentially including
future consenting testers. Do not equate it with controlled counterfactual
comparisons or a full 06 pass.

The app must be reasonably lightweight. Massive simulation archives are not a
runtime requirement. Separate essential listening/coverage/routing state from
detailed historical diagnostics. Bring feature/resource conflicts to Kirill,
including the known unbounded-unsent retention conflict in 13/26. See spec
section 2 and CONTEXT.md. 12 owns retention and retrospective-history/replay
tradeoffs before phone persistence/evidence build; they do not block 18; no numeric app budget was chosen.

## Storage questions routed; resume scoped contract: 2026-11-30

Kirill requested recording the lightweight questions in their appropriate
tickets/stages, then continuing 18. Existing tickets used, no new ticket added.
12 owns phone resource budgets, bounded diagnostic detail, unsent growth, exact
old-queue replay and saved-history reapplication tradeoffs. 20 verifies budgets
and state after retention; 21 verifies manual export/health; 26 handles future
contribution compaction; 22 reviews gradual-use and future-tester evidence.
The frequent-skip prompt is recorded in 21 as explicitly outside current scope.
These phone decisions do not block the synthetic snapshot contract in 18.

## av/3 scoped contract prepared: 2026-11-30

Prepared `specs/automated-validation-snapshot.md`, replaced active schema/example
with `av-manifest/3`, and preserved old av/2 JSON in `specs/archive/`. Consolidated
semantics stay in `automated-validation.md`; its old trajectory/matrix/baseline
sections are deferred reference, and its runner section points to the active
profile. 06 records the accepted snapshot staging without waiving full gates.
10 now describes M1 then one bounded exploratory snapshot milestone.

Proposed exact grid: 12 synthetic snapshots, 2400 paired seed groups, 12000
queues across five existing methods, default configuration only. Proposed
M2 limits: 60 aggregate wall minutes, one worker, 2 GiB process-tree RSS, 2 GiB
total evidence, 4 GiB initial free space. This replaces the old 15-minute pilot
as a starting contract. Incomplete evidence remains incomplete; limits do not
reset on resume. Approval of the direction did not approve test execution.

M1 can unblock Android independently. No proxy build, parameter search, full
campaign runner or full-validation claim is required/allowed in this scope.
Controlled long-history work remains separately scoped in 10; phone study in 22.
Finish document/schema/arithmetic checks and scoped independent review, then
obtain final contract approval. Only then close 18 and suggest separate requests
for 10.M1 and 12. No implementation, campaign, commit or push was performed.

## Final scoped verification and review: 2026-11-30

Passed Draft202012 schema meta-validation, proposed and synthetic approved
shapes, 18 negative manifest mutations (including wrong pair units/counts),
12-snapshot/2400-group/12000-queue arithmetic, active-spec/10 local links and
fences, byte-identical archived av/2 JSON and git diff --check. Pure timeline
arithmetic confirms nonoverlapping natural source delivery for both sizes/states.
These are planning/schema/arithmetic checks, not executed simulation outcomes.

Independent two-axis code-review skill review pinned the attributable planning
changes and whole mixed-provenance shared references under
`C:/Users/dream/AppData/Local/Temp/ticket18-av3-review-h52pcwev/`. Final immutable
target: `recheck2/`. Standards passed. Spec review found and cleared three
blockers: unreachable compressed listening timeline; ticket12 header/lane
contradicting its assigned user-review ownership; ambiguous 100-disjoint-pair
versus200-seed resampling unit. Timeline,12/map and metric-specific inference
contracts now agree. Final results:

Standards: 0 blocking, 0 advisory
Spec: 0 blocking

Ticket18 remains open only for Kirill's final acceptance of the concrete scoped
contract, including its proposed 60-minute/2-GiB evidence stop envelope (one
worker,2GiB process-tree RSS,4GiB initial free space). Product choices and the
snapshot direction are already accepted; do not ask them again. No phone
retention decision is required here. After acceptance, close18 and explicitly
suggest separate implementation requests for10.M1 and12. No product code,
simulation/campaign execution, staging, commit or push occurred in this work.

## Final approval and closure: 2026-11-30

Kirill explicitly approved closing ticket18 after confirmation that no further
design decisions remained. The approved contract is `av/3-scoped`, covering the
accepted heard-return guardrail, M1 and the 12000-queue exploratory snapshot
comparison. M2 limits: 60 aggregate active wall minutes, one worker,2GiB
process-tree RSS,2GiB total run evidence and4GiB initial free space. All counters
and incomplete-evidence rules are as defined in the scoped profile.

Prior document/schema/arithmetic checks and independent Standards/Spec review
passed with zero blockers. Closing this planning ticket does not establish any
algorithm validation result or authorize the deferred full matrix, phone build,
formal study, upload or new ticket. No implementation or run started at closure.
The example manifest remains a preparation template until real source/input
digests are populated; it now points to this actual approval record.

Suggested next step: request10.M1 implementation to check shared correctness and
produce portable fixtures.12 can prepare the approved phone specification/build
contracts, including its owned resource/retention review.19 still requires actual
passing10.M1 and approved12. No commit or push was requested.
