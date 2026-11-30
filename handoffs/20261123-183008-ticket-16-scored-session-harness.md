# Handoff: ticket 16, "Complete the Scored-Session Validation Harness"

Written 2026-11-23 18:35 (+08:00) at the user's request, right after the user
interrupted the work mid-task. Everything below is the state of the working
tree at that moment.

Repo: `G:\Music Shuffle App`. Branch `main`, HEAD `ef14c05`. Nothing is staged,
nothing was committed by this task, nothing was pushed. A remote named
`origin` exists: do not push.

## 1. Objective

Implement ticket 16,
`.scratch/freshness-aware-shuffle/issues/16-complete-scored-session-validation-harness.md`,
in the Windows validation prototype under `prototype/`: a label-hidden,
randomized, balanced crossover study that keeps genuine evidence apart from
automated tests and captures the whole blinded protocol.

The user's brief set the rules below. The next agent will not see the original
prompt, so they are repeated here.

- Work autonomously. Never conduct or fabricate genuine listening-study results.
- Never mark real-library validation (ticket 10) complete. Never claim any
  algorithm passed the listening gate.
- Preserve the pre-existing uncommitted work (ticket 17 plus a
  listening-progress meter). Never discard, overwrite, or commit unrelated work.
- Keep the participant flow understandable. Free dependencies only, preferably
  the existing stack (Python stdlib, mutagen, plain HTML/CSS/JS).
- The final report must give: what changed and why; tests run and their actual
  results; remaining limitations or unresolved decisions; a short review guide
  naming the evidence-sensitive code paths for an independent GPT review.
- If a preview is run: background, isolated state, a clickable localhost link,
  no foreground browser.

Critical correctness requirements from the brief (the acceptance bar):

1. Tests and previews use disposable isolated data stores. Never mutate the
   live listening state or journal. Never use the live server as a test target.
2. Synthetic sessions are clearly identified and excluded from genuine evidence.
3. The specified balanced randomized blocks and comparison conditions, exactly.
4. Blinding holds across screens, API responses, exports, and errors until the
   protocol permits reveal. Authoritative assignments are stored separately
   from participant-visible representations.
5. The exact session-validity rule, including interruption and
   qualifying-listen semantics. No simpler proxy.
6. Applicable playback events are linked to both the scored session and the
   shuffle session.
7. All ratings, context, block choices, exclusions, and reveal events captured.
8. Append-only audit trail. Corrections never silently rewrite evidence.
   Exclusions precede reveal.
9. Recovery from restart without losing assignments, completed feedback, or
   session state.
10. Never modify or copy music files.

## 2. Status at a glance

| Area | State | Evidence |
|---|---|---|
| Backend harness | Written and working on fresh data | `study_harness_test.py`: 349 passed, 0 failed on its last full run |
| Live upgrade path | **Broken, confirmed** | Old-schema journal fails to open (section 10, defect A) |
| Frontend Study view | Written, never completed a browser run | `node --check` passes only |
| Existing regression suites | Not run since the changes | Section 7 |
| Browser check | Interrupted by the user, outcome unknown | Section 7 |
| `server_smoke.py` isolation | Not done. Do not run it | Section 3 |
| Preview | Not launched | Section 12 |
| Docs, ticket 16 answer, map pointer | Not done | Section 12 |
| `code-review` skill | Not run | Section 12 |
| Commit | None, by decision | Section 11 |

## 3. Read this before touching anything

**A. Do not start the live server from this working tree yet.** The new journal
code raises `sqlite3.OperationalError: no such column: scored_session_id` on any
journal created before this task, which includes the live
`prototype/data/usage_journal.db`. This was confirmed in a temp folder, never
against the live file. By reading the code, nothing is written before the
failing statement and the live journal is already in WAL mode, so the live file
should be untouched even by a failed start. That was not verified against the
live file and must not be. Fix: section 10, defect A.

**B. Do not run `prototype/server_smoke.py`.** It is unchanged and still opens
the live data directory (`prototype/data`) and creates a "Smoke" pool there. It
predates this task. Convert it to `test_harness.boot_isolated_server` first.

**C. Never open `prototype/data` from a test.** `AppState.__init__` now refuses
the live data directory when the environment variable
`MUSIC_SHUFFLE_TEST_PROCESS` is set, and `study_test_support.py` sets it on
import. `test_harness.py` (ticket 17, untracked, not edited by this task) does
not set it yet.

**D. Live files, to prove nothing was touched.** Both were byte-identical at
the start, after every test run, and at the end of this session:

- `prototype/data/app_state.json`: sha256 `9ea65fe4fa802572540fe57c15051e127c99fea4c9d5c6325a86c6feb61fec34`, 1,785,878 bytes
- `prototype/data/usage_journal.db`: sha256 `ae8b18999a08e947ff9e4e22182921c6abcfd7c46f95ee0d613d373d3addb5df`, 12,709,888 bytes

No server was listening on port 8765 during the session. Re-check these hashes
with `sha256sum prototype/data/*` before and after any further work.

**E. The user interrupted the browser check.** `study_ui_check.py` launches
headless Edge with a temporary profile and a localhost debugging port. It ran
from about 18:24 to 18:27 and was then stopped by the user. No output was
captured. The reason for the interruption is not known. Ask before running it
again.

**F. After defect A is fixed**, the first start of the live server will apply
an additive migration to the live journal: one nullable column and one index.
No stored event is rewritten, but the file's bytes will change. That is by
design. Tell the user before it happens.

## 4. Implementation contract and recorded assumptions

The contract was given to the user in the conversation and exists in no file
other than this one. It should go into the ticket 16 answer when that is
written.

### 4.1 Acceptance criteria and how each is met

| # | Criterion (ticket 16, "at minimum") | Implementation |
|---|---|---|
| 1 | Isolated testing epoch and data store | Scored evidence lives in a separate append-only `scored_study.db` with its own study id, gap-free sequence, and hash chain. Each session is bound to one usage-journal epoch and an explicit sequence window. Tests and previews use temp stores. |
| 2 | Six preregistered balanced randomized blocks | 6 blocks x 3 arms. Each block is a random permutation. One recorded seed, generated before the first session, never regenerated. |
| 3 | Complete session record | Start and end, protocol version, block, slot, blind code, actual algorithm and version (authoritative side only), context, output, interruptions, validity. |
| 4 | 45-minute / 10-qualifying-listen rule | Span of 45 minutes or more OR 10 or more qualifying listened tracks. Enforced: only valid rated sessions count. |
| 5 | Feedback | Five 1-to-7 ratings, bipolar favorite balance, too-soon yes/no with an optional implicated track, optional note, block-level everyday-use choice. |
| 6 | Exclusions before reveal, immutable corrections | Enforced server-side. |
| 7 | Linkage to scored and shuffle session | Every journal event inside a session carries `scored_session_id`. Every playback event also carries `shuffle_session_id` and `queue_revision`. The study chain anchors each linked event's hash. |
| 8 | Scorecard and replayable raw export | Zip with manifest, checksums, study events, per-session journal events, track snapshots, scorecard. No audio, no file paths, blinding-aware. |

### 4.2 Ambiguities and the conservative reading that was implemented

These are assumptions. Each is recorded here and should be confirmed by the
user or written into the ticket.

1. **"Strongest practical baseline" is never named in any spec.** Implemented
   as `weights_only`, by elimination: `oldest_first` is a diagnostic extreme,
   Candidate A is a candidate, and the persistent-deck and best-of-several
   baselines from ticket 06 are not implemented. Arm ids and versions are
   pinned at preregistration.
2. **Reveal is per block, only after the block choice.** Ticket 06 says hide
   labels until ratings are submitted, and also requires a label-hidden block
   choice. The stricter of the two governs.
3. **An excluded session stays blinded until its block is revealed.** Its
   replacement runs the same arm, so unblinding it early would unblind the
   replacement.
4. **A replacement re-runs the same slot** with a new blind code.
5. **"Lasts 45 minutes" is the wall-clock span from start to end, pauses
   included.** Invalidation by technical failure or unavoidable interruption is
   a declared exclusion, not an automatic rule.
6. **An explicit decision after an invalidating interruption or a mid-session
   restart.** The session cannot be rated until the listener excludes it or
   keeps it. Both choices are journaled.
7. **A qualifying listened track is a distinct track with a system-recorded
   `listened` transition linked to the session.** The existing listening
   semantics in `listening.py` were not changed.
8. **Clock cross-check.** In a single-run session, if wall-clock span and
   in-app monotonic time differ by more than 60 s, the duration clause is not
   accepted. The listens clause still is.
9. **Ratings are integers 1 to 7. Favorite balance is -3 to +3, 0 neutral.**
   Anchors are part of the protocol definition.
10. **Submitting the block choice seals the block.** No correction or exclusion
    after that, and none after reveal.
11. **Blind codes are unique neutral labels per attempt** (`Q01`, `Q02`, ...).
    There is no reusable code-to-behavior mapping. The legacy fixed codes
    (`Mode S` and so on in `shuffle.BLINDED_CODES`) are not used by the study.
12. **The algorithm key is absent, not null, in participant views before
    reveal.**
13. **Arm names appear on the set-up screen only, before any session exists.**
14. **The extension is supported but never triggered automatically.** It adds
    two more balanced blocks (six sessions, two per arm), preregistered only
    after all six main blocks are revealed.
15. **Pacing (at least two weeks) is reported, never enforced.**
16. **The scorecard is descriptive. It does not evaluate the listening gate.**
17. **Evidence class is a property of the store.** `genuine` only for the live
    data directory or an explicit request. A synthetic store can never be
    reopened as genuine. The store's own stamp wins over the process's.
    `origin` records `test`, `server`, or `programmatic`.
18. **No practice sessions inside a genuine store.** Practice happens in a
    separate synthetic instance.

## 5. What exists now

### 5.1 New files (all untracked)

| File | Lines | Purpose |
|---|---|---|
| `prototype/app/clock.py` | 20 | Clock seam (`SystemClock`). Tests inject `FakeClock`. |
| `prototype/app/study_protocol.py` | 193 | Protocol constants, `generate_schedule`, `assess_validity`, `validate_answers`, `protocol_fingerprint`. Pure. |
| `prototype/app/study_store.py` | 243 | Append-only SQLite store. Triggers refuse UPDATE and DELETE. Hash chain. Authoritative metadata kept under separate keys. |
| `prototype/app/study_replay.py` | 179 | `summarize` and `replay_transitions`: re-derives threshold transitions from raw events. Pure. |
| `prototype/app/study.py` | 1,588 | The harness: lifecycle, validity, feedback, ordering, blinding, linkage, views, export material. |
| `prototype/app/study_export.py` | 593 | `build_package`, `render_scorecard`, `verify_package` (the independent replay verifier). |
| `prototype/app/static/study.js` | 843 | The Study view. Renders only. Contains no behavior name. |
| `prototype/app/static/study.css` | 358 | Styles for the Study view. |
| `prototype/study_test_support.py` | 326 | Test fixtures: ephemeral port, temp data dir, fake 60-track library, `FakeClock`, live-data fingerprint. |
| `prototype/study_harness_test.py` | 1,346 | The backend suite, 11 cases plus a live-data proof. |
| `prototype/study_ui_check.py` | 73 | Launcher for the browser check. |
| `prototype/study_ui_check.mjs` | 346 | Drives the real UI in headless Edge over the DevTools protocol. |

### 5.2 Files edited by this task

Clean in git before the task:

- `prototype/app/journal.py`: nullable `scored_session_id` column with an
  additive migration, linkage context, write-failure hook, `on_append` hook,
  `row_hash`, `COLUMNS`, `exclusive()`, new queries. Playback recorders now
  accept `shuffle_session_id` and `queue_revision`. `record_shuffle_requested`
  accepts `pool_track_count` and `pool_snapshot_sha256`. `all_events()` now
  returns every column plus `payload_text`.
- `prototype/app/listening.py`: `Encounter` gained `shuffle_session_id` and
  `queue_revision`. No logic change.
- `prototype/app/state.py`: `AppState(data_dir, library_root, evidence_class,
  origin, clock)`. Builds the harness, wires the hooks, `guard_live_data_dir`,
  `public_journal_events`, `shuffle(..., algorithm=, track_ids=, blind_code=)`,
  blinded `now_playing`.

Already carrying the user's uncommitted work (edits are additive and sit in
different places from those hunks):

- `prototype/app/server.py`: study routes, `_study` safe-error wrapper,
  `_guarded` safety net, blinded `/api/state`, `_shuffle_response`,
  `_arm_response`.
- `prototype/app/static/app.js`: nav hook for the Study tab, `endActiveEncounter`,
  study-aware Shuffle, queue-click and pool-Shuffle changes.
- `prototype/app/static/index.html`: one nav button, one stylesheet link, one
  `section#view-study`, one hint span, one script tag.

### 5.3 Architecture in one page

- **Usage journal** (`usage_journal.db`, existing): still authoritative for
  playback, queue, and shuffle evidence. During a scored session every event
  is tagged with the scored session id.
- **Study store** (`scored_study.db`, new, created only when a study is
  preregistered): authoritative for the study. Tables `study_meta` and
  `study_events`. Metadata keys `study` and `pool_snapshot` are
  participant-safe. Keys `authoritative` and `authoritative_extension` hold the
  seed and the schedule. The latter are read only in three places: queue
  generation for a slot, `reveal_block`, and `export_bundle` when every session
  is revealed.
- **In-memory state** is always rebuilt by folding study events (`_apply`).
  There are no mutable rows.
- **Lock order** is command lock, then journal lock, then store lock. The
  journal callback never takes the command lock.
- **Study store event types:** `study_preregistered`, `study_extended`,
  `study_operation_rejected`, `evidence_integrity_failure`, `session_started`,
  `session_shuffle_linked`, `session_resumed`, `session_interruption`,
  `session_kept`, `session_track_baseline`, `usage_event_anchored`,
  `session_unscorable`, `session_ended`, `questionnaire_shown`,
  `feedback_submitted`, `feedback_skipped`, `feedback_corrected`,
  `session_excluded`, `block_choice_submitted`, `block_choice_corrected`,
  `algorithm_revealed`.
- **Session statuses:** `active`, `awaiting_feedback`, `complete`, `invalid`,
  `excluded`, `unscorable`. A slot is done only when one attempt is `complete`.
- **Unscorable** is automatic for: a failed required journal write, a gap or an
  unlinked event in the session's journal window, a recorded queue whose
  behavior differs from the assignment, a replay mismatch, a clock anomaly
  when the listens clause is not met, or a broken study chain at or after the
  session's first event.

### 5.4 HTTP surface

Study routes answer errors as `{"error": <code>, "message": <fixed sentence>}`.
An unexpected failure answers a generic `internal_error` and is journaled
without its text.

| Method and path | Body |
|---|---|
| GET `/api/study` | Participant-safe view. Includes `protocol` (with arm names) only while no session exists. |
| POST `/api/study/preregister` | `{pool_id}` |
| POST `/api/study/extend` | `{}` |
| POST `/api/study/sessions/start` | `{context, output, output_detail}` |
| POST `/api/study/sessions/interruption` | `{kind, note}` |
| POST `/api/study/sessions/end` | `{}` |
| POST `/api/study/sessions/keep` | `{session_id, note}` |
| GET `/api/study/sessions/<id>/questionnaire` | Marks the questionnaire shown. |
| POST `/api/study/sessions/feedback` | `{session_id, answers}` |
| POST `/api/study/sessions/feedback/skip` | `{session_id, reason}` |
| POST `/api/study/sessions/feedback/correct` | `{session_id, answers, reason}` |
| POST `/api/study/sessions/exclude` | `{session_id, reason, note}` |
| POST `/api/study/blocks/choice` | `{block, chosen_session_id}` |
| POST `/api/study/blocks/choice/correct` | `{block, chosen_session_id, reason}` |
| POST `/api/study/blocks/reveal` | `{block}` |
| GET `/api/study/scorecard` | `{markdown, data}` |
| GET `/api/study/export` | Zip package. |

`answers` keys: `felt_fresh`, `pleasantly_surprising`, `too_predictable`,
`overall_enjoyment`, `would_keep_listening` (integers 1 to 7),
`favorite_balance` (integer -3 to 3), `repeated_too_soon` (bool),
`implicated_track_id` (string or null), `note` (string or null).

## 6. Behaviour changes that affect ordinary playback too

These are not limited to scored sessions. The existing regression suites have
not yet been run to confirm they are harmless (section 7).

- `shuffle()` and `go_to()` now end any open playback encounter first
  (`queue_replacement` and `manual_change`).
- `start_encounter()` ends an encounter left open by an earlier page load
  (`app_exit`).
- `/api/state` returns an empty `algorithms` list and a null
  `armed_algorithm_id` while a scored session is active.
- `/api/arm` is refused (409 `study_session_active`) during a scored session.
  `/api/shuffle` becomes a logged early reshuffle with the assigned behavior
  over the frozen pool. Another pool is refused (409 `study_pool_fixed`).
- `/api/journal/events` now withholds `shuffle_requested`, `queue_generated`,
  and `algorithm_armed` payloads of blinded sessions and drops raw payload text.
- Any route that raises now answers a JSON 500 and journals a `failure` event.
  Before, the connection was dropped with no response.
- `queue_generated` payloads gained `blind_code`.

## 7. Verification record

Run from `prototype/`.

| What | Result |
|---|---|
| `python study_harness_test.py` | Last full run: **349 passed, 0 failed**, plus the live-data proof (both live files byte-identical before and after). This run came **before** two later additive changes to the `/api/study` view (a `protocol` field when no study exists, an `integrity` field) and before any frontend file existed. Not re-run since. |
| `python layout_regression_test.py` | 7 passed, 0 failed, after the `index.html` edits. |
| `node --check` on `app.js` and `study.js` | Pass. |
| `python -m py_compile` on all changed Python modules | Pass. |
| Temp-dir probe of an old-schema journal | **Fails**, see defect A. |
| `python e2e_flow_test.py` | Not run since the changes. Scans the real library read-only into a temp data dir. Refuses port 8765. |
| `python ticket15_regression_test.py` | Not run since the changes. Same isolation as e2e. |
| `python persistence_test.py` | Not run since the changes. Fast, no library. |
| `python smoke_test.py` | Not run since the changes. Needs `MUSIC_LIBRARY_ROOT`. Temp data dirs. |
| `python server_smoke.py` | **Must not be run**, see section 3B. |
| `python study_ui_check.py` | Interrupted by the user. Outcome unknown. |

The 11 cases in `study_harness_test.py` map onto the brief:

| Brief item | Case |
|---|---|
| One complete session and export | `one complete session and export` |
| Accidental disclosure before reveal | `no disclosure before reveal` |
| Validity boundaries and interruptions | `validity boundaries`, `interruptions` |
| Assignment balance and persistence | `schedule balance and randomization`, `full study persistence and extension` |
| Session and playback linkage | `session and playback linkage` |
| Exclusions, corrections, reveal ordering | `exclusions, corrections, and reveal ordering` |
| Restart recovery | `restart recovery` |
| Integrity and synthetic marking | `integrity failures`, `synthetic marking and live guards` |
| Live state untouched | `main()` fingerprints the live dir before and after |

The disclosure case scans every recorded response body for these strings and
requires none of them before reveal: `candidate_b`, `candidate_a`,
`weights_only`, `fresh_uniform`, `oldest_first`, `Candidate`, `Weights Only`,
`Fresh Uniform`, `Oldest First`, `Mode S`, `Mode R`, `Mode K`, `Mode W`,
`Mode O`, `cov-random-slots`, `cov-adaptive-guard`, `weights-only/`,
`fresh-uniform/`, `oldest-first/`, `algorithm_version`, `config_fingerprint`,
`"seed"`. It also forces an internal error whose message contains
`candidate_b` and checks the response stays generic.

Defects the tests found and that are already fixed: playback-start events
lacked the queue revision, block-level events were dropped by an early return
so the block choice did not persist, the session view returned before adding
the revealed behavior, the scorecard hid integrity problems for unrated
sessions, a tampered store did not change session status, a clock anomaly was
missing from the recorded problems, a failed journal write dropped the
connection, and a synthetic store reported the process's evidence class.

## 8. Pre-existing uncommitted work and how to tell it apart

A snapshot taken before any edit is at
`%TEMP%\shuffle_ticket16_baseline_20261123_165249`. It holds `unstaged.patch`
(the user's hunks), `git_status_short.txt`, copies of every modified file under
`modified/`, copies of every untracked file under `untracked/`, and
`pretask_sha256_of_files_to_be_edited.txt`. Keep it until the work is committed
or reviewed.

Pre-existing and not edited by this task: `.scratch/freshness-aware-shuffle/map.md`,
`prototype/app/static/styles.css`, `prototype/e2e_flow_test.py`,
`prototype/ticket15_regression_test.py`, `prototype/test_harness.py`,
`prototype/layout_regression_test.py`, `prototype/rebuild_clean_state.py`,
`prototype/seeded_preview.py`,
`.scratch/freshness-aware-shuffle/issues/17-test-isolation-and-state-hygiene.md`,
`.scratch/server.log`.

Three files hold both the user's hunks and this task's: `server.py`, `app.js`,
`index.html`. To separate them, diff the current file against the copy under
`modified/` in the baseline. That difference is this task's work.

Attribution limits to pass to the `code-review` skill: the working tree mixes
ticket 17 and ticket 16. `study_harness_test.py` has one check that imports the
untracked `test_harness.py`.

Line endings: existing files are CRLF in the working tree and were kept that
way. New files are LF. `core.autocrlf` is `true`, so git normalizes on commit.

## 9. Findings about the live data

From a read-only inspection at the start. Nothing was modified.

- The live journal holds 1,550 events, not the 199 that issue 17 cites. The
  documented test burst is at sequence 47 to 84, inside the first server run on
  2026-08-05. The later events look like ordinary listening.
- Issue 17 says the state was rebuilt from genuine events only. One genuine
  exposure is missing from the live state: track `t_3d282fc2156f05c8143c9fa0`,
  89.5 seconds, events 89 to 98. The state file has no entry for that track.
- The backups issue 17 names, `app_state.json.bak-before-test-cleanup` and
  `usage_journal.db.bak-before-test-cleanup`, are not on disk.
- Before this task, 1,257 of 1,257 non-start playback events in the live journal
  carried no shuffle session id. That is the linkage gap ticket 10 reported.
- `.gitignore` already ignores `prototype/data/`, so `scored_study.db` will be
  ignored too.

Whether to rebuild the live state is the user's decision. Do not run
`rebuild_clean_state.py` without being asked.

## 10. Known defects and unverified areas

**A. Confirmed and blocking for live use: old-schema journals fail to open.**
In `prototype/app/journal.py`, `SCHEMA` contains
`CREATE INDEX IF NOT EXISTS idx_events_scored ON events(scored_session_id);`
and runs before `_add_scored_session_column()` adds that column. On a journal
created before this task the index statement fails. Fix: delete that one line
from `SCHEMA`. `_add_scored_session_column()` already creates the same index
after the `ALTER TABLE`, for new and old journals alike. Then add a regression
test. This probe reproduced it in a temp folder and is the test:

```python
# old schema = the CREATE TABLE and three indexes from git HEAD's journal.py
# (no scored_session_id column), plus one stored event; then:
journal = Journal(db_path)   # currently raises OperationalError
```

Any old preview data under `%TEMP%\prototype_seeded` (from `seeded_preview.py`)
has the same problem.

**B. Found by reading, not yet fixed: the correction form never renders in
`static/study.js`.** `actionCards()` renders `feedbackCard()` only for sessions
in `pending.feedback` (those awaiting a rating). A rated session is not in that
list, so clicking "Correct these answers" sets `ui.correcting`, reloads, and
nothing appears. `feedbackCard()` also only renders the questionnaire when
`session.can_rate` is true. Fix: when `ui.correcting` is set, render a card for
that session with `questionnaireForm(session, true)` when `session.can_correct`.

**C. UI gap: no way to exclude a completed session before the block choice.**
The API supports it and the HTTP test covers it. The exclusion control renders
only inside `feedbackCard()`. `reviewSection()` in the choice card lists only
"Correct these answers". Add an exclusion control there, or make the review
section render `exclusionBox()`.

**D. UX: the rating form is visible before the keep-or-exclude decision.** The
server refuses the rating until then and shows its message. Hide the form until
the session is kept or excluded.

**E. UX: invalid and unscorable sessions get no explanatory card.** They appear
only as a chip in the Blocks table and as "attempt 2, replacing..." on the start
card. The server sends the explanation in `validity`.

**F. The frontend has never completed a browser run.** Treat every screen as
unverified.

**G. `test_harness.py` does not set `MUSIC_SHUFFLE_TEST_PROCESS`**, so the
e2e and ticket-15 suites are not covered by the app-level live-directory
refusal. They rely on their own port refusal and temp dirs. One line would
close it: `os.environ.setdefault("MUSIC_SHUFFLE_TEST_PROCESS", "1")` at import.
That file is the user's uncommitted ticket 17 work, so say so if you edit it.

**H. `app/study.py` is 1,588 lines.** Views and export material could move to
their own module. Not done, to keep the diff reviewable.

## 11. Open questions and decisions for the user

1. **Confirm `weights_only` as the strongest practical baseline.** Ticket 16
   names the role, not the algorithm. If the simulation gate later picks
   another baseline, the study must be preregistered anew. Changing
   `BASELINE_ARM` changes the protocol fingerprint.
2. **Should "45 minutes" include pauses?** Implemented as wall-clock span,
   pauses included. Excluding pauses would be a stricter rule that no spec asks
   for.
3. **Should the harness evaluate the listening-gate thresholds from ticket 06?**
   Deliberately not implemented. That belongs to ticket 10.
4. **May the browser check run?** The user interrupted it. It launches headless
   Edge with a temp profile and a localhost debugging port.
5. **Commit?** Nothing is committed. The standing rule is to commit only when
   asked, and the change set is interleaved with ticket 17 hunks in three
   files. If asked: stage only ticket 16 files and hunks, never `git add -A`.
6. **Mark ticket 16 resolved?** Not done. The ticket file still says
   `Status: open`, and `map.md` has no pointer. Precedent from tickets 09, 15,
   and 17 is a `Status: resolved` line, an answer section, and a map pointer.
7. **Rebuild the live state?** See section 9. Not this task's call.
8. **Latency side channel, not mitigated.** Candidate B takes longer to
   generate a queue than Fresh Uniform. A participant timing the Shuffle
   response could infer the behavior. Not measured. A fixed minimum response
   time for study shuffles would close it.
9. **Comparison outside sessions.** Between a blinded session and its reveal
   the listener can shuffle named behaviors and compare. Ticket 08 allows names
   outside scored sessions. Inherent to the single-listener design.
10. **`meaningful_exposure` nuance, pre-existing.** `listening.py` fires it even
    for a track that is already listened. The glossary says "not yet a listened
    track". Left unchanged. The replay mirrors the code, and the scorecard
    reports the count as recorded.

## 12. Exact next actions, in order

1. **Fix defect A** in `prototype/app/journal.py` and add the old-schema
   regression test. Until then, the live server cannot start from this tree.
2. **Re-run `python study_harness_test.py`** from `prototype/`. Expect 349 or
   more passed, 0 failed, and the live-data proof. Then confirm the live hashes
   in section 3D.
3. **Fix defect B**, then C, D, and E in `static/study.js`, test-first where a
   seam exists.
4. **Ask the user about the browser check.** If allowed, run
   `python study_ui_check.py`. If not, verify the screens through the preview
   link instead and say in the report that they were not driven automatically.
5. **Run the existing suites:** `persistence_test.py`,
   `layout_regression_test.py`, `ticket15_regression_test.py`,
   `e2e_flow_test.py`, and `smoke_test.py` with `MUSIC_LIBRARY_ROOT` set. Classify
   any failure as task-caused or pre-existing with evidence.
6. **Isolate `server_smoke.py`** on `test_harness.boot_isolated_server`, then
   run it.
7. **Optional preview**, if the user wants one. From `prototype/`:
   `python app/server.py --port 8790 --data-dir "<TEMP>\shuffle_study_preview"
   --library-root "<real library root>"`, in the background. Any data directory
   other than `prototype/data` defaults to synthetic, so the banner reads
   "Practice instance". Resolve the library root read-only with
   `test_harness.resolve_library_root()`. A comment in `state.py` puts a full
   scan at about 90 seconds for the 2,429-track library. That was not measured
   in this session. Link to `http://127.0.0.1:8790/#study`. No foreground
   browser.
8. **Contract review** against tickets 06 and 13. Then the `code-review` skill
   in working-tree mode with the Git baseline and the attribution limits in
   section 8. Fix confirmed mismatches and re-run affected tests.
9. **Docs:** `prototype/README.md` (new modules, new test commands, a warning
   about `server_smoke.py` until step 6 is done), the root `README.md`
   verification list, the ticket 16 file (status, answer, assumptions from
   section 4.2), and a pointer in `map.md` under "Decisions so far".
10. **Final report** per the brief. Include that the listening gate was not
    evaluated and that ticket 10 remains open. Suggest the next step, per the
    user's wayfinder preference.

## 13. Review guide draft: evidence-sensitive code paths

For the independent GPT review. Order by consequence.

- `app/study.py`
  - `_apply`: the only place in-memory state changes. Block-level events are
    handled before the unknown-session return.
  - `start_session` and `_session_shuffle`: the assigned behavior generates the
    queue, linkage is armed before generation, `_abandon_start` undoes a failed
    start.
  - `end_session`: the session is sealed under the journal lock. Validity and
    status are decided here.
  - `_integrity`: assigned versus recorded behavior, replay check, sequence
    contiguity.
  - `_load` and `_record_chain_failure`: a broken chain makes sessions
    unscorable and the study read-only.
  - `public_session` and `public_view`: behavior keys exist only through the
    reveal record.
  - `_guard_unblinded`, `submit_block_choice`, `reveal_block`: the ordering
    rules.
  - `on_usage_event` and `on_usage_write_failure`: anchors, and unscorable on a
    failed write.
  - `guard_live_data_dir`, `resolve_evidence_class`.
- `app/study_store.py`: the triggers, `event_hash`, `verify_chain`, and the
  separation of authoritative metadata.
- `app/study_protocol.py`: `generate_schedule`, `assess_validity`,
  `validate_answers`, `protocol_fingerprint`.
- `app/study_replay.py`: `replay_transitions` must mirror `listening.py`
  exactly, including the exposure reset after a qualifying listen and the
  short-track rule.
- `app/study_export.py`: withholding in `build_package`, every check in
  `verify_package`, and that `render_scorecard` never states a verdict.
- `app/journal.py`: `append` (linkage context, failure hook, `row_hash`),
  `_add_scored_session_column`, the playback recorders, and the defect A fix.
- `app/state.py`: `shuffle`, `start_encounter`, `end_encounter`, `checkpoint`,
  `record_state_change`, `now_playing`, `public_journal_events`, `__init__`.
- `app/server.py`: the `/api/study` routes, `_study`, `_guarded`, `_api_state`,
  `_shuffle_response`, `_arm_response`.
- `static/study.js` and the hooks in `static/app.js`: rendering only, no
  filtering.

Independence, stated plainly: the verifier shares nothing with the live
listening state machine, but it does share the pure replay and validity
functions with the harness. It proves the package supports its own claims.

## 14. Suggested skills for the receiving agent

- `implement`: resume at step 3, then step 4. Steps 1 and 2 are done.
- `tdd`: for defects A to E.
- `code-review`: working-tree mode, with the Git baseline and the attribution
  limits in section 8.
- `wayfinder`: only for the ticket and map conventions, if needed.
- `diagnosing-bugs` or `bug`: if a UI defect resists a direct fix.
- Browser skills only with the user's explicit OK. The user's standing
  preference is no foreground browser.

## 15. Scratch artifacts in `%TEMP%`

- `shuffle_ticket16_baseline_20261123_165249`: keep (section 8).
- `study_run.log`: last test output. Safe to delete.
- `shuffle-ui-check-LMhknl`: Edge profile from the interrupted check. Safe to
  delete. No Edge process was using it when this was written.
- Six `shuffle_probe_*` and three `shuffle_study_*` directories: leftovers from
  test runs. Safe to delete.

## 16. Where the `implement` skill procedure stands

- Step 1, resolve the contract: done (section 4).
- Step 2, preserve the baseline: done (section 8).
- Step 3, implement and validate: implemented. Validation incomplete (sections 7
  and 10).
- Step 4, review: not done.
- Step 5, commit and resolve the ticket: intentionally not done (section 11,
  items 5 and 6).
- Step 6, report: not yet delivered to the user.
