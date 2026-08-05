"""PROTOTYPE: terminal shell for feeling out candidate shuffle behavior."""

from __future__ import annotations

import argparse
from collections import Counter
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from shuffle_core import (  # noqa: E402
    CANDIDATES,
    CONTROLS,
    PREFERENCE_MULTIPLIERS,
    age_days,
    apply_listens,
    generate_queue,
    is_recent,
    make_fixture,
    overlap_at,
    set_preference,
    summarize,
    uniform_reference,
)


BOLD = "\x1b[1m"
DIM = "\x1b[2m"
RESET = "\x1b[0m"

BLIND_ORDER = ("adaptive_guard", "random_slots", "even_lane")
DISPLAY_NAMES = {
    "adaptive_guard": "Candidate A",
    "random_slots": "Candidate B",
    "even_lane": "Candidate C",
}
REVEALED_NAMES = {
    "adaptive_guard": "Candidate A — adaptive floor guard",
    "random_slots": "Candidate B — random reserved slots",
    "even_lane": "Candidate C — evenly spaced lane",
}
CONTROL_NAMES = {
    "fresh_uniform": "Control U — fresh uniform (default shuffle)",
    "weights_only": "Control W — freshness/preferences, no coverage lane",
    "oldest_first": "Control O — oldest first (diagnostic extreme)",
}
PREFERENCE_FLAGS = {
    "favorite": "★",
    "liked": "+",
    "neutral": "·",
    "less": "↓",
}


class App:
    def __init__(self) -> None:
        self.tracks, self.state = make_fixture()
        self.algorithm = BLIND_ORDER[0]
        self.seed = 41
        self.revealed = False
        self.message = "Compare a few seeds before revealing the constructions."

    def queue(self):
        return generate_queue(self.tracks, self.state, self.algorithm, self.seed)

    def render(self, clear: bool = True) -> str:
        if clear:
            print("\033[2J\033[H", end="")
        queue = self.queue()
        stats = summarize(queue, self.tracks, self.state)
        by_id = {track.track_id: track for track in self.tracks}
        open_count = sum(item.coverage_open for item in self.state.history.values())
        pref_counts = Counter(track.preference for track in self.tracks)
        name_map = REVEALED_NAMES if self.revealed else DISPLAY_NAMES
        name = (
            name_map[self.algorithm]
            if self.algorithm in name_map
            else CONTROL_NAMES[self.algorithm]
        )
        overlap = overlap_at(self.tracks, self.state, self.algorithm, self.seed)
        reference = uniform_reference(self.tracks, self.state)

        def reference_text(metric: str) -> str:
            mean, low, high = reference[metric]
            return f"{mean:.1f} [{low}–{high}]"

        lines = [
            f"{BOLD}PROTOTYPE — Candidate Shuffle Behavior{RESET}",
            f"{BOLD}candidate{RESET}: {name}    {BOLD}paired seed{RESET}: {self.seed}    "
            f"{BOLD}queue id{RESET}: {stats['queue_id']}",
            f"{BOLD}history{RESET}: day {self.state.day}, {self.state.total_qualifying_listens} listens, "
            f"{open_count}/{len(self.tracks)} open coverage claims",
            f"{BOLD}preferences{RESET}: ★ {pref_counts['favorite']}  + {pref_counts['liked']}  "
            f"· {pref_counts['neutral']}  ↓ {pref_counts['less']}",
            "",
            f"{BOLD}contract / behavior snapshot{RESET}",
            f"coverage claims @30/@70   {stats['coverage30']:>2}/30   {stats['coverage70']:>2}/70  "
            f"(floors 10 and 25)",
            f"oldest-open cohort @30/70 {stats['oldest30']:>2}/25   {stats['oldest70']:>2}/25  "
            f"{DIM}(freshness, but not oldest-first){RESET}",
            f"recent tracks @30          {stats['recent30']:>2}      "
            f"{DIM}(must be 0 when avoidable){RESET}",
            f"favorites @30/@70          {stats['favorite30']:>2}      {stats['favorite70']:>2}      "
            f"less-often @30 {stats['less30']:>2}",
            f"same-artist adjacencies@70 {stats['adjacent_artist70']:>2}      "
            f"spacing relaxations {stats['diversity_relaxations']}",
            f"next-seed overlap @30      {overlap:>2}/30   "
            f"stable replay {str(stats['stable_replay']).lower()}   unique {str(stats['unique']).lower()}",
            "",
            f"{BOLD}fresh-uniform expectation{RESET}  {DIM}mean [central 90% range]{RESET}",
            f"coverage @30 {reference_text('coverage30')}   @70 {reference_text('coverage70')}   "
            f"oldest cohort @30 {reference_text('oldest30')}",
            f"favorites @30 {reference_text('favorite30')}   recent @30 {reference_text('recent30')}   "
            f"next-seed overlap @30 {reference_text('overlap30')}",
            "",
            f"{BOLD}first 16 queued tracks{RESET}  {DIM}C=open claim  R=recent  ★/+/·/↓=preference{RESET}",
            f"{DIM}pos  track                 artist      age      flags{RESET}",
        ]
        for position, track_id in enumerate(queue.track_ids[:16], 1):
            track = by_id[track_id]
            age = age_days(self.state, track_id)
            age_text = "never" if age is None else f"{age:>3}d"
            flags = (
                ("C" if self.state.history[track_id].coverage_open else "-")
                + ("R" if is_recent(self.state, track_id) else "-")
                + PREFERENCE_FLAGS[track.preference]
            )
            lines.append(
                f"{position:>3}  {track.title[:21]:<21} {track.artist:<10} {age_text:>6}    {flags}"
            )

        lines.extend(
            [
                "",
                f"{BOLD}commands{RESET}: [a/b/c] candidate  [u] uniform  [w] weights-only  [o] oldest-first",
                "          [n/p] seed  [listen N] hear prefix  [fav/like/less/neutral N] preference",
                "          [reveal] candidate labels  [q] quit",
                f"{DIM}{self.message}{RESET}",
            ]
        )
        frame = "\n".join(lines)
        print(frame)
        return frame

    def act(self, raw: str) -> bool:
        parts = raw.strip().lower().split()
        if not parts:
            return True
        command = parts[0]
        if command in {"q", "quit", "exit"}:
            return False
        if command in {"a", "b", "c"}:
            self.algorithm = BLIND_ORDER[ord(command) - ord("a")]
            self.message = f"Now viewing {DISPLAY_NAMES[self.algorithm]} on the same history and seed."
            return True
        control_keys = {"u": "fresh_uniform", "w": "weights_only", "o": "oldest_first"}
        if command in control_keys:
            self.algorithm = control_keys[command]
            self.message = f"Now viewing {CONTROL_NAMES[self.algorithm]} on the same history and seed."
            return True
        if command in {"n", "next"}:
            self.seed += 1
            self.message = "Regenerated all candidates from unchanged listening history."
            return True
        if command in {"p", "previous"}:
            self.seed = max(0, self.seed - 1)
            self.message = "Returned to the previous paired seed."
            return True
        if command == "reveal":
            self.revealed = not self.revealed
            self.message = "Construction labels are now " + ("visible." if self.revealed else "hidden.")
            return True
        if command == "listen" and len(parts) == 2 and parts[1].isdigit():
            count = max(0, min(int(parts[1]), len(self.tracks)))
            queue = self.queue()
            self.state = apply_listens(self.state, queue.track_ids[:count])
            self.seed += 1
            self.message = f"Applied {count} qualifying listens; queue placement alone changed nothing."
            return True
        preference_commands = {
            "fav": "favorite",
            "favorite": "favorite",
            "like": "liked",
            "liked": "liked",
            "less": "less",
            "neutral": "neutral",
        }
        if command in preference_commands and len(parts) == 2 and parts[1].isdigit():
            position = int(parts[1])
            queue = self.queue()
            if 1 <= position <= len(queue.track_ids):
                track_id = queue.track_ids[position - 1]
                preference = preference_commands[command]
                self.tracks = set_preference(self.tracks, track_id, preference)
                multiplier = PREFERENCE_MULTIPLIERS[preference]
                self.message = (
                    f"Set {track_id} to {preference} ({multiplier:g}×); regenerated the same seed."
                )
                return True
        self.message = "Unknown command. Use a/b/c, u/w/o, n/p, listen N, a preference command, reveal, or q."
        return True


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--snapshot",
        action="store_true",
        help="render one non-interactive frame for a quick smoke check",
    )
    args = parser.parse_args()
    if os.name == "nt":
        os.system("")  # Enable ANSI handling in modern Windows terminals.
    app = App()
    if args.snapshot:
        app.render(clear=False)
        return
    while True:
        app.render()
        try:
            command = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not app.act(command):
            return


if __name__ == "__main__":
    main()
