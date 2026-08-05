# Run Real-Library Validation

Type: task
Status: open
Blocked by: 09, 16

## Question

What do the agreed metrics and several real listening sessions reveal about
the prototype's freshness, coverage, surprise, failure modes, and usability?

## Comments

### Evidence-readiness audit (2026-08-05)

The existing usage journal is not a scoreable real-listening dataset. It mixes
automated smoke and end-to-end test events into the same testing epoch, contains
no scored-session boundary or questionnaire events, and does not explicitly
attach playback checkpoint/end events to their shuffle session. Its short
playback encounters do not meet the agreed minimum of 45 minutes or 10
qualifying listened tracks, so there are currently zero valid real-listening
sessions to analyse. Treating these events as evidence would violate
[Define the Validation Standard](06-define-validation-standard.md) and
[Define the Observability and Usage-Event Contract](13-define-observability-and-usage-event-contract.md).

[Complete the Scored-Session Validation Harness](16-complete-scored-session-validation-harness.md)
must isolate validation evidence and capture the complete blinded protocol
before genuine sessions begin. No algorithm has passed or failed the
real-listening gate yet.
