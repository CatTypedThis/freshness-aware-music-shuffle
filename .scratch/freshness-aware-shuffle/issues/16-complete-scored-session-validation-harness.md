# Complete the Scored-Session Validation Harness

Type: task
Status: open
Blocked by: 09, 13

## Question

Can the Windows prototype isolate genuine validation evidence from automated
tests and conduct the agreed randomized, balanced, label-hidden crossover study
with scoreable session boundaries, validity checks, context, questionnaires,
block choices, exclusions, and algorithm reveal?

## Comments

Surfaced by the evidence-readiness audit in
[Run Real-Library Validation](10-run-real-library-validation.md). The current
prototype can play blinded queues and journal queue/playback activity, but the
default journal mixes automated test traffic with real use and does not yet
record the scored-study feedback events required by
[Define the Observability and Usage-Event Contract](13-define-observability-and-usage-event-contract.md).

The harness must, at minimum:

- use an isolated testing epoch/data store that smoke and E2E tests cannot
  mutate;
- preregister six balanced randomized blocks over Candidate B, the strongest
  practical baseline, and Fresh Uniform without exposing the assignment;
- record scored-session start/end, protocol version, block, visible blind code,
  actual algorithm/version, context, device/output, interruptions, and validity;
- enforce or report the 45-minute/10-qualifying-listened-track validity rule;
- capture all seven-point ratings, Favorite balance, too-soon-repeat response,
  optional implicated track and note, and the block-level everyday-use choice;
- declare exclusions before algorithm reveal and preserve immutable corrections;
- explicitly associate every applicable playback event with the scored session
  and shuffle session; and
- generate a human-readable scorecard plus replayable raw export without
  modifying or copying audio files.
