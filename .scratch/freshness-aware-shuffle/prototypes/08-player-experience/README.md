# PROTOTYPE — Player and Queue Experience

Three variants of a standalone Windows player experience, switchable via
`?variant=`, on one throwaway prototype route.

Run from the repository root:

```powershell
python .scratch/freshness-aware-shuffle/prototypes/08-player-experience/serve.py
```

Then open <http://127.0.0.1:4173/?variant=A>. Use the floating arrows or the
keyboard left/right arrow keys to compare:

- **A — Player first:** player and queue dominate; changing the test mode arms
  it for the next explicit Shuffle.
- **B — Queue command center:** the queue dominates; changing the mode asks
  whether to keep the stable queue or explicitly replace it now.
- **C — Listening focus:** artwork and transport dominate; a compact one-press
  mode cycler immediately replaces the queue.

All interactions are in-memory stubs. No music files, playback state, or
listening history are read or changed. The visible state strip intentionally
shows active queue mode, selected next mode, queue revision, pool snapshot,
position, and current preference after each action.

The comparison is label-hidden by default. “Reveal labels” exposes the fixed
prototype mapping, but a real listening study would assign and persist neutral
codes from its preregistered schedule.

## Question this prototype answers

What minimal player, queue, shuffle-pool, history, preference-control, and test
mode experience makes a stable freshness-aware shuffle understandable and
controllable without clutter—and should a mode change preserve or replace the
active queue?

This is disposable design code, not an implementation foundation.

## HITL verdict

The user selected **A — Player first**. Its mode selector arms an algorithm for
the next explicit Shuffle while the current queue remains stable. The visual
theme remains independent: the user's deep-sea reference is tentative
inspiration for later exploration, not a selected theme or current dependency.
