# Agent team: Music Shuffle App

This project's part of the agent team. The procedure, role briefs, Codex profiles, lead allow list and reply reader are shared: see `~/.agents/team/README.md`.

## Main line

`tickets-15-18-prototype-and-validation`, until pull request #13 merges it into `main`. Then `main`.

## Named checks

| Name | What it runs | Notes |
| --- | --- | --- |
| `core` | `mobile/tools/core_probe.ps1` | Kotlin core tests. About a minute. 2027-01-01: 28 tests, 1 failed, the known fixture difference from issue #2. |
| `jvm` | Unit tests of `:core` and `:sharedUi` | Minutes. Not run through this script yet. |
| `prototype` | Seven prototype suites | Seconds to minutes. Fixture library only. Not run through this script yet. |
| `validation` | `validation.replay --all`, then `inspect_m1.py` | Seconds. Reads only. Ran clean on 2026-12-31. |
| `toolchain` | `mobile/tools/bootstrap.ps1 -CheckOnly` | Read-only inventory. Seconds. Fails until #16 is fixed. |

Not on the list on purpose: `bootstrap.ps1 -Prepare`, `tracer_run.ps1`, `connected` Android tests, `assemblePersonalRelease`, the `study_ui` checks, and `pip install`.

## Builder list

`permissions/builder.json` is this project's list. The builder may edit inside the project, read git, stage and commit, and run `agent-team/checks/*` and one prototype suite at a time.
