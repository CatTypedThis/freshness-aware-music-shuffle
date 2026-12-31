# Supplemental M1 independent review: scoped history

Date: 2026-11-30. Historical evidence validation/runs/av3-m1 and
validation/fixtures/portable-v2 was not overwritten.

Working-tree baseline: 020ef401f1dd663134d3d58cf76d986e6f4cb078,
branch tickets-15-18-prototype-and-validation. Initial status and dirty patch
are under baseline/. Pre-existing ticket12 files are mixed-provenance;
only scoped amendments in attributable.patch belong to this repair.
No staging, commit or push was requested or performed.

Two separate read-only agents reviewed Standards and Spec in parallel, following
C:/Users/dream/.agents/skills/code-review/SKILL.md. Sources: ticket10, ticket12
resolution, automated-validation sections3/9, scoped profile, Android M1 handoff,
CONTEXT, supplied AGENTS and the complete Fowler baseline.

## Standards

Round1: PASS, zero blocking and zero advisory (148 pinned files).
Round2: PASS, zero blocking and zero advisory (153 pinned files).
Round3: PASS, zero blocking and zero advisory (157 pinned files).
Final reviewer verified all hashes and examined the manifest compatibility,
execution version guard, source-only regression copy and test changes.

## Spec

Round1: two blocking findings:
- SPEC-1: all-pool rebuild lost direct credit behind a removed member's tombstone
  even when applying history only to an unrelated route.
- SPEC-2: copying direct credit only when cycle numbers matched erased later
  direct listening after removal of imported listens changed the derived cycle.

Both fixed by recording direct-credit increments in original order, replaying
imports/resets chronologically, and publishing only selected destination pools.
Regression coverage includes tombstones, changed cycles and subsequent 40+40
qualification. No source qualification is recomputed from a new route policy.

Round2: PASS. Independent probes confirmed both fixes, repeated application,
chronological resets on re-enable, and all28 portable fixtures replayed.
Round3: PASS. Verified historical listening/2 manifests remain readable, current
execution requires listening/3, and rejection precedes run-directory creation.
All157 final pins verified; domain/fixture files unchanged since round2 PASS.

Standards: 0 blocking, 0 advisory
Spec: 0 blocking

## Pins and limitations

Final target: review-target-round3/index.json, SHA256 b7e770df8220476129f0528a36aef94ebefbedb87d52d695f4d926f63dc767ae.
Its attributable.patch subtracts pre-existing changes. Every listed source,
contract and fixture matched this pin immediately before final M1 execution.
The reviewer target is immutable; runtime evidence and subsequent ticket/map
closeout prose are outside it. No unavailable phone/iOS check is claimed.

The initial superseded round1 legacy regression run used the existing helper,
which read genuine-store fingerprints without modifying them. This did not meet
the requested read isolation. Final verification instead copies only prototype
source/static files to a temporary tree, generates disposable WAVs, sets
MUSIC_LIBRARY_ROOT to that synthetic library, and never copies genuine data.
Real-store size/mtime checks use metadata only. Round1/round2 runtime results
remain separately retained; only the final m1.json is the supplemental gate.
M2, formal controls, quantitative campaigns, genuine migration and listening
validation were not run.
