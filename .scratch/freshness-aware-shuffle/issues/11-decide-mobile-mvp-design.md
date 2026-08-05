# Decide the Mobile MVP Design

Type: grilling
Status: open
Blocked by: 03, 10

## Question

Given Android constraints and prototype evidence, what exact product behavior,
technical architecture, module boundaries, platform strategy, and delivery
scope should define the Android-first mobile MVP?

## Comments

The resolved [Prototype Candidate Shuffle Behavior](07-prototype-shuffle-behavior.md)
requires a one-press algorithm selector in the Android-first MVP while testing
is active because Candidate B is only a provisional high-signal treatment.
This ticket must decide whether the selector remains user-facing, moves behind
a tester/developer mode, or is removed after an algorithm passes validation.

Carry forward the player-first hierarchy and next-explicit-Shuffle transition
from [Prototype the Player and Queue Experience](08-prototype-player-experience.md).
The [Tentative Deep-Sea Theme Reference](../references/deep-sea-mvp-theme.md)
may be revisited when visual identity becomes material, but it is not a theme
decision or a dependency of this ticket.

The resolved
[Define the Observability and Usage-Event Contract](13-define-observability-and-usage-event-contract.md)
requires a rich compact local journal by default, a consumer-first separate Test
Data page, and provider-neutral one-click incremental contribution for long-term
friend testing. This ticket must choose the managed private-storage path—for
example Supabase, Firebase, or a small serverless upload broker—in the context of
the selected mobile framework, while keeping manual file/share export available.
