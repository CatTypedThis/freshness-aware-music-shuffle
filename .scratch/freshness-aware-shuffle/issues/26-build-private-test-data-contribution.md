# Build Direct Private Test-Data Contribution

Type: task
Status: open
Delivery lane: GLM execution
User participation: Provider/rollout choices in 11; first-send consent by each tester
Readiness: deferred until friend testing by Kirill on 2026-11-29; provider/spec prerequisites still pending
Blocked by: 11, 12, 21
Produces: optional Send test data with verified receipt
Next step: approved friend testing or product review

## Objective and preconditions

Kirill approved manual export for the first personal release on 2026-11-29,
including copying the exported package with the phone connected to the computer.
This ticket is not required for that release. 21 must verify that transfer and
the exported package without relying on private-database debugging access.

Implement 13's direct contribution goal without making offline playback depend
on it. This is not automatically required for the first personal-use build.
11 must choose rollout timing and a currently acceptable free/open-source path
after official terms/privacy/authentication/operations research. 12 supplies exact
paths, configuration and commands. No provider is selected by this brief.

If no acceptable free path exists, report the gap. Do not select a paid fallback
or use missing credentials as permission to choose another destination.

## Behaviour and checks

- Retain manual file/share export regardless of network support.
- Before deliberate send, show categories and approximate size. Exclude audio,
  ordinary paths, credentials and unrelated data. Keep readable/anonymous choices.
- Use a tester-chosen editable name; no product account/email requirement. Keep
  installation identity internal. Duplicate names must not merge data silently.
- Send unacknowledged ranges and prerequisite snapshots. Verify checksum receipt
  before acknowledging. Retry idempotently after interruption/timeouts.
- Never upload automatically or block audio on network/provider failure. Do not
  ship privileged server credentials in the APK.
- Apply the approved 12 retention policy: ordinary inactive diagnostic detail may
  expire at 30 days or 128 MiB without receipt. Preserve essential source facts,
  coverage/preferences, feedback, active dependencies and protected study evidence.
  Do not mark expired ranges sent or hide missing prerequisite replay detail.
- Check offline, consent/cancel, empty send, repeat send, duplicate/bad/partial
  receipt, retry and export/replay after compaction.

Use local/fake transport for automatic checks and an approved test destination
for integration. Do not expose real records to public storage. Report real receipt
proof separately from simulated checks. Link build/report and list setup/gaps.
Next: the approved friend-testing or product review.

## Deferred retention review input: 2026-11-30

At the friend-testing stage, use the lightweight phone retention policy approved
in 12, amending 13's current soft-budget rule explicitly if needed. Reconcile
verified-receipt compaction with manual export, offline solo use, essential
listening facts and missing replay detail. Do not treat optional contribution as
a prerequisite for controlling phone storage. No provider or upload is approved
by this note.

## Ticket 12 deferred execution boundary

Use [android-mvp/1](../../../specs/android-mvp.md) sections 7-8 and
[android-execution/1](../../../specs/android-execution.md) sections 3 and 5's 26
contract. Named future files: core ports/ContributionTransport.kt and Android
transfer/{ContributionClient,ReceiptStore}.kt. The manifest/receipt/idempotency/
retry/failure contracts are concrete; provider-specific config and commands
remain intentionally blocked until 11 chooses a free private path and rollout.
Amend this brief then; do not pretend it is ready for provider implementation.
No new provider, credentials, upload or test destination was created in 12.
