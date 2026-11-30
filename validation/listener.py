"""listening/3: countable playback, exposure, qualification and routing.

Implements consolidated spec section 3 as pure state transitions over a
logical UTC millisecond clock. Nothing here reads a system clock, a file or a
socket, so every run is reproducible and replayable.

Vocabulary (CONTEXT.md and spec section 3):

- playback encounter: one continuous attempt to hear a track in one source pool
- countable playback time: delivered audio while playing and not paused,
  seeking, buffering or known-muted; delivery totals include brief encounters
- coverage credit: countable time of an encounter that reached 30 seconds.
  Credit for the whole encounter is banked once at that boundary, then per
  increment; two 20-second encounters never add up
- qualification: credit in the current pool cycle reaches
  max(30, min(240, duration/2)); a track under 30 seconds qualifies only at
  its natural end
- coverage claim: one per pool member per cycle, closed by a qualification in
  that pool or by an authorized full import, never by a partial import
- route: how listening in a source pool affects another destination pool
  (none / partial / full), resolved per encounter from the policy in force
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field

LISTENING_VERSION = "listening/3"
NUMERIC_POLICY = "binary64-exposure-1e-9/2"
EXPOSURE_TOLERANCE_SECONDS = 1e-9

MEANINGFUL_EXPOSURE_SECONDS = 30.0
LISTEN_MIN_SECONDS = 30.0
LISTEN_MAX_SECONDS = 240.0

PREFERENCES = ("less", "neutral", "liked", "favorite")
ROUTE_MODES = ("none", "partial", "full")
# full_authorized_only: a permitted full import closes the destination's claim.
# source_only: the experimental contrast; it refreshes recency and the counter
# but leaves the destination claim open.
CLAIM_POLICIES = ("full_authorized_only", "source_only")
PROVENANCE = ("queue", "manual", "replay", "repeat")
COUNTABLE_FLAGS = ("paused", "seeked", "buffering", "muted")


class ContractError(ValueError):
    """An action the listening contract does not permit."""


def canonical(obj: object) -> str:
    """Canonical UTF-8 JSON: sorted keys, no NaN or Infinity."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":"))


def digest(obj: object) -> str:
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def listened_threshold(duration_seconds: float) -> float:
    """Credit required to qualify a track of this duration."""
    return max(LISTEN_MIN_SECONDS, min(LISTEN_MAX_SECONDS, duration_seconds / 2.0))


def reaches_threshold(seconds: float, threshold: float) -> bool:
    """Threshold comparison under the binary64 exposure tolerance."""
    return seconds >= threshold - EXPOSURE_TOLERANCE_SECONDS


@dataclass
class Track:
    """Library metadata; only the explicit preference changes after import."""
    track_id: str
    artist: str
    album: str
    duration_seconds: float
    preference: str = "neutral"


@dataclass
class DestTrack:
    """A track's derived listening state inside one destination pool."""

    last_listen_ms: int | None = None   # last effective full listen
    q_at_listen: int | None = None      # pool counter value right after it
    exposure_ms: int | None = None      # last meaningful-exposure effect
    q_at_exposure: int | None = None    # pool counter value at that exposure
    credit: float = 0.0                 # exposure credited to the open claim

    def to_dict(self) -> dict:
        return {
            "last_listen_ms": self.last_listen_ms,
            "q_at_listen": self.q_at_listen,
            "exposure_ms": self.exposure_ms,
            "q_at_exposure": self.q_at_exposure,
            "credit": self.credit,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "DestTrack":
        return cls(d["last_listen_ms"], d["q_at_listen"], d["exposure_ms"],
                   d["q_at_exposure"], float(d["credit"]))

    def listens_ago(self, counter: int) -> int | None:
        """Other effective qualifying events in this pool since the last full listen."""
        return None if self.q_at_listen is None else counter - self.q_at_listen


@dataclass
class Claim:
    status: str = "open"  # open | closed
    opened_seq: int = 0   # action index at which this claim opened

    def to_dict(self) -> dict:
        return {"status": self.status, "opened_seq": self.opened_seq}


@dataclass
class Tombstone:
    """A removed member's claim status, kept for the rest of its cycle."""

    cycle: int
    status: str
    opened_seq: int

    def to_dict(self) -> dict:
        return {"cycle": self.cycle, "status": self.status, "opened_seq": self.opened_seq}


@dataclass
class Pool:
    pool_id: str
    kind: str  # all_songs | playlist
    members: list[str] = field(default_factory=list)
    cycle: int = 1
    tracks: dict[str, DestTrack] = field(default_factory=dict)
    claims: dict[str, Claim] = field(default_factory=dict)
    tombstones: dict[str, Tombstone] = field(default_factory=dict)
    counter: int = 0     # effective qualifying events in this destination
    dormant: bool = False

    def to_dict(self) -> dict:
        return {
            "pool_id": self.pool_id, "kind": self.kind, "members": list(self.members),
            "cycle": self.cycle, "counter": self.counter, "dormant": self.dormant,
            "tracks": {t: d.to_dict() for t, d in sorted(self.tracks.items())},
            "claims": {t: c.to_dict() for t, c in sorted(self.claims.items())},
            "tombstones": {t: b.to_dict() for t, b in sorted(self.tombstones.items())},
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Pool":
        return cls(
            d["pool_id"], d["kind"], list(d["members"]), d["cycle"],
            {t: DestTrack.from_dict(x) for t, x in d["tracks"].items()},
            {t: Claim(x["status"], x["opened_seq"]) for t, x in d["claims"].items()},
            {t: Tombstone(x["cycle"], x["status"], x["opened_seq"])
             for t, x in d["tombstones"].items()},
            d["counter"], d["dormant"],
        )

    def is_listened(self, track_id: str) -> bool:
        claim = self.claims.get(track_id)
        return claim is not None and claim.status == "closed"


@dataclass
class Encounter:
    encounter_id: str
    track_id: str
    source_pool: str
    provenance: str
    queue_entry_id: str | None
    policy_epoch: int
    policy: dict          # routing policy snapshotted when playback began
    started_ms: int
    countable_seconds: float = 0.0
    last_position_seconds: float = 0.0
    credit_given: float = 0.0   # of this encounter's countable time, already credited
    reached_exposure: bool = False
    meaningful_fired: bool = False
    qualified: bool = False
    meaningful_ms: int | None = None   # when the exposure fired
    qualified_ms: int | None = None    # when the qualification fired
    partial_dests: set = field(default_factory=set)  # destinations already given a partial effect
    ended: bool = False

    def to_dict(self) -> dict:
        return {
            "encounter_id": self.encounter_id, "track_id": self.track_id,
            "source_pool": self.source_pool, "provenance": self.provenance,
            "queue_entry_id": self.queue_entry_id, "policy_epoch": self.policy_epoch,
            "policy": copy.deepcopy(self.policy),
            "started_ms": self.started_ms, "countable_seconds": self.countable_seconds,
            "last_position_seconds": self.last_position_seconds,
            "credit_given": self.credit_given, "reached_exposure": self.reached_exposure,
            "meaningful_fired": self.meaningful_fired, "qualified": self.qualified,
            "meaningful_ms": self.meaningful_ms, "qualified_ms": self.qualified_ms,
            "partial_dests": sorted(self.partial_dests), "ended": self.ended,
        }


@dataclass
class Queue:
    queue_id: str
    pool_id: str
    entries: list[dict]  # {"entry_id", "track_id", "explicit"}, stable order
    generation_digest: str
    method: str
    unit_id: str

    def view(self) -> dict:
        return {
            "queue_id": self.queue_id, "pool_id": self.pool_id,
            "entries": [dict(e) for e in self.entries],
            "generation_digest": self.generation_digest,
            "method": self.method, "unit_id": self.unit_id,
        }


def validate_policy(policy: dict) -> dict:
    """Check a routing policy's shape and return a normalized copy."""
    if not isinstance(policy, dict) or set(policy) != {"general", "overrides"}:
        raise ContractError("policy needs exactly general and overrides")
    general = policy["general"]
    if not isinstance(general, dict) or set(general) != {"all_songs", "playlists"}:
        raise ContractError("policy.general needs all_songs and playlists")
    for value in general.values():
        if value not in ROUTE_MODES:
            raise ContractError(f"unknown route mode {value!r}")
    overrides = []
    for o in policy["overrides"]:
        if not isinstance(o, dict) or set(o) != {"source", "destination", "mode"}:
            raise ContractError("override needs source, destination and mode")
        if o["mode"] == "inherit":
            continue  # reversion to inheritance removes the exception
        if o["mode"] not in ROUTE_MODES:
            raise ContractError(f"unknown override mode {o['mode']!r}")
        if o["source"] == o["destination"]:
            raise ContractError("a pool's own listening is direct, not a route")
        overrides.append({"source": o["source"], "destination": o["destination"], "mode": o["mode"]})
    return {"general": dict(general), "overrides": overrides}


def resolve_route(policy: dict, source_pool: Pool, dest_pool: Pool) -> str:
    """Effective route for one source/destination pair under one policy.

    An explicit exception for that route wins; otherwise the destination's
    general default applies. A pool's own listening is always direct (full).
    """
    if source_pool.pool_id == dest_pool.pool_id:
        return "full"
    for o in policy["overrides"]:
        if o["source"] == source_pool.pool_id and o["destination"] == dest_pool.pool_id:
            return o["mode"]
    key = "all_songs" if dest_pool.kind == "all_songs" else "playlists"
    return policy["general"][key]


class World:
    """All pools, queues, the open encounter and the journal of source facts."""

    def __init__(self, tracks: list[Track], pools: list[dict], policy: dict,
                 claim_policy: str = "full_authorized_only"):
        if claim_policy not in CLAIM_POLICIES:
            raise ContractError("unknown claim policy")
        self.claim_policy = claim_policy
        self.tracks: dict[str, Track] = {}
        for t in tracks:
            if t.preference not in PREFERENCES:
                raise ContractError(f"unknown preference {t.preference!r}")
            if not t.duration_seconds > 0:
                raise ContractError(f"{t.track_id} needs a positive duration")
            self.tracks[t.track_id] = t
        self.policy = validate_policy(policy)
        self.policy_epoch = 0
        self.clock_ms = 0
        self.source_ordinal = 0
        self.seq = 0
        self.encounter: Encounter | None = None
        self.queues: dict[str, Queue] = {}
        self.facts: list[dict] = []  # replayable membership/policy/source facts
        self.pools: dict[str, Pool] = {}
        self.initial_pools = [
            {"pool_id": p["pool_id"], "kind": p["kind"], "members": list(p["members"])}
            for p in pools]
        for p in self.initial_pools:
            if p["kind"] not in ("all_songs", "playlist"):
                raise ContractError(f"unknown pool kind {p['kind']!r}")
            pool = Pool(p["pool_id"], p["kind"])
            self.pools[pool.pool_id] = pool
            self._insert(pool, p["members"], [])
        self._journal({"kind": "policy", "policy": copy.deepcopy(self.policy), "epoch": 0})

    # --- journal -----------------------------------------------------------

    def _journal(self, fact: dict) -> None:
        fact["seq"] = self.seq
        self.facts.append(fact)

    # --- membership and claims --------------------------------------------

    def _insert(self, pool: Pool, ids: list[str], out: list[dict]) -> None:
        for t in ids:
            if t in pool.members:
                continue
            if not pool.members and pool.dormant:
                pool.cycle += 1  # first insertion starts the next cycle
                pool.dormant = False
            stone = pool.tombstones.get(t)
            if stone is not None and stone.cycle == pool.cycle:
                # Removed in the current cycle: the old claim status comes back.
                pool.claims[t] = Claim(stone.status, stone.opened_seq)
                del pool.tombstones[t]
                out.append({"type": "claim_restored", "dest": pool.pool_id, "track_id": t,
                            "status": stone.status})
            else:
                # A new id, or one whose pool rolled over while it was absent.
                pool.claims[t] = Claim("open", self.seq)
                if stone is not None:
                    del pool.tombstones[t]
                # A new id starts without history; a returning one keeps its
                # listening facts and only loses the credit of the old claim.
                pool.tracks.setdefault(t, DestTrack()).credit = 0.0
                out.append({"type": "claim_opened", "dest": pool.pool_id, "track_id": t})
            pool.members.append(t)

    def _rollover_if_complete(self, pool: Pool, out: list[dict]) -> None:
        if not pool.members or any(c.status == "open" for c in pool.claims.values()):
            return
        pool.cycle += 1
        pool.tombstones.clear()  # stones belong to the cycle that just ended
        for t in pool.members:
            pool.claims[t] = Claim("open", self.seq)
            pool.tracks[t].credit = 0.0
        out.append({"type": "cycle_rollover", "dest": pool.pool_id, "cycle": pool.cycle})

    def _close_claim(self, pool: Pool, track_id: str, out: list[dict]) -> None:
        claim = pool.claims[track_id]
        if claim.status == "open":
            claim.status = "closed"
            out.append({"type": "claim_closed", "dest": pool.pool_id, "track_id": track_id})

    # --- listening effects -------------------------------------------------

    def _dest_partial(self, pool: Pool, track_id: str, now: int) -> None:
        dt = pool.tracks[track_id]
        dt.exposure_ms = now
        dt.q_at_exposure = pool.counter

    def _dest_full(self, pool: Pool, track_id: str, now: int, out: list[dict],
                   imported: bool = False) -> None:
        """A full effect: recency and counter always; the claim unless source-only imports."""
        dt = pool.tracks[track_id]
        dt.last_listen_ms = now
        dt.q_at_listen = pool.counter + 1
        pool.counter += 1
        if not (imported and self.claim_policy == "source_only"):
            dt.credit = 0.0
            self._close_claim(pool, track_id, out)
            self._rollover_if_complete(pool, out)

    def _propagate(self, source: str, track_id: str, now: int, resolver, out: list[dict],
                   partial_only: bool, seen: set) -> None:
        """Route one genuine source effect to every other destination holding the track.

        Only original source encounters are imported, so nothing circulates. An
        encounter gives each destination one effect: a meaningful exposure
        applies the partial effect; a later qualification in the same encounter
        upgrades it to full on a full route and leaves it alone on a partial one.
        """
        for dest_id in sorted(self.pools):
            if dest_id == source:
                continue
            pool = self.pools[dest_id]
            if track_id not in pool.members:
                continue
            mode = resolver(source, dest_id)
            if partial_only:
                mode = "partial" if mode in ("partial", "full") else "none"
            if mode == "none" or (mode == "partial" and dest_id in seen):
                continue
            out.append({"type": "dest_effect", "dest": dest_id, "track_id": track_id,
                        "effect": mode,
                        "replaces": "partial" if dest_id in seen else None})
            seen.add(dest_id)
            if mode == "full":
                self._dest_full(pool, track_id, now, out, imported=True)
            else:
                self._dest_partial(pool, track_id, now)

    def _live_resolver(self, policy: dict):
        return lambda source, dest: resolve_route(
            policy, self.pools[source], self.pools[dest])

    def _source_meaningful(self, track_id: str, source: str, now: int, resolver,
                           out: list[dict], seen: set) -> None:
        pool = self.pools[source]
        self._dest_partial(pool, track_id, now)
        out.append({"type": "meaningful_exposure", "track_id": track_id, "source": source})
        self._propagate(source, track_id, now, resolver, out, partial_only=True, seen=seen)

    def _source_qualified(self, track_id: str, source: str, now: int, resolver,
                          out: list[dict], how: str, seen: set) -> None:
        pool = self.pools[source]
        self._dest_full(pool, track_id, now, out)
        self.source_ordinal += 1
        out.append({"type": "qualified", "track_id": track_id, "source": source, "how": how})
        self._propagate(source, track_id, now, resolver, out, partial_only=False, seen=seen)

    # --- encounters --------------------------------------------------------

    def _bank(self, enc: Encounter, countable: float, now: int, out: list[dict]) -> None:
        """Add delivered time, bank credit at the 30s boundary, evaluate thresholds."""
        enc.countable_seconds += countable
        pool = self.pools[enc.source_pool]
        dt = pool.tracks[enc.track_id]
        duration = self.tracks[enc.track_id].duration_seconds
        if duration < LISTEN_MIN_SECONDS or enc.qualified:
            return  # short tracks qualify only at natural end
        if not enc.reached_exposure and reaches_threshold(enc.countable_seconds,
                                                          MEANINGFUL_EXPOSURE_SECONDS):
            enc.reached_exposure = True
        if enc.reached_exposure:
            # The whole encounter is credited once at the boundary, then per increment.
            increment = enc.countable_seconds - enc.credit_given
            dt.credit += increment
            self._journal({"kind": "credit", "encounter_id": enc.encounter_id,
                           "track_id": enc.track_id, "pool": enc.source_pool,
                           "ms": now, "seconds": increment})
            enc.credit_given = enc.countable_seconds
        if not enc.meaningful_fired and enc.reached_exposure and not pool.is_listened(enc.track_id):
            enc.meaningful_fired = True
            enc.meaningful_ms = now
            self._journal({"kind": "meaningful", "encounter_id": enc.encounter_id,
                           "track_id": enc.track_id, "pool": enc.source_pool, "ms": now,
                           "policy": copy.deepcopy(enc.policy), "policy_epoch": enc.policy_epoch})
            self._source_meaningful(enc.track_id, enc.source_pool, now,
                                    self._live_resolver(enc.policy), out, enc.partial_dests)
        if reaches_threshold(dt.credit, listened_threshold(duration)):
            enc.qualified = True
            enc.qualified_ms = now
            self._journal({"kind": "qualified", "encounter_id": enc.encounter_id,
                           "track_id": enc.track_id, "pool": enc.source_pool, "ms": now,
                           "how": "threshold", "policy": copy.deepcopy(enc.policy),
                           "policy_epoch": enc.policy_epoch})
            self._source_qualified(enc.track_id, enc.source_pool, now,
                                   self._live_resolver(enc.policy), out, "threshold",
                                   enc.partial_dests)

    def _checkpoint(self, enc: Encounter, position: float, now: int, out: list[dict],
                    playing: bool = True, **flags: bool) -> None:
        delta = max(0.0, position - enc.last_position_seconds)
        countable = delta if playing and not any(flags.get(k) for k in COUNTABLE_FLAGS) else 0.0
        enc.last_position_seconds = position
        if countable > 0:
            self._bank(enc, countable, now, out)

    # --- actions -----------------------------------------------------------

    def apply(self, action: dict, generation: dict | None = None) -> list[dict]:
        """Apply one ordered action at the logical clock and return its transitions."""
        previous = self.clock_ms
        now = action.get("at_ms")
        if now is not None:
            if not isinstance(now, int) or now < self.clock_ms:
                raise ContractError("the logical clock must move forward")
            self.clock_ms = now
        op = action.get("op")
        handler = getattr(self, f"_op_{op}", None)
        if handler is None:
            raise ContractError(f"unknown action {op!r}")
        try:
            if op == "shuffle":
                out = self._op_shuffle(action, generation)
            else:
                out = handler(action)
        except ContractError:
            self.clock_ms = previous  # a refused action leaves the clock where it was
            raise
        self.seq += 1
        return out

    def _op_start(self, a: dict) -> list[dict]:
        if self.encounter is not None and not self.encounter.ended:
            raise ContractError("an encounter is already open")
        track_id, source = a["track_id"], a["source_pool"]
        if source not in self.pools or track_id not in self.pools[source].members:
            raise ContractError("an encounter needs its track in its explicit source pool")
        if a.get("provenance", "queue") not in PROVENANCE:
            raise ContractError("unknown provenance")
        self.encounter = Encounter(
            a["encounter_id"], track_id, source, a.get("provenance", "queue"),
            a.get("queue_entry_id"), self.policy_epoch, copy.deepcopy(self.policy),
            self.clock_ms)
        return [{"type": "encounter_started", "encounter_id": a["encounter_id"],
                 "track_id": track_id, "source": source}]

    def _op_checkpoint(self, a: dict) -> list[dict]:
        enc = self._open_encounter(a)
        out: list[dict] = []
        self._checkpoint(enc, float(a["position_seconds"]), self.clock_ms, out,
                         a.get("playing", True), **{k: bool(a.get(k, False)) for k in COUNTABLE_FLAGS})
        return out

    def _op_end(self, a: dict) -> list[dict]:
        enc = self._open_encounter(a)
        out: list[dict] = []
        final = a.get("final_position_seconds")
        stop = enc.last_position_seconds if final is None else float(final)
        if stop > enc.last_position_seconds:
            self._checkpoint(enc, stop, self.clock_ms, out)
        duration = self.tracks[enc.track_id].duration_seconds
        if (duration < LISTEN_MIN_SECONDS and not enc.qualified
                and a.get("reason") == "natural_completion" and a.get("natural_end", False)
                and not a.get("seek_to_end", False)
                and reaches_threshold(enc.countable_seconds, duration)):
            enc.qualified = True
            enc.qualified_ms = self.clock_ms
            self._journal({"kind": "qualified", "encounter_id": enc.encounter_id,
                           "track_id": enc.track_id, "pool": enc.source_pool,
                           "ms": self.clock_ms, "how": "natural_end",
                           "policy": copy.deepcopy(enc.policy), "policy_epoch": enc.policy_epoch})
            self._source_qualified(enc.track_id, enc.source_pool, self.clock_ms,
                                   self._live_resolver(enc.policy), out, "natural_end",
                                   enc.partial_dests)
        enc.ended = True
        out.append({"type": "encounter_ended", "encounter_id": enc.encounter_id,
                    "countable_seconds": enc.countable_seconds,
                    "reason": a.get("reason")})
        return out

    def _open_encounter(self, a: dict) -> Encounter:
        enc = self.encounter
        if enc is None or enc.encounter_id != a["encounter_id"] or enc.ended:
            raise ContractError("no open encounter with that id")
        return enc

    def _op_shuffle(self, a: dict, generation: dict | None) -> list[dict]:
        """Bind a generated order to a new queue. ``generation`` comes from methods."""
        if generation is None or a["pool"] not in self.pools:
            raise ContractError("a shuffle needs a generation and an existing pool")
        pool_id = a["pool"]
        queue = Queue(f"q{self.seq}", pool_id,
                      [{"entry_id": f"{generation['unit_id']}:{i + 1}", "track_id": t,
                        "explicit": False} for i, t in enumerate(generation["order"])],
                      generation["digest"], generation["method"], generation["unit_id"])
        self.queues[pool_id] = queue
        self._journal({"kind": "shuffle", "unit_id": generation["unit_id"],
                       "digest": generation["digest"]})
        return [{"type": "queue_generated", "queue_id": queue.queue_id, "pool": pool_id,
                 "digest": queue.generation_digest}]

    def _op_queue_edit(self, a: dict) -> list[dict]:
        queue = self.queues.get(a["pool"])
        if queue is None:
            raise ContractError("no active queue for that pool")
        entries = queue.entries
        kind = a["action"]
        if kind == "add":
            if a["track_id"] not in self.tracks:
                raise ContractError("unknown track")
            if any(e["entry_id"] == a["entry_id"] for e in entries):
                raise ContractError("entry ids are distinct")
            entry = {"entry_id": a["entry_id"], "track_id": a["track_id"], "explicit": True}
            after = a.get("after_entry_id")
            index = len(entries) if after is None else _entry_index(entries, after) + 1
            entries.insert(index, entry)
        elif kind == "remove":
            index = _entry_index(entries, a["entry_id"])
            if self.encounter and not self.encounter.ended and \
                    self.encounter.queue_entry_id == a["entry_id"]:
                raise ContractError("cannot remove the entry being played")
            entries.pop(index)
        elif kind == "move":
            index = a["to_index"]
            if type(index) is not int or not 0 <= index < len(entries):
                raise ContractError("move index out of range")  # before anything is removed
            entry = entries.pop(_entry_index(entries, a["entry_id"]))
            entries.insert(index, entry)
        else:
            raise ContractError(f"unknown queue edit {kind!r}")
        return [{"type": "queue_edited", "queue_id": queue.queue_id, "action": kind,
                 "entry_id": a["entry_id"]}]

    def _op_membership(self, a: dict) -> list[dict]:
        if a["pool"] not in self.pools:
            raise ContractError("unknown pool")
        out: list[dict] = []
        self._apply_membership(a["pool"], a.get("add", []), a.get("remove", []), out)
        self._journal({"kind": "membership", "pool": a["pool"],
                       "add": list(a.get("add", [])), "remove": list(a.get("remove", []))})
        return out

    def _apply_membership(self, pool_id: str, add: list[str], remove: list[str],
                          out: list[dict]) -> None:
        """Membership changes take effect at once; deletion cancels a claim."""
        pool = self.pools[pool_id]
        for t in add + remove:
            if t not in self.tracks:
                raise ContractError("unknown track")
        enc = self.encounter
        if enc is not None and not enc.ended and pool_id == enc.source_pool \
                and enc.track_id in remove:
            raise ContractError("the playing track cannot leave its source pool mid-encounter")
        for t in remove:
            if t not in pool.members:
                continue
            claim = pool.claims.pop(t)
            pool.members.remove(t)
            pool.tombstones[t] = Tombstone(pool.cycle, claim.status, claim.opened_seq)
            out.append({"type": "claim_cancelled", "dest": pool.pool_id, "track_id": t,
                        "was": claim.status})
        if not pool.members:
            pool.dormant = True  # an empty pool stays dormant
        else:
            self._rollover_if_complete(pool, out)
        self._insert(pool, add, out)

    def _op_preference(self, a: dict) -> list[dict]:
        if a["preference"] not in PREFERENCES:
            raise ContractError("unknown preference")
        self.tracks[a["track_id"]].preference = a["preference"]
        return [{"type": "preference_set", "track_id": a["track_id"],
                 "preference": a["preference"]}]

    def _op_policy(self, a: dict) -> list[dict]:
        """Change routing for future listening, optionally reprojecting saved history."""
        policy = validate_policy(a["policy"])
        for o in policy["overrides"]:
            if o["source"] not in self.pools or o["destination"] not in self.pools:
                raise ContractError("an override names two existing pools")
        if a.get("apply_history", False) and self.encounter is not None \
                and not self.encounter.ended:
            # the open encounter's fired effects are journalled at its end
            raise ContractError("saved history cannot be applied during an open encounter")
        application = None
        if a.get("apply_history", False):
            scope = self._history_scope(a.get("history_scope"), policy)
            application = {"kind": "history_applied", "cutoff": self.seq,
                           "scope": scope, "policy": copy.deepcopy(policy)}
        elif "history_scope" in a:
            raise ContractError("history_scope requires apply_history")
        shadow = self._shadow(application) if application is not None else None
        self.policy = policy
        self.policy_epoch += 1
        self._journal({"kind": "policy", "policy": copy.deepcopy(policy),
                       "epoch": self.policy_epoch})
        out = [{"type": "policy_set", "epoch": self.policy_epoch}]
        if shadow is not None:
            # built in full above; this one assignment publishes it
            self.pools = shadow
            checksum = digest({p: pool.to_dict() for p, pool in shadow.items()})
            self._journal({**application, "shadow_sha256": checksum})
            out.append({"type": "history_applied", "cutoff": self.seq,
                        "scope": application["scope"], "shadow_sha256": checksum})
        return out

    def _history_scope(self, supplied: dict | None, policy: dict) -> dict:
        if supplied is None:
            # Ordinary setting edits select only routes whose effective mode changed.
            routes = [[s, d] for s in sorted(self.pools) for d in sorted(self.pools)
                      if s != d and resolve_route(self.policy, self.pools[s], self.pools[d])
                      != resolve_route(policy, self.pools[s], self.pools[d])]
            supplied = {"routes": routes, "start_seq": 0, "end_seq": self.seq}
        if not isinstance(supplied, dict) or set(supplied) != {"routes", "start_seq", "end_seq"}:
            raise ContractError("history scope needs routes and a half-open action sequence range")
        start, end = supplied["start_seq"], supplied["end_seq"]
        if type(start) is not int or type(end) is not int or not 0 <= start <= end <= self.seq:
            raise ContractError("history range must be saved action ordinals")
        routes = supplied["routes"]
        if not isinstance(routes, list) or any(
                not isinstance(r, list) or len(r) != 2 or
                any(not isinstance(p, str) or p not in self.pools for p in r) or r[0] == r[1]
                for r in routes):
            raise ContractError("history routes must name distinct existing source/destination pools")
        return {"routes": [list(r) for r in sorted({tuple(r) for r in routes})],
                "start_seq": start, "end_seq": end}

    def _shadow(self, application: dict) -> dict[str, Pool]:
        """Replay immutable source facts with chronological, scoped route overlays."""
        world = World(list(self.tracks.values()), self.initial_pools, self.policy,
                      self.claim_policy)
        applications = [f for f in self.facts if f["kind"] == "history_applied"] + [application]
        out: list[dict] = []
        seen: dict[str, set] = {}  # destinations already given a partial effect
        for fact in self.facts:
            if fact["seq"] >= application["cutoff"]:
                break
            world.seq = fact["seq"]  # claims keep their original opening ordinal
            def resolver(source, dest):
                policy = fact["policy"]
                for applied in applications:
                    scope = applied["scope"]
                    if scope["start_seq"] <= fact["seq"] < scope["end_seq"] \
                            and [source, dest] in scope["routes"]:
                        policy = applied["policy"]
                return resolve_route(policy, world.pools[source], world.pools[dest])
            if fact["kind"] == "membership":
                world._apply_membership(fact["pool"], fact["add"], fact["remove"], out)
            elif fact["kind"] == "credit":
                world.pools[fact["pool"]].tracks[fact["track_id"]].credit += fact["seconds"]
            elif fact["kind"] == "meaningful":
                touched = seen.setdefault(fact["encounter_id"], set())
                world._source_meaningful(fact["track_id"], fact["pool"], fact["ms"],
                                         resolver, out, touched)
            elif fact["kind"] == "qualified":
                touched = seen.setdefault(fact["encounter_id"], set())
                world._source_qualified(fact["track_id"], fact["pool"], fact["ms"],
                                        resolver, out, fact["how"], touched)
        destinations = {d for _, d in application["scope"]["routes"]}
        for pool_id in world.pools:
            if pool_id not in destinations:
                world.pools[pool_id] = copy.deepcopy(self.pools[pool_id])
        return world.pools


    # --- persistence -------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "listening_version": LISTENING_VERSION, "policy": self.policy,
            "claim_policy": self.claim_policy,
            "policy_epoch": self.policy_epoch, "clock_ms": self.clock_ms,
            "source_ordinal": self.source_ordinal, "seq": self.seq,
            "encounter": self.encounter.to_dict() if self.encounter else None,
            "queues": {q: self.queues[q].view() for q in sorted(self.queues)},
            "facts": copy.deepcopy(self.facts),
            "pools": {p: self.pools[p].to_dict() for p in sorted(self.pools)},
        }

    @classmethod
    def from_dict(cls, d: dict, tracks: list[Track], pools: list[dict]) -> "World":
        if d.get("listening_version") != LISTENING_VERSION:
            raise ContractError("unsupported listening version")
        world = cls(tracks, pools, d["policy"], d["claim_policy"])
        world.policy_epoch = d["policy_epoch"]
        world.clock_ms = d["clock_ms"]
        world.source_ordinal = d["source_ordinal"]
        world.seq = d["seq"]
        world.facts = copy.deepcopy(d["facts"])
        world.pools = {p: Pool.from_dict(x) for p, x in d["pools"].items()}
        world.queues = {q: Queue(v["queue_id"], v["pool_id"], [dict(e) for e in v["entries"]],
                                 v["generation_digest"], v["method"], v["unit_id"])
                        for q, v in d["queues"].items()}
        e = d["encounter"]
        if e is not None:
            world.encounter = Encounter(
                e["encounter_id"], e["track_id"], e["source_pool"], e["provenance"],
                e["queue_entry_id"], e["policy_epoch"], e["policy"], e["started_ms"],
                e["countable_seconds"], e["last_position_seconds"], e["credit_given"],
                e["reached_exposure"], e["meaningful_fired"], e["qualified"],
                e["meaningful_ms"], e["qualified_ms"], set(e["partial_dests"]), e["ended"])
        return world

    def _op_reload(self, a: dict) -> list[dict]:
        """Save to JSON and load it back in place; nothing may change."""
        before = digest(self.to_dict())
        restored = World.from_dict(json.loads(canonical(self.to_dict())),
                                   list(self.tracks.values()), self.initial_pools)
        self.__dict__.update(restored.__dict__)
        return [{"type": "state_reloaded", "sha256": before,
                 "unchanged": before == digest(self.to_dict())}]

    # --- views -------------------------------------------------------------

    def state_view(self) -> dict:
        """Derived state compared by replay: pools, queues, policy and clock."""
        return {
            "policy": self.policy, "policy_epoch": self.policy_epoch,
            "clock_ms": self.clock_ms, "source_ordinal": self.source_ordinal,
            "queues": {q: self.queues[q].view() for q in sorted(self.queues)},
            "encounter": self.encounter.to_dict() if self.encounter else None,
            "pools": {p: self.pools[p].to_dict() for p in sorted(self.pools)},
        }


def _entry_index(entries: list[dict], entry_id: str) -> int:
    for i, e in enumerate(entries):
        if e["entry_id"] == entry_id:
            return i
    raise ContractError("no queue entry with that id")
