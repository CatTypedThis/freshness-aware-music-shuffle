"""Ticket 12 planning probe. Synthetic inputs only; never opens genuine stores.

Run from the repository root. Measures representations, not Android performance.
Output is deterministic except timings; databases live in TemporaryDirectory.
"""
import hashlib
import json
from pathlib import Path
import random
import sqlite3
import sys
import tempfile
import uuid
import zlib

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from validation.listener import Track, World, canonical
from validation.methods import generate, snapshot, weights
from validation.draws import build_tape, load_tape
from validation.scenarios import tracks


def size(value):
    raw = canonical(value).encode()
    return {"json_bytes": len(raw), "zlib6_bytes": len(zlib.compress(raw, 6))}


def main():
    result = {"version": "ticket12-representation-probe/1", "synthetic_only": True,
              "scope": "cold synthetic v2 queue and proposed compact facts; not a phone benchmark",
              "assumptions": {"hours_per_day": 2, "track_seconds": 180,
                              "encounters_per_day": 40, "checkpoint_seconds": 15,
                              "days_per_year": 365}, "queues": []}
    for n in (2429, 10000):
        ts = [Track(**t) for t in tracks(n)]
        world = World(ts, [{"pool_id": "all", "kind": "all_songs",
                           "members": [t.track_id for t in ts]}],
                      {"general": {"all_songs": "none", "playlists": "none"}, "overrides": []})
        snap = snapshot(world, "all", 1_700_000_000_000)
        ws = {t: weights("hybrid", v, snap["now_ms"]) for t, v in snap["tracks"].items()}
        tape = build_tape({"allocation_version": "phone-probe/1", "root": "12",
                           "fixture_id": str(n), "method": "candidate_b", "unit_id": "q1"},
                          ws, ["coverage", "flexible"], n, (30, 70))
        g = generate(snap, "candidate_b", "q1", load_tape(tape)).to_dict()
        result["queues"].append({"tracks": n, "input": size(snap), "output": size(g),
                                 "tape": size(tape), "input_output_tape": size([snap, g, tape])})
    rng = random.Random(12)
    uid = lambda: str(uuid.UUID(int=rng.getrandbits(128)))
    with tempfile.TemporaryDirectory(prefix="music-ticket12-") as tmp:
        db = sqlite3.connect(Path(tmp) / "synthetic.db")
        db.execute("CREATE TABLE facts(id TEXT PRIMARY KEY, seq INTEGER UNIQUE, payload TEXT NOT NULL)")
        db.execute("CREATE TABLE checkpoints(id TEXT PRIMARY KEY, seq INTEGER UNIQUE, payload TEXT NOT NULL)")
        facts, points = [], []
        for i in range(40 * 365):
            encounter = uid()
            fact = {"event_id": uid(), "encounter_id": encounter, "sequence": i,
                    "track_id": uid(), "source_pool_id": "all", "pool_snapshot_hash": "a" * 64,
                    "started_at_ms": 1_700_000_000_000 + i * 180000,
                    "duration_seconds": 180.0, "delivered_seconds": 180.0,
                    "meaningful_at_ms": 1_700_000_000_000 + i * 180000 + 30000,
                    "qualified_at_ms": 1_700_000_000_000 + i * 180000 + 90000,
                    "natural_end": True, "source_qualified": True,
                    "listening_version": "listening/2", "numeric_policy": "binary64-exposure-1e-9/2",
                    "policy_epoch": i // 1000, "queue_id": uid(), "queue_entry_id": uid(),
                    "algorithm": "candidate_b", "config_hash": "b" * 64,
                    "provenance": "generated_sequential", "date": "2026-11-30",
                    "epoch_zone": "Asia/Shanghai", "health": "intact"}
            payload = canonical(fact)
            facts.append(payload)
            db.execute("INSERT INTO facts VALUES(?,?,?)", (fact["event_id"], i, payload))
            for j in range(12):
                point = canonical({"event_id": uid(), "encounter_id": encounter,
                                   "sequence": i * 12 + j, "kind": "checkpoint",
                                   "position_seconds": (j + 1) * 15.0,
                                   "delivered_seconds": (j + 1) * 15.0,
                                   "run_id": uid(), "monotonic_ms": i * 180000 + (j + 1) * 15000,
                                   "utc_ms": 1_700_000_000_000 + i * 180000 + (j + 1) * 15000,
                                   "flags": {"paused": False, "seeking": False,
                                             "buffering": False, "known_muted": False}})
                points.append(point)
                db.execute("INSERT INTO checkpoints VALUES(?,?,?)", (uid(), i * 12 + j, point))
        db.commit()
        total_bytes = (Path(tmp) / "synthetic.db").stat().st_size
        db.execute("DROP TABLE checkpoints")
        db.commit()
        db.execute("VACUUM")
        facts_bytes = (Path(tmp) / "synthetic.db").stat().st_size
        result["year"] = {"fact_count": len(facts), "checkpoint_count": len(points),
                          "facts_jsonl_bytes": len(("\n".join(facts)).encode()),
                          "facts_zlib6_bytes": len(zlib.compress(("\n".join(facts)).encode(), 6)),
                          "checkpoints_jsonl_bytes": len(("\n".join(points)).encode()),
                          "checkpoints_zlib6_bytes": len(zlib.compress(("\n".join(points)).encode(), 6)),
                          "sqlite_facts_only_bytes_after_vacuum": facts_bytes,
                          "sqlite_total_bytes": total_bytes}
        db.close()
    result["script_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    out = Path(__file__).with_name("12-storage-probe-20261130.json")
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
