# Independent review record: ticket 10, milestone M1

Change set: the new `validation/` package and the `validation/runs/` lines in
`.gitignore`, on top of HEAD `ef14c05` (working-tree mode; pre-existing
uncommitted tickets 15-17 work excluded). Two-axis review per the code-review
skill: one Standards reviewer and one Spec reviewer, run as separate read-only
agents, neither sharing the other's conclusions.

## Totals

```text
Standards: 0 blocking, 0 advisory   (16 raised in pass 1, 3 in pass 2; all resolved)
Spec:      0 blocking               (9 raised across passes 1 and 2; all resolved)
```

The gate passes on both axes.

## History

| Pass | Standards | Spec |
| --- | --- | --- |
| 1 | 6 blocking, 11 advisory: invariant tests only ran seed 0; a tautological assertion; a test name overstating its check; dead locals and fields; an evidence field reporting a refusal nothing performed | 4 blocking: reprojection used the encounter's end time; saved history applied mid-encounter lost effects; A and B over-protected coverage after position 30; the source-only claim policy was missing |
| 2 | all 16 resolved; 3 new minor (unused import, unused parameter, a redundant loop) | the 4 original triggers resolved; 5 new blocking found by deeper probing: forced fallback ran past the guard and missed attainable floors; credit carried onto a closed claim; reprojection order differed for mid-playback qualifications; removing the playing track crashed half-applied; re-add after rollover wiped history |
| 3 | not re-run (pass-2 items were mechanical) | PASS: all 9 resolved. Reviewer's own fuzzing: 37,500 generations with no floor miss, no guard violation and no fallback beyond 30; 3,000 feasibility instances where the closed form equalled the constructive oracle; 1,500 listener worlds against the replay reducer (54,815 steps) agreeing throughout |

After pass 3 three non-blocking notes were also fixed: an out-of-range queue
move no longer removes the entry before failing; the replay's encounter view
sorts its destination list; the replay refuses removing the playing entry.

## Limits of this review

- Both implementations and all tests were written by the same agent. The
  replay is independent code, not an independent derivation: its feasibility
  oracle is algebraically the same rule as the generator's. Four of the nine
  spec findings were invisible to replay for exactly that reason and were
  found only by a reviewer probing the rules directly.
- Interpretations the reviewers accepted as defensible, recorded so they can
  be challenged: saved-history application re-routes all facts before the
  cutoff (scope `all_routes`) rather than only routes whose mode changed;
  the soft recency multiplier also applies at positions 1-30; removing the
  playing track from its source pool mid-encounter is refused; a forced
  least-recent pick overrides a Candidate B reserved slot inside the guard.
- Not reviewed: the generated fixture data byte by byte; the prototype
  (unchanged by this task).
