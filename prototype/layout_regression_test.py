"""Layout regression test for the player bar.

This exists because the player bar regressed THREE times:
  1. The <audio> was placed inside the flex .player-controls div, squishing it.
  2. CSS gave .player-controls audio { flex: 1; min-width: 0 }, constraining it.
  3. A new 8px-tall exposure-track element was added under the audio bar and
     was visually read as the player collapsing into a thin sliver.

Each time the "fix" for one bug invalidated a previous fix. This test encodes
the structural and CSS invariants that keep the native audio bar full-width
and uncluttered, so any future change that breaks them fails here.

It parses the source files (no browser needed) so it runs fast and anywhere.
"""

from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "app", "static")

_passed = 0
_failed = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global _passed, _failed
    status = "ok" if ok else "FAIL"
    print(f"  [{status}] {label}" + (f"  ({detail})" if detail else ""))
    if ok:
        _passed += 1
    else:
        _failed += 1


def main() -> None:
    html = open(os.path.join(STATIC, "index.html"), encoding="utf-8").read()
    css = open(os.path.join(STATIC, "styles.css"), encoding="utf-8").read()

    print("=== Player bar layout invariants ===")

    # 1. The <audio> must be a SIBLING of .player-controls, not nested in it.
    #    When nested inside the flex container, the round transport buttons and
    #    the audio fight for space and the audio gets squished.
    pc_start = html.find('<div class="player-controls">')
    pc_end = html.find("</div>", pc_start)
    player_controls_block = html[pc_start:pc_end] if pc_start != -1 else ""
    audio_in_controls = "<audio" in player_controls_block
    check(
        "<audio> is NOT nested inside .player-controls",
        not audio_in_controls,
        "nesting squishes the audio bar (regression #1)",
    )

    # 2. The <audio> must appear AFTER the .player-controls closing tag.
    audio_pos = html.find("<audio")
    check(
        "<audio> comes after .player-controls block",
        pc_end != -1 and audio_pos > pc_end,
        "expected audio as a standalone row below the buttons",
    )

    # 3. No other media-bar-like element (exposure track, custom progress,
    #    etc.) should sit directly under <audio> and read as a second bar.
    #    The exposure bar regressed this way. The audio element should be
    #    followed by the .np-time row, not another track/fill element.
    after_audio = html[audio_pos:]
    np_time_pos = after_audio.find('class="np-time"')
    bad_bar_patterns = ["exposure-track", "exposure-fill", "exposure-bar"]
    bar_before_time = any(p in after_audio[:np_time_pos] for p in bad_bar_patterns) if np_time_pos != -1 else False
    check(
        "no stray progress/track element between <audio> and the time row",
        not bar_before_time,
        "an extra bar element reads as the player shrinking (regression #3)",
    )

    print("\n=== CSS invariants for the audio element ===")

    # 4. audio { width: 100% } must be present so the native bar fills its row.
    audio_rule = re.search(r"^audio\s*\{([^}]*)\}", css, re.MULTILINE | re.DOTALL)
    audio_body = audio_rule.group(1) if audio_rule else ""
    check(
        "audio rule has width: 100%",
        "width: 100%" in audio_body or "width:100%" in audio_body,
        "without full width the native bar renders narrow",
    )

    # 5. No rule should give the audio a flex-basis inside .player-controls.
    #    The flex:1 + min-width:0 rule squished it (regression #2).
    flex_audio_rule = re.search(r"\.player-controls\s+audio\s*\{([^}]*)\}", css, re.DOTALL)
    check(
        "no '.player-controls audio { flex ... }' override",
        flex_audio_rule is None,
        "a flex override inside the controls container squishes the bar",
    )

    print("\n=== File sanity ===")
    check("index.html parses (single <audio> element)", html.count("<audio") == 1)
    check("index.html has one .player-controls block", html.count('class="player-controls"') == 1)

    print(f"\n{_passed} passed, {_failed} failed.")
    sys.exit(1 if _failed else 0)


if __name__ == "__main__":
    main()
