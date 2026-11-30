# Run Automated Correctness and Scoped Snapshot Comparisons

Type: task
Status: open
Delivery lane: GLM execution
User participation: No listening; return consequential deviations to approved 18
Readiness: historical M1 and reviewed scoped-history supplement pass; 19 correctness gate cleared; M2 requires a separate request
Blocked by: none for M1; 09/15/16/17/18 resolved
Produces: M1 correctness/replay result, portable fixtures, exploratory snapshot report
Next step: 19 on a separate implementation request; M2 on a separate request; later quantitative scope by explicit amendment

## Active inputs and limits

Read [18](18-plan-automated-validation.md),
[the scoped profile](../../../specs/automated-validation-snapshot.md),
[shared semantics](../../../specs/automated-validation.md),
`specs/automated-validation.manifest.schema.json` and
`specs/automated-validation.example.json` (`av-manifest/3`).
18 was approved and closed on2026-11-30. Implement/run only after a separate
request; no executed correctness or comparison result exists from planning.

Preserve the existing dirty checkout, including completed 15-17 work. Use
05/06/07, CONTEXT, 13's records, 16's replay/evidence seams and 17's isolation.
The active profile supersedes the old 184-scenario/70000-unit plan, 15-minute
cost pilot, full runner, proxy and screen/holdout as initial deliverables.
Full validation remains deferred, not passed or cancelled. No deck is required.
Do not build the old campaign to complete this scoped task.

## M1: correctness and portable replay

First integrated slice: real shuffle/listening -> isolated simulated playback
including partial exposure -> save -> fresh-process independent replay -> equal
queue, listening state and transitions. Complete this before expanding tests.

Then satisfy consolidated spec sections 3 and 9: A/B/uniform applicability,
unique stable queues, feasible floors and necessary relaxations, recency,
preferences, duplicate edits, countable delivery, seeks/short-track completion,
clocks, membership/cycles, routing and original-source effects, explicit
exceptions, future-only changes and saved-history application. Independent
replay must not simply call the production transition function. Failures block
M1; preserve minimal reproducers and version repairs. Changes to settled product
rules return to planning. Genuine-store migration is not authorized.

Portable outputs under `validation/fixtures/portable-v3/` include exact inputs,
portable draws, operations, numeric tolerances, full expected orders/state and
hash index. A Python seed alone is insufficient. Result:
`validation/runs/<run-id>/m1.json`, with assertion/replay/isolation/regression
results and quantitative/listening both `not_run`. Required independent review
of shared rule/replay changes follows the code-review skill.

Passing M1 plus approved 12 and 19's other prerequisites can unblock Android;
no snapshot or full campaign result is an added Android prerequisite.

## M2: bounded exploratory snapshot comparison

After M1, check weights-only/oldest-first own rules and connect one frozen
snapshot through generation, compressed archive, fresh-process replay and
report. Expand to 2 sizes x 2 states x 3 positive-preference shares x 200 paired
seed groups x 5 methods = 12000 queues. Use only default product configuration.
Fixture construction, pairing, computation and claims follow the scoped profile.
No proxy implementation, parameter search or long trajectory is required.

The approved single M2 allowance is 60 aggregate active wall minutes, one worker,
2 GiB process-tree RSS and 2 GiB total evidence, with 4 GiB free before starting.
Setup, connected check, retries, compression, analysis and reporting count.
Stop with missing counts and incomplete evidence rather than silently reducing
scope. Resume does not reset allowances. New limits need explicit amendment.
Old-v1 generation/encoding projection is roughly 26 minutes, compressed queue
records around 670 MiB; remaining costs are unmeasured, not promised completion.

Use `validation/{runner,manifest,methods,listener,metrics,inference,replay,store}.py`,
`validation/tests/`, `validation/fixtures/portable-v3/` and
`validation/runs/<run-id>/synthetic/`. Implement the exact validate/m1/snapshot/
resume/replay/report interfaces in scoped section 6. Validate is read-only;
other actions require approved scope and an implementation/execution request.
Reject genuine stores, path aliases/escapes, live servers/endpoints and unapproved
schema versions. Runtime evidence stays outside Git.

Archive source/config/manifest/fixture hashes, portable random inputs, shared
immutable state, full queue orders, diagnostics, raw metric observations,
resource counters, failures and stop reasons in compressed atomic chunks.
Independent fresh-process replay works from archived inputs alone. Resume must
match uninterrupted hashes and count completed units only once. No algorithm
outcome or passing report is claimed by this brief.

## Report and deferred work

`snapshot.json` reports all completed/missing cells and pointwise exploratory
intervals. Apply the accepted heard-return margin, record subgroup limitations,
N/A witnesses and inconclusive cases. No validated winner/default change is
automatic. Quantitative status `not_established`, listening `not_run`, validated
false. Longitudinal return waits cannot be inferred from frozen queue positions.

Future 06 tail/robustness/parameter/full-comparator work requires a separate
versioned, actionable and costed scope within this ticket before execution.
Ordinary phone evidence can accumulate gradually and future tester data may
supplement it; neither automatically meets controlled or formal-study criteria.
22 owns later study planning, 28 launch and 23-25 collection/analysis/default.
The strongest practical study comparator remains undecided until relevant
comparisons exist. This task cannot mark full quantitative 10 complete merely
because M1 and the snapshot milestone finish.

12 owns phone storage/retention decisions before persistence/evidence build;
20/21 verify them, 26 handles later contribution. Those choices do not block
this isolated synthetic scope. No new tickets, product port, campaign or upload
are authorized here.

## M1 record (2026-11-30)

M1 is implemented and passes. The v2 engine lives in the new `validation/`
package; the Windows prototype still runs v1 as a historical reader and was
not changed. Result: `validation/runs/av3-m1/m1.json`, `contract_status: pass`,
`quantitative_status` and `listening_status` both `not_run`, `validated: false`.
Nothing is committed; the work sits uncommitted on `main` over `ef14c05`.

- Correctness: 158 contract tests, 1,152 applicable assertions, 0 failures.
  26 portable fixtures under `validation/fixtures/portable-v2/` (994 actions)
  with a SHA-256 index; `python -m validation.replay --all` agrees in a fresh
  process. Source tree `76f2282e52dfadcf...`, spec `b69b3e8308309bd8...`.
- Isolation: no socket events, no opens under `prototype/data`, no prototype
  modules loaded; `validate` is read-only and `m1` needs `--execute`.
- Regression: the seven prototype suites pass; the live journal's size and
  mtime are unchanged.
- Review: two-axis, Standards and Spec, both at zero blocking after three
  passes. Record: `validation/runs/av3-m1/independent-review.md`. Nine spec
  defects were found and fixed, four of them invisible to replay because the
  replay shares the same rules. Interpretations the reviewers accepted are
  listed there and can be challenged.
- Implemented beyond A/B/uniform because section 9 required it: the
  source-only claim policy. Weights-only and oldest-first run as recorded
  fixtures only; their formal own-rule checks stay with M2.
- Not done: M2 (snapshot, resume, report, metrics, inference), the proxy, the
  full 06 matrix. `validation/runs/` is git-ignored.

Decision for Kirill: whether to commit this as a checkpoint. Suggested next:
12, then 19 can start from this engine.

## Ticket 12 handoff audit: scoped-history supplement pending

Current source is committed at the ticket-12 baseline 020ef40; the uncommitted
notes above describe the historical M1 run, not today's worktree. The saved M1
pass/review remains historical evidence. During 12 source inspection, a gap was
found against approved specs/automated-validation.md section 3: World._shadow
rebuilds all old routes under the current policy, so applying saved history to
one route can rewrite an unrelated route's earlier future-only effects.

No engine change is authorized by the ticket-12 specification task. A separate
focused request in 10 must repair scoped route/range replay, add a mixed-policy
unrelated-route fixture and independently review the result before 19 ports that
behavior. See [execution contract section 1](../../../specs/android-execution.md#1-baseline-decisions-and-known-prerequisites)
for the exact reproducer/expected invariants and supplemental result contract.
Preserve original source qualification facts/times, unrelated/direct effects,
outside-range policy epochs, active queue order and idempotency. Keep old M1
evidence; version any changed portable interface and publish the supplement.
M2/full quantitative work remains a separate request, not a new Android gate.

## Scoped-history supplemental M1 result (2026-11-30)

The focused repair requested after ticket 12 is complete. Ticket 10 remains open.
M2, full quantitative work, Android implementation and genuine-data migration
were not performed. Preserve the historical M1 result/review above unchanged.

- Result: `validation/runs/av3-m1-scoped-history/m1.json`, contract_status `pass`.
  171 contract tests, 1205 applicable test/action checks, zero failures;
  28 portable-v3/1 fixtures, fresh-process independent replay exit 0.
- listening/3 checked policy operations record canonical source/destination pairs
  and half-open saved source-fact action range [start_seq, end_seq), bounded by
  cutoff. Omitted scope selects only effective route changes; explicit scope
  permits unchanged-setting reapplication. Source facts retain encounter policy,
  epoch and original times; scoped overlays replay in original order. Unselected
  destination pools remain byte-identical. Ordered direct-credit increments
  preserve tombstones and changed cycles; imports reset credit chronologically.
  Existing queue order/hashes remain unchanged, including across reload/repeat.
- Portable scoped-history-epochs and scoped-history-credit cover the Sleep to
  All Songs / Workout to Favourites reproducer, enable/disable, explicit exceptions,
  mixed future-only epochs, bounded range, direct effects/credit, reload and repeat.
  The initial three hand tests failed before repair for the expected causes.
- Independent Standards/Spec review passed. Spec found two additional blockers:
  removed-member tombstone credit and later direct credit after an imported cycle
  was removed. Both were fixed, regression-covered and independently rechecked.
  Final totals: Standards 0 blocking/0 advisory; Spec 0 blocking. Record:
  `validation/runs/av3-m1-scoped-history/independent-review.md`.
- Final isolation: zero core socket events, genuine-store opens or prototype
  imports. Seven prototype suites passed from a temporary source-only copy with
  generated WAVs; genuine store size/mtime stayed unchanged. A superseded initial
  legacy regression run read genuine-store fingerprints without writes; the
  isolation gap and correction are disclosed in the independent review record.
- Historical validation/runs/av3-m1 and all 26 portable-v2 fixtures are preserved;
  the independent legacy reader still replays them. The new index/interface lives
  in validation/fixtures/portable-v3. Missing/unknown fixture versions are refused.
  Historical listening/2 manifests validate but cannot execute listening/3.
  Android handoff contracts now consume the new supplement and fixture version.
- Source SHA256 `e968dfd76368eb439243a51d7cd135ad45238d95ce99e03e1e4303ec6a739d00`;
  spec SHA256 `85c36ac4299134d5e174a6699437076ab6841da6fc6c4c56374145943754590c`. Runtime evidence is git-ignored.
  Quantitative/listening both not_run, validated false. No commit or push.

**19 correctness prerequisite: cleared.** Ticket 12 is resolved and the focused
M1 supplement passes its independent review/replay gate. Next: separately request
19's connected Android tracer, beginning with CheckOnly/environment proof and the
28-fixture handoff. Android tools/build/device checks remain unperformed here;
M2/full comparisons are not a prerequisite. Ticket 10 stays open for deferred scope.
