"""Portable draws: deterministic upstream uniforms and the recorded tape.

Contract section 9 and scoped section 4. Randomness is a hash stream over
length-prefixed UTF-8 fields (unsigned 32-bit big-endian length before each
field), so the same unit yields the same uniforms everywhere without sharing a
PRNG. A tape stores what a generator consumes: race keys and tie keys as
binary64 hex strings, Fisher-Yates and reservation choices as integers. The
upstream uniforms are kept beside them for audit; a native port reads the keys
and integers only.
"""

from __future__ import annotations

import hashlib
import math
import struct

DRAWS_VERSION = "recorded-integers-and-binary64-keys/1"


def stream_digest(fields: list[str]) -> bytes:
    """SHA-256 over domain-separated, length-prefixed UTF-8 fields."""
    h = hashlib.sha256()
    for f in fields:
        raw = f.encode("utf-8")
        h.update(struct.pack(">I", len(raw)))
        h.update(raw)
    return h.digest()


def uniform(fields: list[str]) -> float:
    """A binary64 in [0, 1) with 53 explicit bits, derived from the field list."""
    return (int.from_bytes(stream_digest(fields)[:8], "big") >> 11) / float(1 << 53)


def race_key(uniform_value: float, weight: float) -> float:
    """Exponential race key -ln(U)/weight for one track in one lane."""
    return -math.log(uniform_value) / weight


def hex_float(value: float) -> str:
    return float(value).hex()


def parse_hex(value: str) -> float:
    return float.fromhex(value)


def _identity(unit: dict, purpose: str, *rest: str) -> list[str]:
    """Allocation fields in order, then the child stream's own fields."""
    return [unit["allocation_version"], unit["root"], "m1-fixture", unit["fixture_id"],
            unit["method"], unit["unit_id"], purpose, *rest]


def fisher_yates_choices(unit: dict, n: int) -> list[int]:
    """Integer swap choices for i = n-1 .. 1: j = floor(U * (i + 1))."""
    return [int(uniform(_identity(unit, "fisher-yates", str(i))) * (i + 1))
            for i in range(n - 1, 0, -1)]


def shuffled_range(unit: dict, purpose: str, first: int, last: int) -> list[int]:
    """The positions first..last in Fisher-Yates order."""
    out = list(range(first, last + 1))
    for i in range(len(out) - 1, 0, -1):
        j = int(uniform(_identity(unit, purpose, str(i))) * (i + 1))
        out[i], out[j] = out[j], out[i]
    return out


def build_tape(unit: dict, weights_by_track: dict, lanes: list[str], n: int,
               reserve_range: tuple[int, int] | None = None) -> dict:
    """Record every draw a generation of ``unit`` consumes.

    ``weights_by_track`` maps track id to its flexible and coverage weights.
    The reservation range is Candidate B's second block (h1+1..h2); the first
    block is always 1..h1. An empty range records no draws.
    """
    race_keys, upstream = {}, {}
    for t in sorted(weights_by_track):
        race_keys[t], upstream[t] = {}, {}
        for lane in lanes:
            u = uniform(_identity(unit, "race", lane, t))
            u = min(max(u, 1e-300), 1.0 - 1e-16)  # keep U inside (0, 1)
            upstream[t][lane] = hex_float(u)
            race_keys[t][lane] = hex_float(race_key(u, weights_by_track[t][lane]))
    tape = {
        "draws_version": DRAWS_VERSION,
        "race_keys": race_keys,
        "upstream_uniforms": upstream,
        "fisher_yates": fisher_yates_choices(unit, n),
        "tie_keys": {t: hex_float(uniform(_identity(unit, "oldest-tie", t)))
                     for t in sorted(weights_by_track)},
    }
    if reserve_range is None or reserve_range[1] < reserve_range[0]:
        tape["reserved"] = {"first": [], "second": []}
    else:
        tape["reserved"] = {
            "first": shuffled_range(unit, "reserve-first", 1, reserve_range[0]),
            "second": shuffled_range(unit, "reserve-second", reserve_range[0] + 1,
                                     reserve_range[1]),
        }
    return tape


def load_keys(tape: dict) -> dict:
    """The race keys as binary64, in the lane each generation reads."""
    return {t: {lane: parse_hex(v) for lane, v in lanes.items()}
            for t, lanes in tape["race_keys"].items()}


def load_tape(tape: dict) -> dict:
    """A tape in the shape generators consume."""
    if tape.get("draws_version") != DRAWS_VERSION:
        raise ValueError("unsupported draws version")
    return {
        "race_keys": load_keys(tape),
        "fisher_yates": [int(x) for x in tape["fisher_yates"]],
        "tie_keys": {t: parse_hex(v) for t, v in tape["tie_keys"].items()},
        "reserved": {k: [int(x) for x in tape["reserved"][k]] for k in ("first", "second")},
    }
