# Prototype the Player and Queue Experience

Delivery lane: Planning: user participation
Readiness: complete; historical work, no action requested
User participation: No action requested; historical planning is complete

Type: prototype
Status: resolved
Claimed by: Codex
Blocked by: 05

## Question

What minimal player, queue, shuffle-pool, history, and preference-control
experience makes the shuffle understandable and controllable without clutter?

## Comments

The resolved [Prototype Candidate Shuffle Behavior](07-prototype-shuffle-behavior.md)
requires an easy one-press algorithm selector during validation and in the MVP
while testing remains active. This ticket must decide its minimal placement,
neutral/blinded labels, current-mode feedback, and whether switching replaces
the active stable queue immediately or applies on the next explicit Shuffle.

- Interactive HITL prototype ready: [Player and Queue Experience](../prototypes/08-player-experience/README.md).
  It compares a player-first layout that arms mode changes for the next
  Shuffle, a queue command center that asks whether to keep or replace the
  active queue, and a listening-focus layout whose one-press mode cycler
  replaces the queue immediately. It was left claimed pending the user's
  comparison and verdict.

- HITL verdict: the user selected **A — Player first**. The attached deep-sea
  UI reference is preserved as tentative inspiration for later exploration;
  it is not a selected MVP theme or a requirement of this experience.

## Answer

### Selected experience

Use **A — Player first** as the minimal Windows validation experience and as
the information-hierarchy reference for later mobile design:

- persistent navigation exposes Now Playing, Queue, History, and shuffle
  pools without putting all of them on the playback surface;
- Now Playing and the stable Up Next queue form the primary workspace;
- the current track's explicit preference is directly available as Less
  Often, Neutral, Liked, or Favorite and is never inferred from playback;
- a compact inspector holds testing controls and freshness context so the
  ordinary player remains uncluttered; and
- queue state visibly distinguishes the pool snapshot, queue revision,
  current position, active algorithm, and algorithm selected for the next
  Shuffle.

### Algorithm selector and stable-queue transition

The selector is one-press and uses neutral codes during label-hidden
validation. Algorithm names may be revealed outside scored sessions. The UI
must always distinguish **Active queue** from **Next Shuffle** so the evidence
records the real algorithm while the listener can remain blinded.

Selecting another algorithm does **not** reorder or replace the active stable
queue. It arms the choice for the next explicit Shuffle. Pressing Shuffle is
the single clear act that snapshots the selected pool, creates a new queue,
and makes the selected algorithm active. This avoids the extra confirmation
step from B and the surprising immediate replacement from C.

### Visual direction boundary

The interaction decision is independent of the final theme. The user's
deep-sea reference—midnight navy depth, bioluminescent cyan, restrained glass,
cool typography, and subtle underwater motion—is preserved only as tentative
inspiration to revisit when visual identity becomes a material concern. See
[Tentative Deep-Sea Theme Reference](../references/deep-sea-mvp-theme.md).
