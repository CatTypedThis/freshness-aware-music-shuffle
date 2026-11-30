# Ticket 18 handoff: decision criteria and cost review

> Closure update,2026-11-30: Kirill approved and closed18. The accepted contract
> is [av/3-scoped](../specs/automated-validation-snapshot.md), including exact
> snapshot scope and stop limits. Next: separate request for10.M1;12 can prepare
> the phone specification and owns resource/retention review. No run started.
> The remainder preserves the earlier, superseded stopping-point history.

Date: 2026-11-30, Asia/Shanghai. Repository: `G:/Music Shuffle App`.
Branch: `main`. HEAD: `ef14c0540369f618e8118e05b82a05775d99ee7b`.
Ticket 18 is **open**. No campaign, product implementation, commit or push was
authorized or performed in this chat. The user requested this stopping point
because the chat was approaching its context limit.

## Start here

The latest substantive request is: **"ok then lets settle the decision criteria
and estimate their cost"**. We prepared a criteria proposal and measured a small
existing-kernel cost probe. The user has not accepted the new criteria or a new
test scope. Continue that discussion, then finalize ticket 18's planning contract.
Do not start implementing ticket 10/12 or running the old matrix.

Read these in order, selectively:

1. This handoff, including the confirmed decisions below.
2. [Specification](../specs/automated-validation.md): the cost-review hold at the
   top and section 2 **Criteria and measured cost: proposal for the next review**.
3. [Ticket 18](../.scratch/freshness-aware-shuffle/issues/18-plan-automated-validation.md):
   original objective/acceptance and latest **Criteria/cost evidence and stopping
   point**. It contains many historical checkpoints; do not re-open superseded
   questions from them.
4. [06](../.scratch/freshness-aware-shuffle/issues/06-define-validation-standard.md):
   current gates/thresholds and the dated deck-removal amendment.
5. Current [10](../.scratch/freshness-aware-shuffle/issues/10-run-real-library-validation.md)
   and [11](../.scratch/freshness-aware-shuffle/issues/11-decide-mobile-mvp-design.md)
   only as needed for staging/product scope. Ticket 11 is resolved. Ticket 12
   still depends on approved 18; 19 also needs actual passing 10.M1.

## Confirmed decisions: do not ask again

### Product and sequencing

- Build a useful offline Android player. B is provisional; A is the less
  intrusive alternative. Existing normal options are A/B/uniform/weights-only;
  oldest-first is diagnostic. No new algorithm family was approved here.
- All selected tracks remain eligible in full-pool queues. Listening must not
  remove a song from future shuffles or effectively bury it for a coverage cycle.
  Coverage is a priority mechanism. Both long-unheard and already-listened tracks'
  return opportunities matter. Do not propose survivor-only product queues again.
- Queue order remains stable. Settings/mode changes affect the next explicit
  Shuffle, not the active queue. Actual listening facts are preserved.
- 10.M1 correctness/replay can unblock Android with approved 12. Full quantitative
  work and later formal listening do not precede useful Android construction.
  No need to ask that build-order question again.
- Formal study policy remains in 22 after the useful app; 27/28/23/24 implement,
  approve, collect and analyze it. Ordinary optional feedback is not a formal
  validation pass. The approved exploration/1 indicator in 11 remains intact.

### Listening-history sharing (explicitly clarified 2026-11-30)

- All Songs shuffle ignores listening from other playlists by default. Here
  "global song list" means All Songs, not a mutable record of all audio delivered.
- General options switch enables counting other-playlist listening. Default off.
  When on, use the existing partial-listen/meaningful-exposure treatment.
- A dependent switch, default off, permits genuinely qualifying source listens
  to have full-listen effects. It cannot upgrade a brief/unqualified encounter.
- The partial treatment is already defined in 05: **half the soft recency
  penalty, no hard early exclusion**. Do not ask for a new "reduced penalty"
  number or invent independent global partial-second aggregation controls.
- Per-playlist choices can affect other playlists and/or All Songs separately.
  Initially inherit general settings; explicit no-effect/partial/qualifying-full
  exceptions override them and survive later general changes. The general
  switch is a default, **not a master gate**. Show exceptions clearly.
- Changes apply to **future listening by default**, including future listening
  in existing playlists. Offer an unchecked **Apply to saved listening history**
  checkbox for that operation. Without it, previous applied effects remain.
  With it, re-evaluate affected saved observations using original timestamps.
- Keep source facts separate from effects applied to a destination. No recursive
  imports, duplicate qualifications, inferred source from mere file membership,
  fabricated history or rewriting of old queues. Exact projection mechanics in
  section 3 are agent engineering work, not new arbitrary user menus.
- Full adjustable weight sliders are deferred, not current scope.
- Brief skips under 30s do not accumulate coverage credit. This was already
  settled in 05; a redundant question about it was withdrawn. Natural short-track
  completion retains its existing qualification exception.

### Research value and deck removal

- User explicitly approved **removing mandatory full persistent-deck evaluation**.
  It is not required in computer tests, implementation/pilot work or the phone
  comparator shortlist. It is not merely moved to a mandatory diagnostic role.
  A future targeted diagnostic would need a concrete product problem and cost
  justification. Do not ask about its order, representation or eligibility again.
- Current remaining comparison roster is uniform, weights-only, oldest-first
  diagnostic and best-of-several proxy. A/B are the candidates. The roster is
  historical existing scope, not permission for an unbounded campaign.
- User did **not** cancel research generally. It is worthwhile when it gives
  vitally useful product information. Advertising/explanatory value alone is
  insufficient. Do not assume more nuanced algorithms automatically perform
  better; also do not use uncertainty to justify irrelevant experiments.
- Each substantial test group must name its failure risk/product decision,
  plausible results, resulting actions, existing evidence and marginal effort.
  Challenge inherited scope early. Technical details should be resolved by the
  agent; user questions need real, consequential tradeoffs with justified options.
  Avoid arbitrary two/three/four-option menus and questions answered elsewhere.

## What the new cost evidence says

Files under `.scratch/freshness-aware-shuffle/estimates/`:

- [Measured current-kernel probe](../.scratch/freshness-aware-shuffle/estimates/18-existing-kernel-cost-20261130.json)
- [Campaign projection, including phase-aware examples](../.scratch/freshness-aware-shuffle/estimates/18-campaign-cost-projection-20261130.json)
- [Targeted snapshot-pilot projection](../.scratch/freshness-aware-shuffle/estimates/18-targeted-cost-projection-20261130.json)

The safe probe had a 45-second aggregate cap and completed in 10.49 seconds.
Twenty cells: N=2429/10000, cold/mature synthetic history, each of the five
already implemented methods, three queue generations each. Only shuffle/listening
were imported with bytecode disabled. No server, AppState, journal, real library,
genuine data, device or network was accessed. Source hashes and exact synthetic
fixture construction are recorded. No actual listening or queue-quality result
was collected. This is v1 timing, not a v2 correctness or performance gate.

Hardware: i5-12400F, six physical cores/twelve logical processors, 31.9 GiB RAM;
G: had about 210.6 GiB free. A/B generator medians were about 55-65 ms at2429,
231-258 ms at10000. Full per-queue diagnostic JSON compressed to about22-24 KiB
at2429 and88-95 KiB at10000. Initial Windows working-set counters were zero
because the measurement was not validated; report those as **unavailable**, not
zero memory. Three repetitions do not establish a stable p95/CI.

The old matrix is much larger than its logical-case count suggests. Each case
contains12N qualifying listens, plus3N mature warm-up, often reshuffling every5
listens. Each method/setting regenerates a full queue many times.

| Partial projection: core+real-shape only, 200 total seeds per scenario | Queue generations | Single-worker generator hours at measured v1 wall medians | Current compressed queue records |
| --- | ---: | ---: | ---: |
| Default A and B only, all seeds | 170,016,000 | 2,842 | 3.98 decimal TB |
| Screen15 effective settings per A/B on60%, confirm one finalist on40% | 1,564,147,200 | about26,100-26,200 | 36.62 decimal TB |
| Every setting runs all seeds | 2,550,240,000 | 42,635 | 59.71 decimal TB |

The all-settings figure is **conditional**, not unavoidable: Pareto screening
advances finalists only. Do not repeat the earlier42,635-hour figure as the
minimum cost. The phase-aware one-finalist projection still makes the current
local starting plan impractical. At500 total seeds these values scale by2.5.

Arithmetic assumptions: two48-scenario library families, three preferred shares,
four session lengths5/20/50/100, normal/frequent reshuffle, cold/mature; full vs
source-only settings reuse in single-source worlds leaves15 effective configs
per construction. Mature count is ceil(3N/d)+ceil(12N/d), implying a fresh queue
at warm-up/scoring boundary; d=L or5. Actual source imported events are not extra
actual listens.

This omits controls, robustness, shared setup, probes, journal/state/RNG evidence,
serialization, compression CPU, disk I/O, resampling and implementation effort.
It is an independently checked **partial extrapolation**, not an executed full
run, a future-v2 lower bound, or a calendar-time promise. Faster code or a new
evidence format may lower costs; omitted work may raise them. Do not invent an
engineering-hours estimate or assume parallelism gives perfect speedup.

## Criteria proposal: not yet accepted

Keep original applicable 05/06 criteria unless amended explicitly. They include
zero applicable correctness/replay failures; feasible floors; recent protection;
20% improvement over weights-only p99/observed maximum waits; 30% early-repeat
reduction versus uniform; longest-unheard yield/rank-variation reference margins;
bounded preferences/diversity; and timing targets on the recorded machine.
The full three-gate validation claim remains distinct from a useful provisional
product. No result in this chat passed those gates.

The important missing criterion concerns wanted returns. Current recommendation:

- Primary cohort: **recency-cleared tracks with closed claims in the current
  destination cycle**, not every track ever heard.
- Compare candidate prefix opportunity C with matched weights-only W on frozen
  snapshots. For the configuration's own feasible horizon k/count c,
  r=(k-c)/k; default r=20/30 and45/70.
- Proposed empirical margin: C-rW meets zero with the paired interval excluding
  failure. Derive from each variant's actual horizons/counts; no default fraction
  silently reused for higher density or other horizons.
- This permits opportunity loss no greater than the coverage-slot share as an
  explicit tradeoff. It is a proposed noninferiority guardrail, not a theorem or
  an individual return deadline. User acceptance is still needed.
- Keep preference/age strata, individual encounter/qualification return waits
  and censored nonreturns. Aggregate opportunity cannot establish no subgroup
  is buried. k=N/no eligible cohort/structural no-headroom are explicit N/A;
  empirical scarcity remains inconclusive.
- Source qualification and applied effects remain separate; no whole-cycle
  lockout, missing eligibility or false listening counters are allowed.

Independent read-only conceptual review supported this as a coverage-slot-derived
proposal with the above qualifications. It has not had a final implementation/
statistical-design review and has not been put to the user as an accepted rule.

## Smaller next route: also not accepted

Recommended candidate starting point after M1 repairs: matched-snapshot decision
pilot using A/B/uniform/weights-only/oldest-first (five existing methods, no deck).
Two mature coverage states (mixed claims; near completion with c2 claims open),
three existing preference shares, two sizes2429/10000,200 paired queue seeds:
**12000 total generated queues**, not12000 long listening histories.

Existing-v1 projection: about22 minutes generation plus4 minutes JSON encoding,
about670 MiB compressed queue records (16.3 GiB if JSON left uncompressed).
Setup, new routing/v2 behavior, RNG tapes, compression, disk I/O and analysis are
unmeasured. A proposed60-minute/2-GiB stop envelope is not yet authorized and is
not a promise of completion. It cannot establish long-run p99/max waits, all30
settings, enjoyment or full06 validation. Targeted long-history cases still need
a useful bounded design/cost, or an exact faster simulator/evidence redesign
would be needed before reviving the full campaign.

The old proposed15-minute M2 cost pilot and the new60-minute snapshot pilot
must be reconciled into one useful next step. Do not automatically authorize
both or implement the full campaign machinery merely to measure its cost.

## Next actions in the fresh chat

1. Explain the cost finding simply. Stop offering28000 versus70000 as a justified
   choice: both old long-history scopes need redesign.
2. Present the wanted-return criterion as a recommendation with its concrete
   product tradeoff. Get relevant acceptance or revise it; do not ask the user
   to invent percentages/statistical machinery.
3. Agree a useful bounded next testing scope. Keep correctness separate from
   provisional engineering comparisons and full validation claims. Explain
   exactly what the smaller pilot can and cannot decide; do not imply it fulfils06.
4. Reconcile one active spec/schema/example and10/12/21 handoff. Current av/2
   manifest still contains the **unapproved**184-scenario/70000-logical-unit
   design and null campaign allowance. Do not read structural schema validity
   as resource or execution approval. A scoped amendment to06 is required if
   its mandatory matrix/evidence rules are changed or deferred.
5. Run appropriate document/schema/arithmetic checks. Final shared-contract
   review when scope is stable; then close18 only after its remaining criteria
   and scope decisions. Suggest10.M1 and12 under separate implementation requests.

No new Wayfinder tickets without telling Kirill first. No staging/commit/push
requested. Preserve other uncommitted work and use background/headless tools.

## Review and workspace provenance

The repo started with extensive dirty/untracked completed ticket15-17 and
planning work; no product edits in this ticket. Ticket11 was concurrently
completed in another chat. This chat edited planning/spec files, added schema/
example/cost JSON, and updated durable guidance. Do not reset/revert or attribute
all `git diff` to this task. Read `git status` again before edits.

An earlier full two-axis review of the pinned av/2 proposal passed after four
repairs: product-conforming candidate eligibility; observed campaign maximum
rather than mean maxima; structural versus empirical N/A; and linked routing-
world pair groups. Review copies are under
`C:/Users/dream/AppData/Local/Temp/music-ticket18-av2-review-krru4du_` (including
`recheck/`). Later deck removal, value audit and latest criteria/cost proposal
are not covered by that old whole-target pass. Use the current docs as authority
and perform a new scoped final review after the next acceptance decisions.

Durable preferences were updated in-place in
`C:/Users/dream/.agents/AGENTS.md`: check prior answers; justify every user option;
and test value/early challenge of inherited scope. Codex/ZCode paths remain hard
links with identical content. Do not create another personal preference source.

## Suggested first message in the new chat

> Continue ticket18 from `handoffs/20261130-ticket-18-criteria-cost-handoff.md`.
> Settle the decision criteria and a practical, useful test scope using the cost
> evidence. Preserve the recorded product decisions. Do not implement or run the
> old campaign; bring only genuinely unresolved consequential choices to me.
