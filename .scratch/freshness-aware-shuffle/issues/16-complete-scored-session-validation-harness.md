# Complete the Scored-Session Validation Harness

Delivery lane: GLM execution
Readiness: complete; historical work, no action requested
User participation: No action requested; execution is complete

Type: task
Status: resolved
Blocked by: 09, 13

## Follow-up ownership after the 2026-11-29 redesign

This ticket remains complete. No genuine listening on Windows is required.
Ticket 10 covers automated validation; 19-21 deliver the usable phone app first.
The future study is planned in 22, built in 27, approved for launch in 28,
performed in 23 and analysed in 24. Do not treat the old hardcoded B/weights-only
protocol as an already selected phone experiment.

The baseline decision belongs to 18/10/28. The phone timing clue belongs to
22/27/28. Windows migration is conditional on approved live desktop use/import
in 11; a fresh Android database does not require it. Preserve the completed
harness and its historical limitations rather than reopening this ticket.

## Question

Can the Windows prototype isolate genuine validation evidence from automated
tests and conduct the agreed randomized, balanced, label-hidden crossover study
with scoreable session boundaries, validity checks, context, questionnaires,
block choices, exclusions, and algorithm reveal?

## Comments

Surfaced by the evidence-readiness audit in
[Run Real-Library Validation](https://github.com/CatTypedThis/freshness-aware-music-shuffle/issues/1). The current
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

## Answer

Yes. The prototype's **Study** tab now carries the whole blinded protocol, and
every suite, including a real headless-browser run of the participant flow,
passes on disposable state. This resolves the harness only. It does not run the
listening study, does not evaluate the listening gate, and leaves
[Run Real-Library Validation](https://github.com/CatTypedThis/freshness-aware-music-shuffle/issues/1) open.

### How each minimum is met

| Minimum | Implementation |
|---|---|
| Isolated testing epoch and data store | A separate append-only, hash-chained `scored_study.db`, bound to one usage-journal epoch. The evidence class is a property of the data directory: only the live `prototype/data` records genuine evidence, and a synthetic store can never be reopened as genuine. Every suite boots a disposable instance. |
| Six balanced randomized blocks, assignment hidden | One recorded seed, generated before the first session and never regenerated: six blocks of three, each a random permutation of the three behaviors, with an optional two-block extension. A session shows only a neutral code such as `Q01`. |
| Complete session record | Start and end, protocol version, block, slot, blind code, context, output, interruptions, restarts and validity on the chain; the actual algorithm only in the reveal record. |
| 45-minute / 10-qualifying-listen rule | Enforced exactly: a session counts once it spans 45 minutes of wall clock or has 10 distinct qualifying listened tracks. Invalid, excluded and unscorable sessions are replaced in the same slot. |
| Ratings, favorite balance, too-soon repeat, note, everyday-use choice | Five seven-point ratings, a bipolar favorite balance, a too-soon repeat answer with an optional implicated track, an optional note, and the label-hidden block choice that seals the block. |
| Exclusions before reveal, immutable corrections | Enforced server-side. A correction or exclusion is an appended event; the original answers stay readable. An excluded session's answers are closed as well. |
| Linkage to scored and shuffle session | Every journal event inside a session carries `scored_session_id`; playback events also carry `shuffle_session_id` and the queue revision, and each is anchored on the study chain. |
| Scorecard and replayable export | A zip with the scorecard, raw study and usage events, track snapshots and checksums. No audio, no file paths. `study_export.verify_package` replays a package on its own. |

### Blinding across exports

An assignment record leaves the store only once every block it schedules is
revealed, for the main study and for the extension separately. Revealing block
1 exports neither the seed nor the schedule of blocks 2 to 6. The verifier
reads which blocks are still withheld from the hash chain, never from the
package's unauthenticated design file, so a package cannot drop a schedule or
clear the manifest flag to switch the assignment checks off.

### Decisions recorded in the implementation

These were choices the ticket left open. Each is written into the protocol, and
changing one changes the protocol fingerprint, so a study would be set up anew.

1. **Baseline arm.** `weights_only` stands in for the "strongest practical
   baseline", which the standard names only by role. If the simulation gate
   picks another baseline, the study must be preregistered again.
2. **Reveal is per block**, only after the label-hidden everyday-use choice.
3. **An excluded session stays blinded** until its block is revealed, because
   its replacement runs the same arm. The replacement re-runs the same slot
   under a new blind code.
4. **"Lasts 45 minutes" is the wall-clock span**, pauses included. An
   invalidating interruption or a technical failure is a declared exclusion,
   not an automatic rule.
5. **After an invalidating interruption or a mid-session restart**, the
   listener keeps or excludes the session before rating it. Both choices are
   journaled.
6. **A qualifying listened track is a distinct track** with a system-recorded
   `listened` transition linked to the session.
7. **The rating form waits for the keep-or-exclude decision**, so answers
   filled in beforehand cannot be wiped when the view redraws.
8. **The extension is supported but never triggered automatically.** It adds
   two balanced blocks and is preregistered only after all six main blocks are
   revealed.
9. **The scorecard is descriptive.** It does not evaluate the listening gate.

### Verification

Run from `prototype/`; every suite uses a disposable instance.

| Suite | Result |
|---|---|
| `study_harness_test.py` | 480 passed, 0 failed |
| `evidence_path_test.py` | 316 passed, 0 failed |
| `study_ui_check.py` (headless Edge) | whole participant flow, 0 failed |
| `study_ui_shim_check.py` (no browser) | 0 failed |
| `journal_migration_test.py` | 36 passed, 0 failed |
| `persistence_test.py` | 20 passed, 0 failed |
| `layout_regression_test.py` | 7 passed, 0 failed |
| `ticket15_regression_test.py` | 5 passed, 0 failed |
| `e2e_flow_test.py` | 40 passed, 0 failed |
| `server_smoke.py`, `smoke_test.py` | all checks passed |

The real-library suites scan the 2,429-track library read-only. The live
`app_state.json` and `usage_journal.db` were byte-identical before and after.

### Known limits

- **The study chain is unkeyed and resealable.** `verify_package` reports that a
  package is self-consistent, not that it is authentic. A forger who rebuilds
  the chain can remove a block's reveal events and drop that schedule; the
  verifier then prints a "not compared" note.
- **Comparison outside sessions.** Between a blinded session and its reveal the
  listener can shuffle named behaviors and compare. The player's own mode
  selector names the behaviors throughout. Both are inherent to a
  single-listener design on one player.
- **Latency side channel, not measured.** Candidate B takes longer to generate
  a queue than Fresh Uniform, so a listener timing the Shuffle response could
  infer the behavior. A fixed minimum response time for study shuffles would
  close it.
- **`meaningful_exposure` on an already listened track** fires by the existing
  listening rule, though the glossary says "not yet a listened track". The
  replay mirrors the code and the scorecard reports the count as recorded.
- **No block-choice correction in the view.** The server allows correcting the
  everyday-use choice until the reveal; the Study view does not offer it.
- **Export before any study exists** answers 500 instead of 404.
- **A session the round-2 build already demoted stays unscorable**, because
  its demotion is an appended event. This matters only for data opened by that
  intermediate build.
