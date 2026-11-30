# Build the Everyday Offline Android Player

Type: task
Status: open
Delivery lane: GLM execution
User participation: Short phone usability/playback check; no listening study
Readiness: blocked until 19 passes and 12 provides exact implementation checks
Blocked by: 19
Produces: useful personal-use Android player with reliable history
Next step: 21; quantitative work in 10 remains separate

## Objective and required outcomes

Make the phone player useful under 11/12's approved scope. A full simulation result
and formal study are not prerequisites. Keep the shuffle default provisional.

- Scan actual phone media and refresh the catalog. Support its inventory and the
  audited format families where the device decoder permits. Report unsupported
  or corrupt media. Missing tags/artwork do not block ordinary use.
- Browse/search, choose pools, use approved queue edits, manual selections and
  track preferences. Keep generated queue order and explicit duplicate identities.
- Apply source-pool changes on the next Shuffle. Missing files do not reorder
  survivors. Save global history, partial listening, coverage, preferences and
  queue/current position across restart and data-preserving upgrades.
- Support background/screen-off audio, notification/lock-screen controls,
  headset/Bluetooth commands, focus interruption and unplug/output-loss handling.
- Count playback correctly across pause, buffering, seek, known mute, skip,
  natural end, crash and restart. Respect the approved maximum crash-time loss.
- Capture 13's compact local records. Required write failures affect evidence
  health; future study data cannot be scored silently after a recording failure.
- Supply manual verified export/share, storage information and approved reset.
  Keep privacy and retention rules. There is no automatic upload.
- Meet approved readability, touch-size, scan, response, memory and battery
  budgets on the named phone. Music files remain read-only.

## Acceptance and limits

12 supplies exact commands and a requirement-to-check matrix before execution.
Automate domain, persistence, migration, permission-state, queue/edit and playback
accounting checks in isolated stores. Observe screen-off, controls, interruption,
process death, rescan and actual formats on the physical phone. Missing hardware
observations stay pending. These checks are not subjective algorithm validation.

Use approved catalog/player/queue/history/pool/persistence/UI paths. Preserve the
passing 19 slice. Do not infer preference from skips, add an online service,
invent study policy or choose a different framework. Keep tests separate from
genuine stores. Record source/build identity.

Build/run in the background where possible. Link APK/report and give observed
phone results and gaps. Next: 21 for mode options, optional feedback and evidence needs.

## Lightweight verification handoff: 2026-11-30

12 must supply reviewed budgets and retention behaviour before this build.
Measure installed app size, database/cache size, memory and shuffle latency
separately from music files. Use a representative isolated listening/reshuffle
trace to report storage growth and the effect of the approved retention policy.
Verify continued offline shuffle, restart, coverage and saved-history application
after compaction. A soft warning alone does not prove bounded storage. If a
feature conflicts with lightweight operation, return the tradeoff to 12/Kirill.

## Ticket 12 execution contract

Use [android-mvp/1](../../../specs/android-mvp.md) and
[android-execution/1](../../../specs/android-execution.md), especially sections
3-7. The 20 milestone supplies exact files, commands, generated media variants,
one-year workload, compaction failure/recovery checks and 20-daily-player.md
handoff. All mobile commands are deliverables to implement before use.

Kirill approved the testing resource/retention proposals in 12 on 2026-11-30.
Use the precise section 8 policy: preserve essential source facts/reapplication
inputs, current queue dependencies, feedback and study-protected ranges; ordinary
inactive detail expires at 30 days or 128 MiB without requiring upload. Verify
after-prune history application and unavailable old full replay. Size targets:
APK <=50 MiB, installed program <=150 MiB, ordinary data <=256 MiB at the defined
10k/one-year workload including <=64 MiB artwork. Essential facts still grow;
do not claim an all-time hard cap. The existing memory/latency/battery targets
remain. Profile before proposing a budget or feature change.

Automated writes target testbed only; use generated media/isolated stores and
canonical-path checks. Never reset/uninstall the genuine app or touch Windows
history. Section 6 names every real-phone row; absent observations stay pending.
