# Prototype Candidate Shuffle Behavior

Delivery lane: Planning: user participation
Readiness: complete; historical work, no action requested
User participation: No action requested; historical planning is complete

Type: prototype
Status: resolved
Claimed by: Codex
Blocked by: 05, 06

## Current product requirement: 2026-11-29

Kirill requires algorithm options in the Android app. Preserve A/B/fresh uniform
and the approved additional modes. A final default is not permission to remove
the selector. Normal mode changes still arm the next explicit Shuffle. The older
possible-removal discussion below is superseded by this requirement; mobile
roster/placement belongs to 11 and implementation to 21.

## Question

When candidate algorithms are made tangible in a queue simulator, which one
best balances freshness, coverage, surprise, stability, and preference boosts
without feeling deterministic?

## Comments

- Interactive prototype ready for HITL comparison: [Candidate Shuffle Behavior](../prototypes/07-shuffle-behavior/README.md). The ticket remains claimed pending the user's blinded comparison and verdict.
- HITL feedback: candidate resemblance to genuine shuffle was not judgeable without a defined default and supporting data. The prototype now includes fresh-uniform, weights-only, and oldest-first controls plus analytic fresh-uniform means and central 90% ranges for the displayed metrics.

## Answer

### Provisional testing treatment, not a final algorithm verdict

The queue simulator does not establish which algorithm feels best in sustained
listening. Its synthetic library and structural metrics are useful for exposing
large differences, but the final choice requires extended use by the user and,
where practical, additional testers. The selected algorithm may therefore
change after validation; no production default is settled by this ticket.

Use **Candidate B (random reserved coverage positions)** as the initial
high-signal testing treatment. Its stronger intervention should make the effect
of protected rediscovery easier to detect in a limited number of sessions.
Candidate A remains the conservative endpoint to test once the concept produces
a perceptible signal. Candidate C is not an initial priority: it produced nearly
the same aggregate strength as Candidate B while adding a regular positional
cadence that could confound reactions to freshness with reactions to scheduling.

This is a bracketing strategy:

1. Test Candidate B to learn whether protected rediscovery is noticeable and
   directionally helpful.
2. If helpful, reduce intervention toward Candidate A to find the least
   intrusive effective behavior.
3. If Candidate B feels forced, test intermediate strengths rather than
   treating that result as evidence against all coverage protection.
4. Select the eventual default only after the settled quantitative and real
   listening gates have been run.

### Required algorithm-switching test control

The Windows validation prototype and the Android-first MVP must retain an
easy, one-press way to change the active test algorithm while validation is in
progress. At minimum, testing must make fresh uniform, Candidate A, and
Candidate B available; weights-only and oldest-first remain useful diagnostic
controls. The current mode must be recordable for evidence, while label-hidden
listening sessions must be able to show neutral codes instead of algorithm
names.

The exact control placement and the active-queue transition caused by switching
belong to [Prototype the Player and Queue Experience](08-prototype-player-experience.md).
Whether the selector remains user-facing after validation belongs to
[Decide the Mobile MVP Design](11-decide-mobile-mvp-design.md); until that later
decision, it remains an explicit MVP testing capability rather than a permanent
product promise.
