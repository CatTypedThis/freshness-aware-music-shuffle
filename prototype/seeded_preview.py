"""Isolated, disposable seeded preview for algorithm comparison. THROWAWAY.

Purpose
-------
Boot a SECOND prototype instance on a separate port with SYNTHETIC listening
history so the five shuffle algorithms become visibly distinguishable. The live
library on port 8765 currently has ~97% unheard tracks, which makes every
algorithm look identical. This instance fixes that — but it is NOT evidence and
NOT the live app.

Hard isolation guarantees
-------------------------
- Writes ONLY to a temp data dir under the OS temp folder
  (default: %TEMP%\\prototype_seeded). Never touches prototype/data.
- Binds to a port != 8765 (default 8766), so it cannot collide with the live
  server or its journal.
- Scans the SAME real library (read-only) so track titles/artists are real and
  audio playback works, but listening state is entirely synthetic.
- To discard: stop the server and delete the temp dir. Nothing in the real app
  or its journal is affected.

Seeding distribution (chosen so each algorithm behaves differently)
-------------------------------------------------------------------
- ~35% listened: 10% within 7 days (hard-recent -> excluded from candidate
  A/B top 30), 20% within a month (soft-penalty zone), 70% old (30-365 days,
  high freshness weight). coverage_open = False.
- ~15% exposed: partial listen below/around the 30s meaningful-exposure
  threshold, coverage_open = True, soft recency applies.
- ~50% unheard: default state, max freshness weight, open coverage claim.

This is a testing affordance, not a validation dataset. Ticket 10's real-
listening gate is unaffected.
"""

from __future__ import annotations

import os
import random
import sys
import time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(HERE, "app")
sys.path.insert(0, APP_DIR)

from listening import LibraryListening, TrackListeningState  # noqa: E402
from test_harness import LIVE_PORT, pick_free_port, resolve_library_root  # noqa: E402


def _wall_days_ago(days: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def seed_listening(state, rng: random.Random) -> dict:
    """Populate state.listening with synthetic history. Returns a stats dict.

    Sets last_listen_monotonic relative to the CURRENT process clock so recency
    math (is_hard_recent, soft_recency_penalty, _freshness_weight) is correct
    without depending on persistence/reanchoring.
    """
    now_mono = time.monotonic()
    track_ids = list(state.tracks.keys())
    rng.shuffle(track_ids)
    n = len(track_ids)

    cut_listened = int(n * 0.35)
    cut_exposed = int(n * 0.15)
    listened_ids = track_ids[:cut_listened]
    exposed_ids = track_ids[cut_listened:cut_listened + cut_exposed]
    # The rest (~50%) stay unheard (no listening entry).

    # --- Listened: split across recency buckets ---
    # 10% within 7 days (hard-recent), 20% within a month, 70% old.
    hard_recent = listened_ids[: int(cut_listened * 0.10)]
    month = listened_ids[int(cut_listened * 0.10): int(cut_listened * 0.30)]
    old = listened_ids[int(cut_listened * 0.30):]

    qualifying = 0
    for tid in hard_recent:
        days = rng.uniform(0.2, 6.5)
        state.listening.set(TrackListeningState(
            track_id=tid,
            last_listen_monotonic=now_mono - days * 86400,
            last_listen_wall=_wall_days_ago(days),
            listens_ago=rng.randint(0, 12),
            coverage_open=False,
            is_listened=True,
        ))
        qualifying += 1
    for tid in month:
        days = rng.uniform(8, 29)
        state.listening.set(TrackListeningState(
            track_id=tid,
            last_listen_monotonic=now_mono - days * 86400,
            last_listen_wall=_wall_days_ago(days),
            listens_ago=rng.randint(13, 40),
            coverage_open=False,
            is_listened=True,
        ))
        qualifying += 1
    for tid in old:
        days = rng.uniform(35, 360)
        state.listening.set(TrackListeningState(
            track_id=tid,
            last_listen_monotonic=now_mono - days * 86400,
            last_listen_wall=_wall_days_ago(days),
            listens_ago=rng.randint(40, 200),
            coverage_open=False,
            is_listened=True,
        ))
        qualifying += 1

    # --- Exposed: partial listen, coverage still open ---
    for tid in exposed_ids:
        days = rng.uniform(0.5, 20)
        state.listening.set(TrackListeningState(
            track_id=tid,
            last_exposure_monotonic=now_mono - days * 86400,
            accumulated_exposure_seconds=rng.uniform(5, 29),
            coverage_open=True,
            is_listened=False,
        ))

    state.listening.total_qualifying_listens = qualifying
    state.listening.monotonic_origin = now_mono
    return {
        "total": n,
        "listened": len(listened_ids),
        "  hard_recent(<7d)": len(hard_recent),
        "  month(8-29d)": len(month),
        "  old(35-360d)": len(old),
        "exposed": len(exposed_ids),
        "unheard": n - len(listened_ids) - len(exposed_ids),
    }


def main() -> None:
    from http.server import ThreadingHTTPServer
    from server import Handler
    from state import AppState

    port = pick_free_port(8766)
    if port == LIVE_PORT:
        raise SystemExit(f"refusing to bind live port {LIVE_PORT}")

    data_dir = os.path.join(os.environ.get("TEMP", "/tmp"), "prototype_seeded")
    os.makedirs(data_dir, exist_ok=True)

    library_root = resolve_library_root()
    print(f"[seeded] data dir   : {data_dir}  (disposable; delete to discard)")
    print(f"[seeded] library    : {library_root}")
    print(f"[seeded] port       : {port}  (live app stays on {LIVE_PORT})")

    st = AppState(data_dir=data_dir, library_root=library_root)
    st.start()

    fresh = not st.tracks
    t0 = time.time()
    if fresh:
        print(f"[seeded] scanning real library (read-only)...")
        st.scan()
    print(f"[seeded] {len(st.tracks)} tracks ready in {time.time()-t0:.1f}s")

    rng = random.Random(20260806)
    stats = seed_listening(st, rng)
    print("[seeded] synthetic history:")
    for k, v in stats.items():
        print(f"          {k:<22}: {v}")

    # Pre-create the Full Library pool so Shuffle works on first press, and
    # generate an initial Candidate B queue so the UI opens populated.
    pool = next(iter(st.pools.values()), None)
    if pool is None:
        pool = st.create_pool("Full Library", list(st.tracks.keys()))
    st.arm_algorithm("candidate_b")
    st.shuffle(pool.pool_id)
    st._save()
    print(f"[seeded] initial Candidate B queue generated ({len(st.active_session.queue)} entries)")

    handler = type("SeededHandler", (Handler,), {"state": st})
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    url = f"http://127.0.0.1:{port}"
    print(f"\n[seeded] READY -> {url}")
    print("[seeded] Switch algorithms in the inspector, press Shuffle to compare.")
    print("[seeded] Ctrl+C to stop. This instance writes only to the temp data dir.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[seeded] stopping...")
    finally:
        st.close()
        srv.server_close()


if __name__ == "__main__":
    main()
