# Agent team

How the lead runs a ticket with three agents. The lead is the only one who talks to the project owner, Kirill. The workers never wait for a person: whatever they need goes to the lead.

Status: drafted and dry-run on 2026-12-31. The loop ran two rounds on a throwaway task (4/10, then 10/10) and the builder's refusals were confirmed. The `core`, `jvm` and `prototype` checks and a real ticket are not tested yet.

## The team

| Agent | Tool | Job | May do without asking | Never |
| --- | --- | --- | --- | --- |
| Lead | Claude Code, GLM | plans, briefs, watches, checks, reports | its own settings | merge without Kirill's word |
| Builder | Claude Code, GLM, lower effort | implements a round | edit files in the project, read git, stage and commit on the ticket branch, run the named checks and one prototype suite at a time | push, rewrite history, discard work, use the web, PowerShell or subagents, touch anything outside the project, edit this folder's rules |
| Verifier | Codex | grades a round out of 10 | read the project, run the named checks | create, edit or delete any file, reach the network, touch git history or remotes, use plugins or account apps |
| Coach | Codex | plans the next round | read files, run commands that change nothing | change anything, use plugins or account apps |

## Files

- `roles/builder.md`, `roles/verifier.md`, `roles/coach.md`: the fixed role instructions.
- `permissions/builder.json`: the builder's allow and never lists. Claude Code enforces them. Anything not allowed is refused automatically, so the builder never waits.
- `permissions/lead.json`: the lead's own allow, always-ask and never lists. It is passed only to the lead at launch, so the builder never inherits it.
- `permissions/codex-team-verifier.config.toml` and `codex-team-coach.config.toml`: Codex profiles. They set the effort, switch off the plugins, the account apps, the browser and computer-control features, and the extra tool server. Installed copies live in `%USERPROFILE%\.codex\` as `team-verifier.config.toml` and `team-coach.config.toml`. Re-copy them after any change.
- `checks/*.sh`: the named checks. The builder may run only these. The verifier runs the same ones.
- `lead/read_codex_reply.py`: reads a Codex agent's reply from its session record.
- `plan-template.md`: the fixed shape of a plan.
- `local/`: not in git. `plans/`, `rounds/` and `lead-log.md` live here.

## Named checks

| Name | What it runs | Notes |
| --- | --- | --- |
| `core` | `mobile/tools/core_probe.ps1` | Compiles and tests the Kotlin core. About a minute. Ran on 2027-01-01: 28 tests, 1 failed, the known fixture difference from issue #2. |
| `jvm` | Unit tests of `:core` and `:sharedUi` | Minutes. The Android SDK was installed on 2027-01-01, but the setup script wrongly reports it missing. Not run through this script yet. |
| `prototype` | Seven prototype suites: `study_harness`, `evidence_path`, `journal_migration`, `persistence`, `layout_regression`, `ticket15_regression`, `e2e_flow` | Seconds to a couple of minutes. Fixture library only. Not run through this script yet. |
| `validation` | `python -m validation.replay --all`, then `inspect_m1.py` on the reviewed run | Seconds. Reads only. Ran clean on 2026-12-31. |

Left off the list on purpose: `bootstrap.ps1 -Prepare` (downloads and deletes), `tracer_run.ps1` (emulator), any `connected` Android test (needs a phone), `assemblePersonalRelease` (needs signing), the two `study_ui` checks (need Node and Edge), and `pip install`.

## Start the agents

One tab per agent, in this workspace, started in the project folder. Run from the project root.

The lead itself is started with its own settings file, so recurring actions stop prompting: `claude --name lead --settings agent-team/permissions/lead.json`. To continue an earlier conversation, add `--resume`.

Keep the lead's rules out of user settings and out of `.claude` settings in the project. The builder reads those too and would inherit them. For the same reason, avoid "don't ask again" in the lead tab. Before starting a builder, confirm the project has no `.claude` settings files.

`herdr agent start` does not work on Windows. Herdr cannot confirm that a pane is a free shell there, so it fails with `agent_pane_busy` whatever the prompt looks like. So each agent is launched into its pane directly and named once Herdr detects it.

1. Open the tab and note the `root_pane` id in the reply: `herdr tab create --workspace "$HERDR_WORKSPACE_ID" --cwd "G:/Music Shuffle App" --label <name> --no-focus`
2. Wait about five seconds for the shell prompt.
3. Launch the agent with `herdr pane run <pane> "<command>"`, using its command below.
4. Wait until `herdr agent list` shows it as `idle`.
5. Name it: `herdr agent rename <pane> <name>`.

Commands:

Builder. Its brief is loaded from the role file at launch:

```
claude --name builder --permission-mode dontAsk --settings agent-team/permissions/builder.json --effort medium --append-system-prompt-file agent-team/roles/builder.md
```

Verifier:

```
codex --profile team-verifier --sandbox workspace-write --ask-for-approval never --no-alt-screen
```

Coach:

```
codex --profile team-coach --sandbox read-only --ask-for-approval never --no-alt-screen
```

Send each Codex agent its role file as its first message, together with its first task. That saves a turn: `herdr agent prompt <name> "$(cat agent-team/roles/<role>.md) ..."`.

Working with running agents:

- Send work: `herdr agent prompt <name> "<text>" --wait --timeout 540000`.
- Read state: `herdr agent get <name>`. A Codex session id appears only after its first turn. Take it from the reply to that prompt.
- Read a Codex reply: `python agent-team/lead/read_codex_reply.py <session id>`. Add `--info` to see the settings it ran with and its token use. If that fails, read the tab with `herdr agent read <name>`.
- The builder's answer is in its tab, and its report is in the file the brief names.
- Leave the agent tabs open when a ticket ends, so Kirill can look at them. Close one only when he asks: `herdr tab close <tab>`. The lead's own tab is labelled `lead`.

## How a ticket runs

1. **Plan.** The lead drafts a plan from the issue and the documents it cites, saves it to `local/plans/<number>-<slug>.md`, and shows it to Kirill in chat. Work starts when he approves.
2. **Branch.** The lead creates one branch per issue, `<number>-<slug>`, from the project's main line. That is `main` once the open tickets branch is merged into it. Until then it is `tickets-15-18-prototype-and-validation`.
3. **Rounds.** Up to the plan's round cap, which is 5 unless Kirill says otherwise.
   1. Send the builder the round brief. When it settles, read `round-<N>-builder.md`. If it is blocked, handle the need and send the builder the result.
   2. Save `git status --porcelain`.
   3. Send the verifier the round brief. When it settles, save `git status --porcelain` again. If the two differ, the verifier changed something and the round does not count.
   4. Save the verifier's reply as `round-<N>-verifier.md`. At or above the target mark, stop here.
   5. Save the round's changes with `git diff <base>...HEAD` into `round-<N>-diff.patch`. If the builder left files uncommitted, say so and name them in the coach's brief. Send the coach the four paths. Save its reply as `round-<N>-coach.md`. Its "Next round" and "Leave alone" sections are the builder's next brief.
   6. If the coach lists anything under "Needs Kirill", stop and ask him.
4. **First checkpoint.** Report to Kirill. On his OK, push the branch and open the pull request.
5. **Merge** when Kirill says so.
6. **Second checkpoint.** On his OK, close the issue.

Round files live in `local/rounds/<number>/`.

### Round briefs

Fixed wording. Replace what is in angle brackets.

Builder, round 1:

```
Round 1 of issue <number>. Plan: <plan path>. Branch: <branch>. Base: <base branch>. Report: <path to round-1-builder.md>.
```

Builder, later rounds:

```
Round <N> of issue <number>. Plan: <plan path>. Branch: <branch>. Base: <base branch>. Report: <path to round-N-builder.md>. This round: the coach's steps below. Committing is allowed this round.

Next round
<pasted from the coach's reply>

Leave alone
<pasted from the coach's reply>
```

Verifier:

```
Verify round <N> of issue <number>. Plan: <plan path>. Branch: <branch>. Base: <base branch>. Builder's report: <path>.
```

Coach:

```
Round <N> of issue <number> is below the target mark. Plan: <plan path>. Verifier's report: <path>. Builder's report: <path>. Diff of this round's changes: <path>.
```

### When a worker is blocked

- The lead handles it, adds it to the allow list, or escalates to Kirill. Every case goes into `local/lead-log.md`.
- Escalate what cannot be undone, leaves the machine, or changes settings.
- If the same thing is refused twice, add it to `builder.json` and tell Kirill.

### Report to Kirill

Each report has: what changed, the checks and their results, what was not verified, whether a hands-on check is worth his time and what he would see, and the next steps with who owns each.

## Known limits

- The allow and never lists match a command as it is written. `git -C <path> status` is refused although `git status` is allowed, and a deny rule for `git push` does not catch `git -C . push`. That is why anything not on the allow list is refused too.
- The verifier and coach still have twelve tools for managing Codex's own conversations and worktrees. No switch was found for them. Only the briefs say not to use them.
- The profiles do not stop the agent tools inside Codex itself. Only the briefs say not to spawn other agents.

## Changing these files

Only the lead edits them, and each change goes to Kirill for approval. The builder is refused edits to this folder's rules. The verifier cannot change a tracked file without being caught by the status check.
