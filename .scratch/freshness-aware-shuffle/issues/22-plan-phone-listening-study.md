# Design the Optional Phone Listening Study

Type: planning
Status: open
Delivery lane: Planning: user participation
User participation: Choose an acceptable feedback effort and process
Readiness: blocked until the first app and optional feedback can be reviewed
Blocked by: 20, 21
Produces: approved `specs/phone-study.md` or explicit deferral; any amendment to 06
Next step: 27 if approved; 28 after the build and quantitative results

## Objective and existing standard

Design a meaningful comparison without interfering with normal listening. Start
from real experience with the app. Kirill confirmed optional feedback first and
formal-study planning later on 2026-11-29. The first useful app does not depend
on a formal study.

06 currently specifies six balanced blocks, 18 valid sessions, hidden assignments,
session ratings and block choices. A session qualifies after 45 minutes of
wall-clock span OR 10 distinct qualifying listened tracks. The rating is about
a listening session, not each track. This standard remains until explicitly
amended. It is not a mandatory condition for ordinary playback.

## Options to explain with concrete examples

1. Retain the existing method as a separate opt-in workflow. Explain session
   start/end, feedback effort, replacements and skipped feedback.
2. Use a smaller exploratory phone pilot before deciding on a confirmatory study.
   Explain what it can show and why it cannot claim the old gate passed.
3. Redesign the formal method for less feedback burden. Define assignment,
   response timing, missing-data bias, minimum evidence and supported claims.
   Research primary methods where needed. Do not lower targets just to show completion.

Prepare a recommendation and meaningful reasons to choose another route. Kirill
need not design an experiment from technical labels alone.

## Decisions and deliverables

- Input from 11, 2026-11-29: Kirill requested encouragement to experience multiple
  algorithms while gathering data. 11 now approves indicator-only exploration/1,
  10-distinct initial and 3-qualifying-date broader checkpoints, optional queue
  feedback and encounter-linked skip reasons, with explicit choose/arm only.
  These are not scored sessions, a new confirmatory method or independent samples.
  11 decides the ordinary interaction and release scope. Guided ordinary use is
  exploratory unless an approved formal method establishes otherwise. Preserve
  global listening history across modes and explicitly address carryover from
  prior algorithms in assignment/analysis. Queue appearance is distinct from
  listening; fresh uniform remains uniform. A skip plus repeat context does not
  establish whether the reason was repetition, mood or something else. Obtain
  subjective reasons only through optional approved feedback, never inference.
- Agree acceptable session-level effort with sample questions/screens. No forced
  per-track rating, intrusive interruption or required feedback to continue audio.
  Keep ordinary optional feedback available outside the study.
- Define voluntary start/end, scale/questions, declined answers, interruptions,
  exclusions and any reminder policy. No reminders unless requested.
- Define random assignment, candidate/baseline roles, replacements, corrections,
  reveal, timing-clue policy and every hidden-label surface. Normal mode choice
  must not silently override a scored assignment.
- Define fixed phone pool, shared history, identity and allowed media changes.
  Scan the phone; do not substitute the Windows count or inventory.
- Pin app/algorithm/configuration/protocol versions. Define update handling.
  Changes in meaning get new identities; historical events remain unchanged.
- Set sample size, balance, spread, measures, thresholds, analysis, extension and
  any early stopping BEFORE confirmatory evidence is inspected.
- Define exact evidence progress: automatic records, subjective information,
  session validity, completed slots, pending answers/choices, exclusions and health.
  Keep ordinary use, collection complete and validated result separate.
- Show neutral slots/blocks while blinded. Hide true per-arm counts and identifying
  metrics until released. Optional notes/implicated tracks must not block completion
  under the existing method.
- Retain 18/6 targets only if the method is retained. Amend 06 prospectively if
  changed, with rationale and a new version. Never relabel old data.
- Decide whether friends supply exploratory feedback or separate formal studies.
  Do not pool testers into the existing single-listener design without a new policy.
- Produce screen/state examples, mobile event/progress schema, analysis rules and
  exact paths/commands/checks for 27/28/23/24.

## Completion and limits

Kirill approves a method or defers it explicitly. Update downstream tickets to
match. GLM receives rules, not permission to invent a study. The player and
optional feedback remain useful either way. Deferral means formal validation is
unperformed, not passed. Next: 27 after approval. No real study starts here.

## Gradual-use and future-tester evidence: 2026-11-30

Kirill expects longitudinal evidence to accumulate through normal use, possibly
with future testers. Start with the usable app and review that evidence when
planning the study; decide whether more collection would change a product choice.
Check consent, version/library/context differences, missing data and participant
clustering before combining contributions. Existing optional records are not
automatically a controlled comparison or formal validation pass. Direct private
contribution remains deferred in 26.
