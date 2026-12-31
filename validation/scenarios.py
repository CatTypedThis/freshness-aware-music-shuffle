"""M1 scenario definitions: exact inputs for the portable fixtures.

Each scenario returns a fixture's inputs: tracks, pools, routing policy,
configuration, ordered actions and the contract tags it covers. The runner
plays every scenario through the real engine to record the expected results;
``validation.replay`` then re-derives them in a fresh process. Nothing here
states an expected queue or state: those come only from running the engine.

Actions carry an ``at_ms`` logical clock that must move forward. A few
placeholders are resolved while the scenario runs, because the action depends
on a queue that does not exist yet:

- ``track_from_queue`` on an encounter start takes the track at that index of
  the pool's active queue and names its entry id (playback from a queue)
- ``after_last`` offsets ``at_ms`` from the previous action's clock
"""

from __future__ import annotations

HOUR = 3_600_000
DAY = 86_400_000
T0 = 1_700_000_000_000  # 2023-11-14T22:13:20Z; a nonzero clock origin

OFF = {"general": {"all_songs": "none", "playlists": "none"}, "overrides": []}


def policy(all_songs="none", playlists="none", overrides=None):
    """A routing policy; ``overrides`` maps (source, destination) to a mode."""
    return {"general": {"all_songs": all_songs, "playlists": playlists},
            "overrides": [{"source": s, "destination": d, "mode": m}
                          for (s, d), m in (overrides or {}).items()]}


def tracks(n, duration=lambda i: 180 + i % 121, artist=lambda i: f"a{i // 10}",
           album=lambda i: f"b{i // 5}", prefix="t"):
    return [{"track_id": f"{prefix}{i:04d}", "artist": artist(i), "album": album(i),
             "duration_seconds": float(duration(i)), "preference": "neutral"} for i in range(n)]


def track(track_id, duration, artist="x", album="y", preference="neutral"):
    return {"track_id": track_id, "artist": artist, "album": album,
            "duration_seconds": float(duration), "preference": preference}


def full(encounter, track_id, pool, at, duration, provenance=None, from_queue=None):
    """One natural delivery of the whole track, starting at ``at``."""
    start = {"op": "start", "encounter_id": encounter, "track_id": track_id,
             "source_pool": pool, "at_ms": at}
    if provenance:
        start["provenance"] = provenance
    if from_queue:
        start.pop("track_id")
        start["track_from_queue"] = {"pool": from_queue[0], "index": from_queue[1]}
    return [start, {"op": "end", "encounter_id": encounter, "reason": "natural_completion",
                    "natural_end": True, "final_position_seconds": float(duration),
                    "at_ms": at + int(duration * 1000)}]


def partial(encounter, track_id, pool, at, seconds, reason="skipped", from_queue=None):
    start = {"op": "start", "encounter_id": encounter, "track_id": track_id,
             "source_pool": pool, "at_ms": at}
    if from_queue:
        start.pop("track_id")
        start["track_from_queue"] = {"pool": from_queue[0], "index": from_queue[1]}
    return [start, {"op": "end", "encounter_id": encounter, "reason": reason,
                    "natural_end": False, "final_position_seconds": float(seconds),
                    "at_ms": at + int(seconds * 1000)}]


def checkpoint(encounter, position, at, **flags):
    return {"op": "checkpoint", "encounter_id": encounter, "position_seconds": float(position),
            "at_ms": at, **flags}


def shuffle(unit, pool, method, at):
    return {"op": "shuffle", "pool": pool, "method": method, "unit_id": unit, "at_ms": at}


def history(track_list, pool, base, every=DAY):
    """One full natural delivery per track, spaced ``every`` apart."""
    actions = []
    for i, t in enumerate(track_list):
        duration = t["duration_seconds"] if isinstance(t, dict) else t[1]
        track_id = t["track_id"] if isinstance(t, dict) else t[0]
        actions += full(f"h{pool}{i}", track_id, pool, base + i * every, duration)
    return actions


def scenario(fid, tags, track_list, pools, actions, pol=None, config=None, tape=None):
    return {"fixture_id": fid, "tags": tags, "tracks": track_list,
            "pools": [{"pool_id": p, "kind": k, "members": list(m)} for p, k, m in pools],
            "policy": pol or OFF, "config": config or {}, "actions": actions,
            "tape": tape or {}}


def base_config(recency="hybrid", floors=((30, 10), (70, 25))):
    return {"recency": recency, "floors": [list(f) for f in floors]}


# --- scenarios ---------------------------------------------------------------

def connected_slice():
    """Tracer bullet: shuffle B -> play from the queue (full, partial, brief,
    unreached) -> save/reload mid-way -> more listening."""
    ts = tracks(12)
    ids = [t["track_id"] for t in ts]
    actions = history(ts[:4], "all", T0 - 60 * DAY, every=DAY)
    t = T0 - 2 * DAY
    actions += [shuffle("slice-b", "all", "candidate_b", t)]
    actions += partial("p1", None, "all", t + HOUR, 45, from_queue=("all", 0))
    actions += partial("p2", None, "all", t + 2 * HOUR, 12, from_queue=("all", 1))
    actions += full("p3", None, "all", t + 3 * HOUR, 200, from_queue=("all", 2))
    return scenario("connected-slice", ["connected_slice", "partial_exposure", "brief_skip",
                                        "unreached", "queue_playback", "reload"],
                    ts, [("all", "all_songs", ids)], actions, config=base_config())


def methods_default():
    """A, B and uniform on one unchanged state; generation never edits history."""
    ts = tracks(40)
    ids = [t["track_id"] for t in ts]
    actions = history(ts[:12], "all", T0 - 40 * DAY, every=DAY)
    actions += history(ts[12:20], "all", T0 - 40 * DAY + 12 * DAY, every=DAY)
    t = T0 - DAY
    for i, m in enumerate(("candidate_a", "candidate_b", "fresh_uniform", "weights_only",
                           "oldest_first")):
        actions.append(shuffle(f"md-{m}", "all", m, t + i))
    return scenario("methods-default", ["candidate_a", "candidate_b", "fresh_uniform",
                                        "stable_queue", "history_unchanged_by_generation"],
                    ts, [("all", "all_songs", ids)], actions, config=base_config())


def credit_boundaries():
    s = T0
    ts = [track("c20", 20), track("c160", 160), track("c60", 60), track("c300", 300),
          track("c600", 600)]
    ids = [t["track_id"] for t in ts]
    a = partial("a1", "c160", "all", s, 20)
    a += partial("a2", "c160", "all", s + 10 * DAY, 20)          # 20s + 20s: no credit
    a += partial("a3", "c160", "all", s + 20 * DAY, 40)          # 40s: credited in full
    a += partial("a4", "c160", "all", s + 30 * DAY, 40)          # 40s more: 80s qualifies
    a += full("a5", "c160", "all", s + 40 * DAY, 160)            # repeat qualifies on its own
    a += partial("a6", "c160", "all", s + 50 * DAY, 100)         # listened: no meaningful event
    a += partial("a7", "c60", "all", s + 60 * DAY, 30)           # exactly 30s: meaningful only
    a += partial("a8", "c300", "all", s + 70 * DAY, 120)         # 120 of a 240s claim
    a += partial("a9", "c300", "all", s + 80 * DAY, 120)         # second 120 completes it
    a += partial("a10", "c600", "all", s + 90 * DAY, 29.999)     # just under: no exposure
    return scenario("credit-boundaries", ["pending_encounter_credit", "threshold", "repeat",
                                          "meaningful_only_when_open", "brief_skip"],
                    ts, [("all", "all_songs", ids)], a, config=base_config())


def short_tracks():
    s = T0
    ts = [track("s10", 10), track("s20", 20), track("s29", 29.5), track("s40", 40)]
    ids = [t["track_id"] for t in ts]
    a = full("n1", "s10", "all", s, 10)                          # natural end qualifies
    a += [{"op": "start", "encounter_id": "n2", "track_id": "s20", "source_pool": "all",
           "at_ms": s + DAY},
          checkpoint("n2", 200, s + DAY + 1000, seeked=True),
          {"op": "end", "encounter_id": "n2", "reason": "natural_completion", "natural_end": True,
           "seek_to_end": True, "at_ms": s + DAY + 1000}]        # seek to the end: no
    a += partial("n3", "s29", "all", s + 2 * DAY, 29.0, reason="interrupted")
    a += full("n4", "s29", "all", s + 3 * DAY, 29.5)
    a += partial("n5", "s40", "all", s + 4 * DAY, 39.999)        # long track: needs 30 credit
    return scenario("short-tracks", ["short_track_natural_end", "seek_to_end", "interrupted"],
                    ts, [("all", "all_songs", ids)], a, config=base_config())


def delivery_flags():
    s = T0
    ts = [track("d1", 300), track("d2", 300)]
    ids = [t["track_id"] for t in ts]
    a = [{"op": "start", "encounter_id": "f1", "track_id": "d1", "source_pool": "all", "at_ms": s}]
    a += [checkpoint("f1", 10, s + 10_000)]
    a += [checkpoint("f1", 20, s + 20_000, paused=True)]          # paused: no credit
    a += [checkpoint("f1", 40, s + 30_000, seeked=True)]          # a 20s jump: no credit
    a += [checkpoint("f1", 50, s + 40_000, buffering=True)]       # stalled: no credit
    a += [checkpoint("f1", 60, s + 50_000, muted=True)]           # known muted: no credit
    a += [checkpoint("f1", 70, s + 60_000)]                       # 20s delivered so far
    a += [{"op": "reload", "at_ms": s + 60_000}]                  # save/reload mid-encounter
    a += [checkpoint("f1", 80, s + 70_000)]                       # 30s: meaningful at exactly 30
    a += [{"op": "end", "encounter_id": "f1", "reason": "skipped", "natural_end": False,
           "final_position_seconds": 90.0, "at_ms": s + 80_000}]  # final interval banked
    a += [{"op": "start", "encounter_id": "f2", "track_id": "d2", "source_pool": "all",
           "at_ms": s + DAY}]
    a += [checkpoint("f2", 100, s + DAY + 100_000)]
    a += [{"op": "reload", "at_ms": s + DAY + 100_000}]
    a += [{"op": "end", "encounter_id": "f2", "reason": "skipped", "natural_end": False,
           "final_position_seconds": 100.0, "at_ms": s + DAY + 100_500}]  # no new audio
    return scenario("delivery-flags", ["pause", "seek", "buffering", "mute", "final_interval",
                                       "reload_mid_encounter", "recovery"],
                    ts, [("all", "all_songs", ids)], a, config=base_config())


def cycles_and_membership():
    s = T0
    ts = tracks(6)
    ids = [t["track_id"] for t in ts]
    a = history(ts[:3], "all", s, every=DAY)
    a += [{"op": "membership", "pool": "all", "remove": ["t0000"], "at_ms": s + 10 * DAY}]
    a += [{"op": "membership", "pool": "all", "add": ["t0000"], "at_ms": s + 11 * DAY}]  # restores closed
    a += [{"op": "membership", "pool": "all", "remove": ["t0004"], "at_ms": s + 12 * DAY}]  # cancel open
    a += full("c4", "t0003", "all", s + 13 * DAY, 180 + 3)
    a += full("c5", "t0005", "all", s + 14 * DAY, 180 + 5)        # last open closes: rollover
    a += [{"op": "membership", "pool": "all", "add": ["t0004"], "at_ms": s + 15 * DAY}]  # rolled over: opens
    a += [{"op": "membership", "pool": "all", "remove": ids, "at_ms": s + 16 * DAY}]  # empty, dormant
    a += [{"op": "membership", "pool": "all", "add": ["t0001", "t0002"], "at_ms": s + 17 * DAY}]
    a += full("c6", "t0001", "all", s + 18 * DAY, 181)
    a += [{"op": "membership", "pool": "all", "remove": ["t0002"], "at_ms": s + 19 * DAY}]
    a += [{"op": "membership", "pool": "all", "add": ["t0002"], "at_ms": s + 20 * DAY}]  # re-add: new cycle claim
    a += [{"op": "membership", "pool": "sleep", "add": ["t0002"], "at_ms": s + 21 * DAY}]
    return scenario("cycles-and-membership", ["cycle_rollover", "tombstone", "claim_cancelled",
                                              "dormant_pool", "new_id_opens_claim",
                                              "removal_rollover"],
                    ts, [("all", "all_songs", ids), ("sleep", "playlist", [])], a,
                    config=base_config())


def _recency_fixture(fid, model):
    """Exact day/listen anchors for one recency model, plus the queue they shape."""
    ts = tracks(24)
    ids = [t["track_id"] for t in ts]
    s = T0 - 10 * DAY
    a = history(ts[:20], "all", s, every=HOUR)
    t = T0
    a += full("r1", "t0020", "all", t - 7 * DAY, 200)
    a += full("r2", "t0021", "all", t - 7 * DAY + HOUR, 200)
    for i in range(28):                                          # 28 more listens after r2
        a += full(f"r3-{i}", ts[i % 20]["track_id"], "all", t - 6 * DAY + i * HOUR, 180 + (i % 20))
    a += full("r4", "t0022", "all", t - HOUR, 200)
    a += full("r5", "t0023", "all", t - HOUR + 600_000, 200)
    a += [shuffle(f"rec-{model}", "all", "candidate_b", t)]
    return scenario(fid, [f"recency_{model}", "hard_guard_boundary"], ts,
                    [("all", "all_songs", ids)], a, config=base_config(recency=model))


def recency_hybrid():
    return _recency_fixture("recency-hybrid", "hybrid")


def recency_time_only():
    return _recency_fixture("recency-time-only", "time_only")


def recency_count_only():
    return _recency_fixture("recency-count-only", "count_only")


def floors_small_pools():
    """Pools of 5, 12 and 30: horizons clip, floors relax to what exists."""
    ts = tracks(30)
    ids = [t["track_id"] for t in ts]
    a = []
    pools = [("p5", "playlist", ids[:5]), ("p12", "playlist", ids[:12]), ("p30", "playlist", ids)]
    t = T0
    for pool in ("p5", "p12", "p30"):
        a += history(ts[: {"p5": 2, "p12": 9, "p30": 12}[pool]], pool, t, every=HOUR)
        t += DAY
        for m in ("candidate_a", "candidate_b"):
            a.append(shuffle(f"fl-{pool}-{m}", pool, m, t))
        t += HOUR
    return scenario("floors-small-pools", ["small_pool", "feasible_floor", "relaxation_witness"],
                    ts, pools + [("all", "all_songs", ids)], a, config=base_config())


def floors_all_recent():
    """Every track is hard-recent: the guard cannot be honored and must say so."""
    ts = tracks(14)
    ids = [t["track_id"] for t in ts]
    a = history(ts, "all", T0 - DAY, every=600_000)
    t = T0 - DAY + 14 * 600_000
    for i, m in enumerate(("candidate_a", "candidate_b", "weights_only")):
        a.append(shuffle(f"ar-{m}", "all", m, t + i))
    return scenario("floors-all-recent", ["hard_fallback", "least_recent_fallback",
                                          "fallback_witness"],
                    ts, [("all", "all_songs", ids)], a, config=base_config())


def diversity_pressure():
    """One artist, one album: every pick relaxes; floors still hold."""
    ts = tracks(30, artist=lambda i: "solo", album=lambda i: "one")
    ids = [t["track_id"] for t in ts]
    a = history(ts[:8], "all", T0 - 60 * DAY, every=HOUR)
    for i, m in enumerate(("candidate_a", "candidate_b", "weights_only")):
        a.append(shuffle(f"dv-{m}", "all", m, T0 + i))
    return scenario("diversity-pressure", ["diversity_relaxation", "album_before_artist",
                                           "floor_not_reduced_by_diversity"],
                    ts, [("all", "all_songs", ids)], a, config=base_config())


def unknown_metadata():
    """Empty artist/album is missing, never one shared act or release."""
    ts = [track(f"u{i}", 200, artist="" if i % 2 else "same", album="" if i % 3 else "disc")
          for i in range(20)]
    ids = [t["track_id"] for t in ts]
    a = history(ts[:5], "all", T0 - 60 * DAY, every=HOUR)
    a.append(shuffle("um-a", "all", "candidate_a", T0))
    return scenario("unknown-metadata", ["unknown_metadata"], ts,
                    [("all", "all_songs", ids)], a, config=base_config())


def preferences():
    ts = tracks(16)
    for t, p in zip(ts, ["less", "neutral", "liked", "favorite"] * 4):
        t["preference"] = p
    ids = [t["track_id"] for t in ts]
    a = history(ts[:6], "all", T0 - 60 * DAY, every=HOUR)
    a.append(shuffle("pr-a", "all", "candidate_a", T0))
    a.append(shuffle("pr-b", "all", "candidate_b", T0 + 1))
    a.append({"op": "preference", "track_id": "t0009", "preference": "favorite", "at_ms": T0 + 2})
    a.append({"op": "preference", "track_id": "t0012", "preference": "neutral", "at_ms": T0 + 3})
    a.append(shuffle("pr-b2", "all", "candidate_b", T0 + 4))  # matched swap, same upstream draws
    return scenario("preferences", ["preference_multipliers", "coverage_lane_omits_preference",
                                    "matched_swap"], ts, [("all", "all_songs", ids)], a,
                    config=base_config())


def race_ties():
    """Hand-set keys: an exact tie goes to the lower id; adjacent representable
    keys are ordered by key, never by a tolerance."""
    import struct
    ts = tracks(6)
    ids = [t["track_id"] for t in ts]
    base = 0.5
    adjacent = struct.unpack(">d", struct.pack(">Q", struct.unpack(">Q", struct.pack(">d", base))[0] + 1))[0]
    tie = {"tape": {"weights-only": {
        "race_keys": {"t0000": {"flexible": base.hex()}, "t0001": {"flexible": base.hex()},
                      "t0002": {"flexible": adjacent.hex()}, "t0003": {"flexible": (0.25).hex()},
                      "t0004": {"flexible": (0.75).hex()}, "t0005": {"flexible": (0.75).hex()}},
        "upstream_uniforms": {t: {"flexible": "0x0.0000000000000p+0"} for t in ids},
        "tie_keys": {t: "0x1.8p-2" for t in ids},
        "fisher_yates": [], "reserved": {"first": [], "second": []}}}}
    a = [shuffle("weights-only", "all", "weights_only", T0)]
    return scenario("race-ties", ["exact_tie", "adjacent_keys"], ts,
                    [("all", "all_songs", ids)], a, config=base_config(), tape=tie["tape"])


def _shared_library(n=6):
    ts = tracks(n)
    return ts, [t["track_id"] for t in ts]


def routing_none():
    ts, ids = _shared_library()
    a = history(ts[:2], "sleep", T0 - 5 * DAY, every=HOUR)
    a += partial("x1", ids[2], "sleep", T0 - 4 * DAY, 40)
    a += [shuffle("rn-a", "all", "candidate_a", T0)]
    return scenario("routing-none", ["route_none", "no_hidden_global_recency"], ts,
                    [("all", "all_songs", ids), ("sleep", "playlist", ids)],
                    a, pol=policy(), config=base_config())


def routing_partial():
    ts, ids = _shared_library()
    a = history(ts[:2], "sleep", T0 - 5 * DAY, every=HOUR)
    a += partial("x1", ids[2], "sleep", T0 - 4 * DAY, 40)          # meaningful in the source
    a += partial("x2", ids[3], "sleep", T0 - 3 * DAY, 10)          # brief: nothing anywhere
    a += [shuffle("rp-a", "all", "candidate_b", T0)]
    return scenario("routing-partial", ["route_partial", "partial_never_closes_claim",
                                        "no_hard_from_partial"], ts,
                    [("all", "all_songs", ids), ("sleep", "playlist", ids)],
                    a, pol=policy(all_songs="partial"), config=base_config())


def routing_full():
    ts, ids = _shared_library()
    a = full("y1", ids[0], "sleep", T0 - 5 * DAY, 180)
    a += partial("y2", ids[1], "sleep", T0 - 4 * DAY, 40)          # meaningful only: partial
    a += partial("y3", ids[2], "sleep", T0 - 3 * DAY, 80)          # 80 of 90: qualifies
    a += [shuffle("rf-a", "all", "candidate_b", T0 - HOUR)]
    a += [shuffle("rf-s", "sleep", "candidate_b", T0)]
    return scenario("routing-full", ["route_full", "full_closes_destination_claim",
                                     "full_advances_counter", "mixed_pool_partial"], ts,
                    [("all", "all_songs", ids), ("sleep", "playlist", ids)],
                    a, pol=policy(all_songs="full"), config=base_config())


def routing_overrides():
    ts, ids = _shared_library()
    ov = {("sleep", "all"): "none", ("workout", "all"): "partial", ("favs", "all"): "full",
          ("favs", "sleep"): "full"}
    a = full("o1", ids[0], "workout", T0 - 9 * DAY, 180)
    a += full("o2", ids[1], "favs", T0 - 8 * DAY, 181)
    a += full("o3", ids[2], "sleep", T0 - 7 * DAY, 182)
    a += [{"op": "policy", "policy": policy(all_songs="full", playlists="partial", overrides=ov),
           "at_ms": T0 - 6 * DAY}]                                   # general default moves
    a += full("o4", ids[3], "sleep", T0 - 5 * DAY, 183)             # explicit none stays none
    a += full("o5", ids[4], "other", T0 - 4 * DAY, 184)             # inherits full for All Songs
    a += [{"op": "policy", "policy": policy(all_songs="none", playlists="partial", overrides=ov),
           "at_ms": T0 - 3 * DAY}]
    a += full("o6", ids[5], "other", T0 - 2 * DAY, 184)             # inheriting: follows to none
    a += [{"op": "policy", "policy": policy(all_songs="none", playlists="none",
                                             overrides={("workout", "all"): "inherit"}),
           "at_ms": T0 - DAY}]                                       # reversion to inheritance
    a += full("o7", ids[0], "workout", T0 - HOUR, 180)              # no effect on All Songs now
    a += [shuffle("ro-a", "all", "candidate_b", T0)]
    return scenario("routing-overrides", ["explicit_exception", "inherited_default",
                                          "default_change", "reversion_to_inheritance",
                                          "independent_routes"], ts,
                    [("all", "all_songs", ids), ("sleep", "playlist", ids),
                     ("workout", "playlist", ids), ("favs", "playlist", ids),
                     ("other", "playlist", ids)],
                    a, pol=policy(overrides=ov), config=base_config())


def no_recursive_imports():
    """A full A->B and B->C never carries an effect onward: only the original
    source encounter is imported, once per destination."""
    ts, ids = _shared_library()
    a = full("z1", ids[0], "p", T0 - 5 * DAY, 180)
    a += [{"op": "policy", "policy": policy(playlists="full"), "at_ms": T0 - 4 * DAY}]
    a += full("z2", ids[1], "p", T0 - 3 * DAY, 181)
    a += full("z3", ids[2], "q", T0 - 2 * DAY, 182)                  # q's own listen: r and all import it
    a += [shuffle("nr-p", "p", "candidate_b", T0), shuffle("nr-q", "q", "candidate_b", T0 + 1)]
    return scenario("no-recursive-imports", ["no_recursive_import", "no_duplicate_listen"],
                    ts, [("all", "all_songs", ids), ("p", "playlist", ids),
                         ("q", "playlist", ids), ("r", "playlist", ids)],
                    a, pol=policy(), config=base_config())


def history_application():
    ts, ids = _shared_library()
    a = history(ts[:3], "sleep", T0 - 20 * DAY, every=DAY)
    a += partial("ha-x", ids[3], "sleep", T0 - 16 * DAY, 45)
    on = {"op": "policy", "policy": policy(all_songs="full"), "at_ms": T0 - 14 * DAY,
          "apply_history": True}
    a += [{"op": "policy", "policy": policy(all_songs="partial"), "at_ms": T0 - 15 * DAY}]
    a += [shuffle("ha-q1", "all", "candidate_b", T0 - 14 * DAY - HOUR)]
    a += [on]                                                    # on: saved history reprojected
    a += [shuffle("ha-q2", "all", "candidate_b", T0 - 14 * DAY + HOUR)]
    a += full("ha-y", ids[4], "sleep", T0 - 13 * DAY, 184)
    a += [{"op": "policy", "policy": policy(), "at_ms": T0 - 12 * DAY}]  # off, unchecked
    a += full("ha-z", ids[5], "sleep", T0 - 11 * DAY, 185)        # future only: no effect
    a += [shuffle("ha-q3", "all", "candidate_b", T0 - 10 * DAY)]
    again = {"op": "policy", "policy": policy(), "at_ms": T0 - 9 * DAY, "apply_history": True}
    a += [dict(again), dict(again, at_ms=T0 - 8 * DAY)]           # repeated: identical
    a += [{"op": "policy", "policy": policy(all_songs="full"), "at_ms": T0 - 7 * DAY,
           "apply_history": True}]                                # re-enables over the same range
    a += [shuffle("ha-q4", "all", "candidate_b", T0 - 6 * DAY)]
    # a listen that qualifies at a checkpoint, well before its end: reprojection
    # under the very same policy must land on the identical state
    a += [{"op": "start", "encounter_id": "ha-w", "track_id": ids[0], "source_pool": "sleep",
           "at_ms": T0 - 5 * DAY},
          checkpoint("ha-w", 120, T0 - 5 * DAY + 120_000),
          {"op": "end", "encounter_id": "ha-w", "reason": "natural_completion", "natural_end": True,
           "final_position_seconds": 200.0, "at_ms": T0 - 5 * DAY + 200_000}]
    a += [{"op": "policy", "policy": policy(all_songs="full"), "apply_history": True,
           "at_ms": T0 - 4 * DAY}]
    a += [shuffle("ha-q5", "all", "candidate_b", T0 - 3 * DAY)]
    for i, action in enumerate(a):
        if action.get("apply_history"):
            action["history_scope"] = {"routes": [["sleep", "all"]],
                                       "start_seq": 0, "end_seq": i}
    return scenario("history-application", ["history_checkbox_off", "history_checkbox_on",
                                            "removes_earlier_import", "repeated_application",
                                            "original_time_recency", "stable_active_queue",
                                            "same_policy_reprojection_identical"],
                    ts, [("all", "all_songs", ids), ("sleep", "playlist", ids)],
                    a, pol=policy(all_songs="full"), config=base_config())


def claim_policy_source_only():
    """The experimental contrast: a full import refreshes recency and the
    destination counter but leaves its claim open."""
    ts, ids = _shared_library()
    a = history(ts[:3], "sleep", T0 - 20 * DAY, every=DAY)
    a += [shuffle("cs-q1", "all", "candidate_b", T0 - 18 * DAY + 2 * HOUR)]
    a += full("cs-d", ids[3], "all", T0 - 17 * DAY, 183)       # direct listening closes as usual
    a += [{"op": "membership", "pool": "all", "remove": [ids[3]], "at_ms": T0 - 16 * DAY}]
    a += [{"op": "membership", "pool": "all", "add": [ids[3]], "at_ms": T0 - 15 * DAY}]
    a += full("cs-e", ids[4], "sleep", T0 - 14 * DAY, 184)
    a += [shuffle("cs-q2", "all", "candidate_a", T0 - 13 * DAY)]
    return scenario("claim-policy-source-only", ["claim_policy_source_only"], ts,
                    [("all", "all_songs", ids), ("sleep", "playlist", ids)],
                    a, pol=policy(all_songs="full"),
                    config={**base_config(), "claim_policy": "source_only"})


def guard_exhausted():
    """Non-recent tracks run out before position 30 while open claims sit among
    the hard-recent ones. Built with the source-only contrast so recent tracks
    can hold open claims: 25 closed and long ago, 1 never listened, 20 recent."""
    ts = tracks(46)
    ids = [t["track_id"] for t in ts]
    a = history(ts[:25], "all", T0 - 40 * DAY, every=HOUR)
    a += history(ts[25:45], "sleep", T0 - 2 * DAY, every=HOUR)
    a += [{"op": "membership", "pool": "all", "add": ["t0045"], "at_ms": T0 - HOUR}]
    a += [shuffle("ge-a", "all", "candidate_a", T0), shuffle("ge-b", "all", "candidate_b", T0 + 1),
          shuffle("ge-w", "all", "weights_only", T0 + 2)]
    return scenario("guard-exhausted", ["guard_exhausted", "recent_open_claims"], ts,
                    [("all", "all_songs", ids[:45]), ("sleep", "playlist", ids[25:45])],
                    a, pol=policy(all_songs="full"),
                    config={**base_config(), "claim_policy": "source_only"})


def queue_edits():
    ts = tracks(20)
    ids = [t["track_id"] for t in ts]
    a = history(ts[:5], "all", T0 - 30 * DAY, every=HOUR)
    a += [shuffle("qe-q", "all", "candidate_b", T0 - DAY)]
    a += full("qe-p", None, "all", T0 - HOUR, 200, from_queue=("all", 3))
    a += [{"op": "queue_edit", "pool": "all", "action": "add", "entry_id": "x1",
           "track_id": ids[7], "after_entry_id": "qe-q:2", "at_ms": T0}]
    a += [{"op": "queue_edit", "pool": "all", "action": "add", "entry_id": "x2",
           "track_id": ids[3], "at_ms": T0 + 1}]                  # explicit duplicate
    a += [{"op": "queue_edit", "pool": "all", "action": "move", "entry_id": "qe-q:1",
           "to_index": 4, "at_ms": T0 + 2}]
    a += [{"op": "queue_edit", "pool": "all", "action": "remove", "entry_id": "qe-q:2",
           "at_ms": T0 + 3}]
    a += [{"op": "membership", "pool": "all", "add": ["n0000"], "at_ms": T0 + 4}]
    a += [{"op": "preference", "track_id": ids[9], "preference": "liked", "at_ms": T0 + 5}]
    a += [shuffle("qe-q2", "all", "candidate_b", T0 + DAY)]       # new pool, new preference
    a += full("qe-u", "n0000", "all", T0 + 2 * DAY, 200, from_queue=("all", 0))
    return scenario("queue-edits", ["explicit_duplicate", "queue_edit", "unreached",
                                    "membership_next_shuffle", "listening_never_reorders"],
                    ts + [track("n0000", 200)], [("all", "all_songs", ids)], a,
                    config=base_config())


def clocks_and_reloads():
    ts = tracks(8)
    ids = [t["track_id"] for t in ts]
    origin = 5_000_500_250                                        # a nonzero clock origin
    a = [{"op": "reload", "at_ms": origin}]
    a += full("k1", ids[0], "all", origin + DAY, 180)
    a += [{"op": "reload", "at_ms": origin + 2 * DAY}]
    a += [{"op": "reload", "at_ms": origin + 2 * DAY + 1}]
    a += full("k2", ids[1], "all", origin + 3 * DAY, 181)
    a += [shuffle("ck-a", "all", "candidate_a", origin + 4 * DAY)]
    a += [{"op": "reload", "at_ms": origin + 4 * DAY + 1}]
    return scenario("clocks-and-reloads", ["logical_clock", "nonzero_clock_origin",
                                           "save_reload_twice"], ts,
                    [("all", "all_songs", ids)], a, config=base_config())


def medium_pool():
    ts = tracks(120)
    ids = [t["track_id"] for t in ts]
    a = history(ts[:50], "all", T0 - 200 * DAY, every=DAY)
    a += history(ts[50:80], "all", T0 - 40 * DAY, every=DAY)
    for i in range(20):                                           # a recent cohort
        a += full(f"mr{i}", ts[80 + i]["track_id"], "all", T0 - 2 * DAY + i * 300_000, 180 + (80 + i) % 121)
    for i, m in enumerate(("candidate_a", "candidate_b", "fresh_uniform", "weights_only",
                           "oldest_first")):
        a.append(shuffle(f"mp-{m}", "all", m, T0 + i))
    return scenario("medium-pool", ["larger_pool", "recent_cohort", "all_methods"], ts,
                    [("all", "all_songs", ids)], a, config=base_config())


def scoped_history_epochs():
    ts = tracks(6, duration=lambda i: 200)
    ids = [t["track_id"] for t in ts]
    def pol(s="full", w="full"):
        return policy(overrides={("sleep", "all"): s, ("workout", "fav"): w})
    a = full("sh-s0", ids[0], "sleep", 0, 200)
    a += [{"op": "policy", "policy": pol("none")}]
    a += full("sh-s1", ids[1], "sleep", DAY, 200)
    a += full("sh-w0", ids[0], "workout", 2 * DAY, 200)
    start = len(a)
    a += full("sh-w1", ids[1], "workout", 3 * DAY, 200)
    end = len(a)
    a += [{"op": "policy", "policy": pol("none", "none")}]
    a += full("sh-w2", ids[2], "workout", 4 * DAY, 200)
    a += full("sh-direct", ids[3], "fav", 5 * DAY, 200)
    a += partial("sh-credit", ids[4], "fav", 6 * DAY, 40)
    a += [shuffle("sh-q", "fav", "candidate_b", 7 * DAY)]
    def apply(p, routes, lo, hi):
        return {"op": "policy", "policy": p, "apply_history": True,
                "history_scope": {"routes": routes, "start_seq": lo, "end_seq": hi}}
    remove = apply(pol("none", "none"), [["workout", "fav"]], start, end)
    a += [remove, {"op": "reload"}, remove]
    a += [apply(pol("partial", "none"), [["sleep", "all"]], 0, len(a))]
    a += [apply(pol("partial", "full"), [["workout", "fav"]], start, end)]
    a += [{"op": "reload"}]
    return scenario("scoped-history-epochs", ["scoped_history", "mixed_policy_epochs",
                    "unrelated_routes", "saved_range", "direct_listening", "repeated_application",
                    "original_time_recency", "stable_active_queue", "save_reload_twice"], ts,
                    [(p, "all_songs" if p == "all" else "playlist", ids)
                     for p in ("all", "sleep", "workout", "fav")], a, pol=pol(), config=base_config())


def scoped_history_credit():
    ts = tracks(3, duration=lambda i: 160)
    ids = [t["track_id"] for t in ts]
    a = full("hc-w0", ids[0], "workout", 0, 160)
    a += full("hc-w1", ids[1], "workout", DAY, 160)  # imported cycle rollover
    a += partial("hc-f0", ids[0], "fav", 2 * DAY, 40)
    a += partial("hc-s0", ids[2], "sleep", 3 * DAY, 40)
    a += [{"op": "membership", "pool": "fav", "remove": [ids[0]]},
          {"op": "membership", "pool": "sleep", "remove": [ids[2]]}]
    apply = {"op": "policy", "policy": policy(), "apply_history": True,
             "history_scope": {"routes": [["workout", "fav"]], "start_seq": 0, "end_seq": 4}}
    a += [apply, {"op": "reload"}, apply,
          {"op": "membership", "pool": "fav", "add": [ids[0]]},
          {"op": "membership", "pool": "sleep", "add": [ids[2]]}]
    a += partial("hc-f1", ids[0], "fav", 4 * DAY, 40)
    return scenario("scoped-history-credit", ["scoped_history", "direct_credit",
                    "tombstone_credit", "changed_cycle_credit", "repeated_application"], ts,
                    [("workout", "playlist", ids[:2]), ("fav", "playlist", ids[:2]),
                     ("sleep", "playlist", ids)], a,
                    pol=policy(overrides={("workout", "fav"): "full"}), config=base_config())


SCENARIOS = [
    connected_slice, methods_default, credit_boundaries, short_tracks, delivery_flags,
    cycles_and_membership, recency_hybrid, recency_time_only, recency_count_only,
    floors_small_pools, floors_all_recent, diversity_pressure, unknown_metadata,
    preferences, race_ties, routing_none, routing_partial, routing_full, routing_overrides,
    no_recursive_imports, history_application, claim_policy_source_only,
    guard_exhausted, queue_edits,
    clocks_and_reloads, medium_pool, scoped_history_epochs, scoped_history_credit,
]
