# PROTOTYPE — Candidate Shuffle Behavior

Run from the repository root:

```powershell
python .scratch/freshness-aware-shuffle/prototypes/07-shuffle-behavior/shuffle_tui.py
```

This throwaway logic prototype asks: **which protected-coverage queue
construction best balances freshness, coverage, surprise, stability, and
bounded preference boosts without feeling deterministic?**

It intentionally uses a small, fixed synthetic mature-history library rather
than scanning music files. All candidates receive the same tracks, history,
seed, freshness weights, preference multipliers, hard-recent rule, and local
artist/album spacing. They differ only in how the protected coverage floor is
placed through positions 1–70:

- one spreads reserved positions evenly;
- one randomly reserves the minimum positions inside each protected horizon;
- one follows the weighted order freely and switches to the protected lane
  only when a floor would otherwise become impossible.

Three visible controls make the comparison interpretable:

- **fresh uniform** is the default meaning of an ordinary genuine shuffle;
- **weights only** shows what freshness and preferences do without coverage
  entitlement; and
- **oldest first** is the high-coverage, low-surprise diagnostic extreme.

The screen reports the fresh-uniform expectation and central 90% range for the
current fixture. A candidate only "resembles shuffle" when its variation stays
meaningfully near that control; the judgment is not based on one queue.

Candidate names are hidden initially so the construction does not bias the
first reaction. Use `reveal` in the simulator when you want to see them.

The simulator is in-memory and changes no music files or persistent listening
history. Its queue engine is isolated in `shuffle_core.py`; the terminal shell
is deliberately disposable.
