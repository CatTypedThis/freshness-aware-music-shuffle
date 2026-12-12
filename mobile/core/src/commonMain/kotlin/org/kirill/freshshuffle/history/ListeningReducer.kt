package org.kirill.freshshuffle.history

import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.evidence.JsonReader
import org.kirill.freshshuffle.evidence.textList
import org.kirill.freshshuffle.model.ClaimPolicy
import org.kirill.freshshuffle.model.ContractException
import org.kirill.freshshuffle.model.CountableFlag
import org.kirill.freshshuffle.model.EncounterId
import org.kirill.freshshuffle.model.PoolDeclaration
import org.kirill.freshshuffle.model.PoolId
import org.kirill.freshshuffle.model.PoolKind
import org.kirill.freshshuffle.model.Preference
import org.kirill.freshshuffle.model.Provenance
import org.kirill.freshshuffle.model.QueueEntryId
import org.kirill.freshshuffle.model.QueueId
import org.kirill.freshshuffle.model.RouteMode
import org.kirill.freshshuffle.model.RoutingPolicy
import org.kirill.freshshuffle.model.Track
import org.kirill.freshshuffle.model.TrackId
import org.kirill.freshshuffle.model.Versions
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import org.kirill.freshshuffle.shuffle.PoolSnapshot
import org.kirill.freshshuffle.shuffle.TrackView

/*
 * listening/3 state: pools, queues, the open encounter and the journal of
 * source facts.
 *
 * Every value here is owned by the reducer. Readers see the state; only the
 * reducer's private copy is ever changed, so a refused observation can never
 * leave a half-applied state behind.
 */

/** One entry of a queue. Generated entries are unique; explicit entries may repeat a track. */
data class QueueEntry(val entryId: QueueEntryId, val trackId: TrackId, val explicit: Boolean)

/** One stable queue bound to a pool. Its order never changes because of listening. */
class Queue internal constructor(val queueId: QueueId, val poolId: PoolId) {
    private val entryList = ArrayList<QueueEntry>()

    var generationDigest: String = ""
        internal set

    var method: String = ""
        internal set

    var unitId: String = ""
        internal set

    val entries: List<QueueEntry> get() = entryList

    internal val entriesMutable: MutableList<QueueEntry> get() = entryList

    internal fun copy(): Queue {
        val copy = Queue(queueId, poolId)
        copy.entryList.addAll(entryList)
        copy.generationDigest = generationDigest
        copy.method = method
        copy.unitId = unitId
        return copy
    }

    fun toJson(): JsonObject = CanonicalJson.obj(
        "queue_id" to CanonicalJson.str(queueId.value),
        "pool_id" to poolId.json,
        "entries" to CanonicalJson.arr(entryList.map { e ->
            CanonicalJson.obj(
                "entry_id" to CanonicalJson.str(e.entryId.value),
                "track_id" to e.trackId.json,
                "explicit" to CanonicalJson.num(e.explicit),
            )
        }),
        "generation_digest" to CanonicalJson.str(generationDigest),
        "method" to CanonicalJson.str(method),
        "unit_id" to CanonicalJson.str(unitId),
    )

    companion object {
        fun fromJson(o: JsonObject): Queue {
            val r = JsonReader(o)
            val queue = Queue(QueueId(r.str("queue_id")), PoolId(r.str("pool_id")))
            for (item in r.arr("entries")) {
                val e = JsonReader(item as JsonObject)
                queue.entryList += QueueEntry(QueueEntryId(e.str("entry_id")), TrackId(e.str("track_id")), e.bool("explicit"))
            }
            queue.generationDigest = r.str("generation_digest")
            queue.method = r.str("method")
            queue.unitId = r.str("unit_id")
            return queue
        }
    }
}

/** One continuous attempt to hear a track in one source pool. */
class Encounter internal constructor(
    val encounterId: EncounterId,
    val trackId: TrackId,
    val sourcePool: PoolId,
    val provenance: Provenance,
    val queueEntryId: QueueEntryId?,
    /** The policy epoch in force when playback began. */
    val policyEpoch: Int,
    /** The routing policy snapshotted when playback began. */
    val policy: RoutingPolicy,
    val startedMs: Long,
) {
    var countableSeconds: Double = 0.0
        internal set

    var lastPositionSeconds: Double = 0.0
        internal set

    /** Of this encounter's countable time, the part already credited. */
    var creditGiven: Double = 0.0
        internal set

    var reachedExposure: Boolean = false
        internal set

    var meaningfulFired: Boolean = false
        internal set

    var qualified: Boolean = false
        internal set

    var meaningfulMs: Long? = null
        internal set

    var qualifiedMs: Long? = null
        internal set

    /** Destinations already given a partial effect by this encounter. */
    internal val partialDestinations: LinkedHashSet<PoolId> = LinkedHashSet()

    var ended: Boolean = false
        internal set

    internal fun copy(): Encounter {
        val copy = Encounter(encounterId, trackId, sourcePool, provenance, queueEntryId, policyEpoch, policy, startedMs)
        copy.countableSeconds = countableSeconds
        copy.lastPositionSeconds = lastPositionSeconds
        copy.creditGiven = creditGiven
        copy.reachedExposure = reachedExposure
        copy.meaningfulFired = meaningfulFired
        copy.qualified = qualified
        copy.meaningfulMs = meaningfulMs
        copy.qualifiedMs = qualifiedMs
        copy.partialDestinations.addAll(partialDestinations)
        copy.ended = ended
        return copy
    }

    fun toJson(): JsonObject = CanonicalJson.obj(
        "encounter_id" to CanonicalJson.str(encounterId.value),
        "track_id" to trackId.json,
        "source_pool" to sourcePool.json,
        "provenance" to CanonicalJson.str(provenance.wire),
        "queue_entry_id" to queueEntryId?.let { CanonicalJson.str(it.value) },
        "policy_epoch" to CanonicalJson.num(policyEpoch),
        "policy" to policy.toJson(),
        "started_ms" to CanonicalJson.num(startedMs),
        "countable_seconds" to CanonicalJson.num(countableSeconds),
        "last_position_seconds" to CanonicalJson.num(lastPositionSeconds),
        "credit_given" to CanonicalJson.num(creditGiven),
        "reached_exposure" to CanonicalJson.num(reachedExposure),
        "meaningful_fired" to CanonicalJson.num(meaningfulFired),
        "qualified" to CanonicalJson.num(qualified),
        "meaningful_ms" to meaningfulMs?.let { CanonicalJson.num(it) },
        "qualified_ms" to qualifiedMs?.let { CanonicalJson.num(it) },
        "partial_dests" to CanonicalJson.arr(partialDestinations.sorted().map { it.json }),
        "ended" to CanonicalJson.num(ended),
    )

    companion object {
        internal fun fromJson(o: JsonObject): Encounter {
            val r = JsonReader(o)
            val encounter = Encounter(
                EncounterId(r.str("encounter_id")),
                TrackId(r.str("track_id")),
                PoolId(r.str("source_pool")),
                Provenance.fromWire(r.str("provenance")),
                r.strOrNull("queue_entry_id")?.let { QueueEntryId(it) },
                r.int("policy_epoch"),
                RoutingPolicy.fromJson(r.obj("policy")),
                r.long("started_ms"),
            )
            encounter.countableSeconds = r.double("countable_seconds")
            encounter.lastPositionSeconds = r.double("last_position_seconds")
            encounter.creditGiven = r.double("credit_given")
            encounter.reachedExposure = r.bool("reached_exposure")
            encounter.meaningfulFired = r.bool("meaningful_fired")
            encounter.qualified = r.bool("qualified")
            encounter.meaningfulMs = r.longOrNull("meaningful_ms")
            encounter.qualifiedMs = r.longOrNull("qualified_ms")
            encounter.partialDestinations.addAll(textList(r.arr("partial_dests")).map { PoolId(it) })
            encounter.ended = r.bool("ended")
            return encounter
        }
    }
}

/** How a qualification happened. A short track qualifies only at its natural end. */
enum class Qualification(val wire: String) {
    THRESHOLD("threshold"),
    NATURAL_END("natural_end");

    companion object {
        fun fromWire(wire: String): Qualification =
            entries.firstOrNull { it.wire == wire } ?: throw ContractException("unknown qualification $wire")
    }
}

/**
 * An immutable source fact. Source facts retain what actually happened: the
 * source pool, the policy at encounter start, original times, delivered time
 * and the genuine source qualification. Destination effects are derived.
 */
sealed class SourceFact {
    abstract val seq: Int

    data class Policy(override val seq: Int, val policy: RoutingPolicy, val epoch: Int) : SourceFact()

    data class Membership(
        override val seq: Int,
        val pool: PoolId,
        val add: List<TrackId>,
        val remove: List<TrackId>,
    ) : SourceFact()

    /** Delivered time credited to the open claim of the source pool. */
    data class Credit(
        override val seq: Int,
        val encounterId: EncounterId,
        val trackId: TrackId,
        val pool: PoolId,
        val ms: Long,
        val seconds: Double,
    ) : SourceFact()

    data class Meaningful(
        override val seq: Int,
        val encounterId: EncounterId,
        val trackId: TrackId,
        val pool: PoolId,
        val ms: Long,
        val policy: RoutingPolicy,
        val policyEpoch: Int,
    ) : SourceFact()

    data class Qualified(
        override val seq: Int,
        val encounterId: EncounterId,
        val trackId: TrackId,
        val pool: PoolId,
        val ms: Long,
        val how: Qualification,
        val policy: RoutingPolicy,
        val policyEpoch: Int,
    ) : SourceFact()

    data class Shuffle(override val seq: Int, val unitId: String, val digest: String) : SourceFact()

    data class HistoryApplied(
        override val seq: Int,
        val operationId: String,
        val cutoff: Int,
        val scope: HistoryScope,
        val policy: RoutingPolicy,
        val shadowSha256: String,
    ) : SourceFact()

    fun toJson(): JsonObject = when (this) {
        is Policy -> CanonicalJson.obj(
            "kind" to CanonicalJson.str("policy"), "policy" to policy.toJson(),
            "epoch" to CanonicalJson.num(epoch), "seq" to CanonicalJson.num(seq),
        )
        is Membership -> CanonicalJson.obj(
            "kind" to CanonicalJson.str("membership"), "pool" to pool.json,
            "add" to CanonicalJson.arr(add.map { it.json }), "remove" to CanonicalJson.arr(remove.map { it.json }),
            "seq" to CanonicalJson.num(seq),
        )
        is Credit -> CanonicalJson.obj(
            "kind" to CanonicalJson.str("credit"), "encounter_id" to CanonicalJson.str(encounterId.value),
            "track_id" to trackId.json, "pool" to pool.json, "ms" to CanonicalJson.num(ms),
            "seconds" to CanonicalJson.num(seconds), "seq" to CanonicalJson.num(seq),
        )
        is Meaningful -> CanonicalJson.obj(
            "kind" to CanonicalJson.str("meaningful"), "encounter_id" to CanonicalJson.str(encounterId.value),
            "track_id" to trackId.json, "pool" to pool.json, "ms" to CanonicalJson.num(ms),
            "policy" to policy.toJson(), "policy_epoch" to CanonicalJson.num(policyEpoch), "seq" to CanonicalJson.num(seq),
        )
        is Qualified -> CanonicalJson.obj(
            "kind" to CanonicalJson.str("qualified"), "encounter_id" to CanonicalJson.str(encounterId.value),
            "track_id" to trackId.json, "pool" to pool.json, "ms" to CanonicalJson.num(ms),
            "how" to CanonicalJson.str(how.wire), "policy" to policy.toJson(),
            "policy_epoch" to CanonicalJson.num(policyEpoch), "seq" to CanonicalJson.num(seq),
        )
        is Shuffle -> CanonicalJson.obj(
            "kind" to CanonicalJson.str("shuffle"), "unit_id" to CanonicalJson.str(unitId),
            "digest" to CanonicalJson.str(digest), "seq" to CanonicalJson.num(seq),
        )
        is HistoryApplied -> CanonicalJson.obj(
            "kind" to CanonicalJson.str("history_applied"), "operation_id" to CanonicalJson.str(operationId),
            "cutoff" to CanonicalJson.num(cutoff), "scope" to scope.toJson(), "policy" to policy.toJson(),
            "shadow_sha256" to CanonicalJson.str(shadowSha256), "seq" to CanonicalJson.num(seq),
        )
    }

    companion object {
        fun fromJson(o: JsonObject): SourceFact {
            val r = JsonReader(o)
            val seq = r.int("seq")
            return when (val kind = r.str("kind")) {
                "policy" -> Policy(seq, RoutingPolicy.fromJson(r.obj("policy")), r.int("epoch"))
                "membership" -> Membership(
                    seq, PoolId(r.str("pool")),
                    textList(r.arr("add")).map { TrackId(it) }, textList(r.arr("remove")).map { TrackId(it) },
                )
                "credit" -> Credit(
                    seq, EncounterId(r.str("encounter_id")), TrackId(r.str("track_id")), PoolId(r.str("pool")),
                    r.long("ms"), r.double("seconds"),
                )
                "meaningful" -> Meaningful(
                    seq, EncounterId(r.str("encounter_id")), TrackId(r.str("track_id")), PoolId(r.str("pool")),
                    r.long("ms"), RoutingPolicy.fromJson(r.obj("policy")), r.int("policy_epoch"),
                )
                "qualified" -> Qualified(
                    seq, EncounterId(r.str("encounter_id")), TrackId(r.str("track_id")), PoolId(r.str("pool")),
                    r.long("ms"), Qualification.fromWire(r.str("how")), RoutingPolicy.fromJson(r.obj("policy")),
                    r.int("policy_epoch"),
                )
                "shuffle" -> Shuffle(seq, r.str("unit_id"), r.str("digest"))
                "history_applied" -> HistoryApplied(
                    seq, r.str("operation_id"), r.int("cutoff"), HistoryScope.fromJson(r.obj("scope")),
                    RoutingPolicy.fromJson(r.obj("policy")), r.str("shadow_sha256"),
                )
                else -> throw ContractException("unsupported source fact $kind")
            }
        }
    }
}

/**
 * All pools, queues, the open encounter and the journal of source facts.
 * Create one with [create]; change one only through [ListeningReducer].
 */
class HistoryState private constructor(
    internal val trackMetadata: LinkedHashMap<TrackId, Track>,
    policy: RoutingPolicy,
    val claimPolicy: ClaimPolicy,
    private val declared: List<PoolDeclaration>,
) {
    internal val poolsById = LinkedHashMap<PoolId, Pool>()
    internal val queuesByPool = LinkedHashMap<PoolId, Queue>()
    internal val facts = ArrayList<SourceFact>()

    var policy: RoutingPolicy = policy
        internal set

    var policyEpoch: Int = 0
        internal set

    /** The logical UTC millisecond clock. It only moves forward. */
    var clockMs: Long = 0
        internal set

    var sourceOrdinal: Int = 0
        internal set

    /** Ordinal of the next action. Facts and claims record the ordinal at which they happened. */
    var seq: Int = 0
        internal set

    var encounter: Encounter? = null
        internal set

    val tracks: Map<TrackId, Track> get() = trackMetadata
    val pools: Map<PoolId, Pool> get() = poolsById
    val queues: Map<PoolId, Queue> get() = queuesByPool
    val sourceFacts: List<SourceFact> get() = facts

    /** The pools as declared. A reprojection starts from them. */
    val declarations: List<PoolDeclaration> get() = declared

    /** Freeze a destination pool for a generation as of [nowMs]. */
    fun snapshotFor(poolId: PoolId, nowMs: Long = clockMs): PoolSnapshot {
        val pool = poolsById[poolId] ?: throw ContractException("unknown pool $poolId")
        val views = LinkedHashMap<TrackId, TrackView>()
        for (t in pool.members.sorted()) {
            val meta = trackMetadata.getValue(t)
            val d = pool.tracks.getValue(t)
            views[t] = TrackView(
                t, meta.artist, meta.album, meta.preference, d.lastListenMs, d.listensAgo(pool.counter),
                d.exposureMs, d.qAtExposure?.let { pool.counter - it }, pool.claims[t]?.status == ClaimStatus.OPEN,
            )
        }
        return PoolSnapshot(poolId, nowMs, pool.cycle, views)
    }

    private fun queuesJson(): JsonObject =
        CanonicalJson.obj(queuesByPool.keys.sortedBy { it.value }.map { q -> q.value to queuesByPool.getValue(q).toJson() })

    private fun poolsJson(): JsonObject =
        CanonicalJson.obj(poolsById.keys.sortedBy { it.value }.map { p -> p.value to poolsById.getValue(p).toJson() })

    /** The derived state compared by replay: pools, queues, policy, clock and the open encounter. */
    fun view(): JsonObject = CanonicalJson.obj(
        "policy" to policy.toJson(),
        "policy_epoch" to CanonicalJson.num(policyEpoch),
        "clock_ms" to CanonicalJson.num(clockMs),
        "source_ordinal" to CanonicalJson.num(sourceOrdinal),
        "queues" to queuesJson(),
        "encounter" to encounter?.toJson(),
        "pools" to poolsJson(),
    )

    /** The complete state, including the source facts, for persistence and round trips. */
    fun toJson(): JsonObject = CanonicalJson.obj(
        "listening_version" to CanonicalJson.str(Versions.LISTENING),
        "tracks" to CanonicalJson.obj(trackMetadata.keys.sorted().map { t ->
            val m = trackMetadata.getValue(t)
            t.value to CanonicalJson.obj(
                "track_id" to t.json, "artist" to CanonicalJson.str(m.artist), "album" to CanonicalJson.str(m.album),
                "duration_seconds" to CanonicalJson.num(m.durationSeconds), "preference" to CanonicalJson.str(m.preference.wire),
            )
        }),
        "initial_pools" to CanonicalJson.arr(declared.map { d ->
            CanonicalJson.obj(
                "pool_id" to d.poolId.json, "kind" to CanonicalJson.str(d.kind.wire),
                "members" to CanonicalJson.arr(d.members.map { it.json }),
            )
        }),
        "policy" to policy.toJson(),
        "claim_policy" to CanonicalJson.str(claimPolicy.wire),
        "policy_epoch" to CanonicalJson.num(policyEpoch),
        "clock_ms" to CanonicalJson.num(clockMs),
        "source_ordinal" to CanonicalJson.num(sourceOrdinal),
        "seq" to CanonicalJson.num(seq),
        "encounter" to encounter?.toJson(),
        "queues" to queuesJson(),
        "facts" to CanonicalJson.arr(facts.map { it.toJson() }),
        "pools" to poolsJson(),
    )

    internal fun deepCopy(): HistoryState {
        val copy = HistoryState(LinkedHashMap(trackMetadata), policy, claimPolicy, declared)
        for ((id, pool) in poolsById) copy.poolsById[id] = pool.deepCopy()
        for ((id, queue) in queuesByPool) copy.queuesByPool[id] = queue.copy()
        copy.facts.addAll(facts)
        copy.policyEpoch = policyEpoch
        copy.clockMs = clockMs
        copy.sourceOrdinal = sourceOrdinal
        copy.seq = seq
        copy.encounter = encounter?.copy()
        return copy
    }

    internal fun journal(build: (Int) -> SourceFact) {
        facts += build(seq)
    }

    internal fun replaceAllFrom(other: HistoryState) {
        trackMetadata.clear()
        trackMetadata.putAll(other.trackMetadata)
        poolsById.clear()
        poolsById.putAll(other.poolsById)
        queuesByPool.clear()
        queuesByPool.putAll(other.queuesByPool)
        facts.clear()
        facts.addAll(other.facts)
        policy = other.policy
        policyEpoch = other.policyEpoch
        clockMs = other.clockMs
        sourceOrdinal = other.sourceOrdinal
        seq = other.seq
        encounter = other.encounter
    }

    companion object {
        /**
         * The initial state: every declared pool with an open claim per member,
         * the given policy at epoch 0, the clock at zero and one policy fact.
         */
        fun create(
            tracks: Collection<Track>,
            pools: List<PoolDeclaration>,
            policy: RoutingPolicy,
            claimPolicy: ClaimPolicy = ClaimPolicy.FULL_AUTHORIZED_ONLY,
        ): HistoryState {
            val metadata = LinkedHashMap<TrackId, Track>()
            for (t in tracks) metadata[t.trackId] = t
            val state = HistoryState(metadata, RoutingPolicy.validate(policy), claimPolicy, pools.map { PoolDeclaration(it.poolId, it.kind, it.members.toList()) })
            for (p in pools) {
                val pool = Pool(p.poolId, p.kind)
                state.poolsById[p.poolId] = pool
                state.insert(pool, p.members, null)
            }
            state.journal { SourceFact.Policy(it, state.policy, 0) }
            return state
        }

        /** Loads a complete state. An unknown listening version is unsupported, never guessed. */
        fun fromJson(o: JsonObject): HistoryState {
            val r = JsonReader(o)
            val version = r.str("listening_version")
            if (version != Versions.LISTENING) throw ContractException("unsupported listening version $version")
            val tracks = ArrayList<Track>()
            for ((_, v) in r.obj("tracks")) {
                val t = JsonReader(v as JsonObject)
                tracks += Track(
                    TrackId(t.str("track_id")), t.str("artist"), t.str("album"),
                    t.double("duration_seconds"), Preference.fromWire(t.str("preference")),
                )
            }
            val declarations = r.arr("initial_pools").map { item ->
                val d = JsonReader(item as JsonObject)
                PoolDeclaration(PoolId(d.str("pool_id")), PoolKind.fromWire(d.str("kind")), textList(d.arr("members")).map { TrackId(it) })
            }
            val state = HistoryState(
                LinkedHashMap(tracks.associateBy { it.trackId }),
                RoutingPolicy.validate(RoutingPolicy.fromJson(r.obj("policy"))),
                ClaimPolicy.fromWire(r.str("claim_policy")),
                declarations,
            )
            state.policyEpoch = r.int("policy_epoch")
            state.clockMs = r.long("clock_ms")
            state.sourceOrdinal = r.int("source_ordinal")
            state.seq = r.int("seq")
            state.encounter = (o["encounter"] as? JsonObject)?.let { Encounter.fromJson(it) }
            for ((id, v) in r.obj("queues")) state.queuesByPool[PoolId(id)] = Queue.fromJson(v as JsonObject)
            state.facts.addAll(r.arr("facts").map { SourceFact.fromJson(it as JsonObject) })
            for ((id, v) in r.obj("pools")) state.poolsById[PoolId(id)] = Pool.fromJson(v as JsonObject)
            return state
        }
    }
}

// --- pool and claim plumbing -------------------------------------------------

/** Collects the transitions of one observation. A null sink discards them, as a reprojection does. */
class TransitionSink internal constructor() {
    internal val events = ArrayList<Transition>()
}

private fun TransitionSink?.emit(event: Transition) {
    this?.events?.add(event)
}

/** Adds members: a member removed in the current cycle gets its claim back; a new or rolled-over id opens one. */
internal fun HistoryState.insert(pool: Pool, ids: List<TrackId>, sink: TransitionSink?) {
    for (t in ids) {
        if (pool.contains(t)) continue
        if (pool.members.isEmpty() && pool.dormant) {
            pool.cycle += 1 // first insertion starts the next cycle
            pool.dormant = false
        }
        val stone = pool.tombstones[t]
        if (stone != null && stone.cycle == pool.cycle) {
            // Removed in the current cycle: the old claim status comes back.
            pool.claimsMutable[t] = Claim(stone.status, stone.openedSeq)
            pool.tombstonesMutable.remove(t)
            sink.emit(Transition.ClaimRestored(pool.poolId, t, stone.status))
        } else {
            // A new id, or one whose pool rolled over while it was absent.
            pool.claimsMutable[t] = Claim(ClaimStatus.OPEN, seq)
            if (stone != null) pool.tombstonesMutable.remove(t)
            // A new id starts without history; a returning one keeps its
            // listening facts and only loses the credit of the old claim.
            pool.tracksMutable.getOrPut(t) { DestTrack() }.credit = 0.0
            sink.emit(Transition.ClaimOpened(pool.poolId, t))
        }
        pool.addMember(t)
    }
}

/** A nonempty pool with no open claim rolls to the next cycle. Applying the trigger twice is prevented by the open claims it creates. */
internal fun HistoryState.rolloverIfComplete(pool: Pool, sink: TransitionSink?) {
    if (pool.members.isEmpty() || pool.claims.values.any { it.status == ClaimStatus.OPEN }) return
    pool.cycle += 1
    pool.tombstonesMutable.clear() // stones belong to the cycle that just ended
    for (t in pool.members) {
        pool.claimsMutable[t] = Claim(ClaimStatus.OPEN, seq)
        pool.tracksMutable.getValue(t).credit = 0.0
    }
    sink.emit(Transition.CycleRollover(pool.poolId, pool.cycle))
}

private fun HistoryState.closeClaim(pool: Pool, trackId: TrackId, sink: TransitionSink?) {
    val claim = pool.claimsMutable.getValue(trackId)
    if (claim.status == ClaimStatus.OPEN) {
        claim.status = ClaimStatus.CLOSED
        sink.emit(Transition.ClaimClosed(pool.poolId, trackId))
    }
}

private fun destinationPartial(pool: Pool, trackId: TrackId, now: Long) {
    val d = pool.tracksMutable.getValue(trackId)
    d.exposureMs = now
    d.qAtExposure = pool.counter
}

/** A full effect: recency and counter always; the claim unless imported under source-only. */
private fun HistoryState.destinationFull(pool: Pool, trackId: TrackId, now: Long, sink: TransitionSink?, imported: Boolean) {
    val d = pool.tracksMutable.getValue(trackId)
    d.lastListenMs = now
    d.qAtListen = pool.counter + 1
    pool.counter += 1
    if (imported && claimPolicy == ClaimPolicy.SOURCE_ONLY) return
    d.credit = 0.0
    closeClaim(pool, trackId, sink)
    rolloverIfComplete(pool, sink)
}

/**
 * Routes one genuine source effect to every other destination holding the
 * track. Only original source encounters are imported, so nothing circulates.
 * An encounter gives each destination one effect: a meaningful exposure applies
 * the partial effect; a later qualification in the same encounter upgrades it
 * to full on a full route and leaves it alone on a partial one.
 */
private fun HistoryState.propagate(
    source: PoolId,
    trackId: TrackId,
    now: Long,
    resolver: RouteResolver,
    sink: TransitionSink?,
    partialOnly: Boolean,
    seen: MutableSet<PoolId>,
) {
    for (destId in poolsById.keys.sortedBy { it.value }) {
        if (destId == source) continue
        val pool = poolsById.getValue(destId)
        if (!pool.contains(trackId)) continue
        var mode = resolver(source, destId)
        if (partialOnly) mode = if (mode == RouteMode.PARTIAL || mode == RouteMode.FULL) RouteMode.PARTIAL else RouteMode.NONE
        if (mode == RouteMode.NONE || (mode == RouteMode.PARTIAL && destId in seen)) continue
        sink.emit(Transition.DestinationEffect(destId, trackId, mode, replacesPartial = destId in seen))
        seen += destId
        if (mode == RouteMode.FULL) destinationFull(pool, trackId, now, sink, imported = true) else destinationPartial(pool, trackId, now)
    }
}

internal fun HistoryState.sourceMeaningful(
    trackId: TrackId,
    source: PoolId,
    now: Long,
    resolver: RouteResolver,
    sink: TransitionSink?,
    seen: MutableSet<PoolId>,
) {
    destinationPartial(poolsById.getValue(source), trackId, now)
    sink.emit(Transition.MeaningfulExposure(trackId, source))
    propagate(source, trackId, now, resolver, sink, partialOnly = true, seen)
}

internal fun HistoryState.sourceQualified(
    trackId: TrackId,
    source: PoolId,
    now: Long,
    resolver: RouteResolver,
    sink: TransitionSink?,
    how: Qualification,
    seen: MutableSet<PoolId>,
) {
    destinationFull(poolsById.getValue(source), trackId, now, sink, imported = false)
    sourceOrdinal += 1
    sink.emit(Transition.Qualified(trackId, source, how))
    propagate(source, trackId, now, resolver, sink, partialOnly = false, seen)
}

internal fun HistoryState.poolState(poolId: PoolId, trackId: TrackId): DestTrack =
    poolsById.getValue(poolId).tracksMutable.getValue(trackId)

/** Adds delivered time, banks credit at the 30 s boundary and evaluates the thresholds. */
private fun HistoryState.bank(enc: Encounter, countable: Double, now: Long, sink: TransitionSink) {
    enc.countableSeconds += countable
    val pool = poolsById.getValue(enc.sourcePool)
    val d = poolState(enc.sourcePool, enc.trackId)
    val duration = trackMetadata.getValue(enc.trackId).durationSeconds
    if (duration < LISTEN_MIN_SECONDS || enc.qualified) return // short tracks qualify only at natural end
    if (!enc.reachedExposure && reachesThreshold(enc.countableSeconds, MEANINGFUL_EXPOSURE_SECONDS)) {
        enc.reachedExposure = true
    }
    if (enc.reachedExposure) {
        // The whole encounter is credited once at the boundary, then per increment.
        val increment = enc.countableSeconds - enc.creditGiven
        d.credit += increment
        journal { seq -> SourceFact.Credit(seq, enc.encounterId, enc.trackId, enc.sourcePool, now, increment) }
        enc.creditGiven = enc.countableSeconds
    }
    if (!enc.meaningfulFired && enc.reachedExposure && !pool.isListened(enc.trackId)) {
        enc.meaningfulFired = true
        enc.meaningfulMs = now
        journal { seq -> SourceFact.Meaningful(seq, enc.encounterId, enc.trackId, enc.sourcePool, now, enc.policy, enc.policyEpoch) }
        sourceMeaningful(enc.trackId, enc.sourcePool, now, HistoryRouting.resolverFor(enc.policy, poolsById), sink, enc.partialDestinations)
    }
    if (reachesThreshold(d.credit, listenedThreshold(duration))) {
        enc.qualified = true
        enc.qualifiedMs = now
        journal { seq -> SourceFact.Qualified(seq, enc.encounterId, enc.trackId, enc.sourcePool, now, Qualification.THRESHOLD, enc.policy, enc.policyEpoch) }
        sourceQualified(enc.trackId, enc.sourcePool, now, HistoryRouting.resolverFor(enc.policy, poolsById), sink, Qualification.THRESHOLD, enc.partialDestinations)
    }
}

/** One position report: delivered audio only while playing and not paused, seeking, buffering or known-muted. */
private fun HistoryState.checkpoint(enc: Encounter, position: Double, now: Long, sink: TransitionSink, playing: Boolean, flags: Set<CountableFlag>) {
    val delta = maxOf(0.0, position - enc.lastPositionSeconds)
    val countable = if (playing && flags.isEmpty()) delta else 0.0
    enc.lastPositionSeconds = position
    if (countable > 0) bank(enc, countable, now, sink)
}

/** Membership changes take effect at once; removal cancels a claim and leaves a tombstone for the cycle. */
internal fun HistoryState.applyMembership(poolId: PoolId, add: List<TrackId>, remove: List<TrackId>, sink: TransitionSink?) {
    val pool = poolsById[poolId] ?: throw ContractException("unknown pool")
    for (t in add) if (t !in trackMetadata) throw ContractException("unknown track")
    for (t in remove) if (t !in trackMetadata) throw ContractException("unknown track")
    val enc = encounter
    if (enc != null && !enc.ended && poolId == enc.sourcePool && enc.trackId in remove) {
        throw ContractException("the playing track cannot leave its source pool mid-encounter")
    }
    for (t in remove) {
        if (!pool.contains(t)) continue
        val claim = pool.claimsMutable.remove(t) ?: continue
        pool.removeMember(t)
        pool.tombstonesMutable[t] = Tombstone(pool.cycle, claim.status, claim.openedSeq)
        sink.emit(Transition.ClaimCancelled(pool.poolId, t, claim.status))
    }
    if (pool.members.isEmpty()) {
        pool.dormant = true // an empty pool stays dormant
    } else {
        rolloverIfComplete(pool, sink)
    }
    insert(pool, add, sink)
}

private fun entryIndex(entries: List<QueueEntry>, entryId: QueueEntryId): Int {
    val index = entries.indexOfFirst { it.entryId == entryId }
    if (index < 0) throw ContractException("no queue entry with that id")
    return index
}

// --- observations and transitions --------------------------------------------

/** A generated order to bind to a new queue. */
data class GeneratedOrder(val unitId: String, val method: String, val order: List<TrackId>, val digest: String)

sealed class QueueEdit {
    /** The entry every kind of edit acts on. */
    abstract val entryId: QueueEntryId

    data class Add(override val entryId: QueueEntryId, val trackId: TrackId, val afterEntryId: QueueEntryId?) : QueueEdit()

    data class Remove(override val entryId: QueueEntryId) : QueueEdit()

    data class Move(override val entryId: QueueEntryId, val toIndex: Int) : QueueEdit()

    val wire: String
        get() = when (this) {
            is Add -> "add"
            is Remove -> "remove"
            is Move -> "move"
        }
}

/** One thing that happened, in the order it happened. [atMs] is the logical time it was observed. */
sealed class Observation {
    abstract val atMs: Long?

    data class EncounterStarted(
        override val atMs: Long?,
        val encounterId: EncounterId,
        val trackId: TrackId,
        val sourcePool: PoolId,
        val provenance: Provenance = Provenance.QUEUE,
        val queueEntryId: QueueEntryId? = null,
    ) : Observation()

    data class Checkpoint(
        override val atMs: Long?,
        val encounterId: EncounterId,
        val positionSeconds: Double,
        val playing: Boolean = true,
        val flags: Set<CountableFlag> = emptySet(),
    ) : Observation()

    /**
     * Ends the open encounter. [finalPositionSeconds] banks the last partial
     * interval through the real stop position. A short track qualifies only at
     * a natural end that was reached by playback, never by seeking to the end.
     */
    data class EncounterEnded(
        override val atMs: Long?,
        val encounterId: EncounterId,
        val finalPositionSeconds: Double? = null,
        val reason: String? = null,
        val naturalEnd: Boolean = false,
        val seekToEnd: Boolean = false,
    ) : Observation()

    /** Binds a generated order to a new queue for the pool. */
    class Shuffle(override val atMs: Long?, val pool: PoolId, val generation: GeneratedOrder) : Observation()

    data class QueueEdited(override val atMs: Long?, val pool: PoolId, val edit: QueueEdit) : Observation()

    data class MembershipChanged(override val atMs: Long?, val pool: PoolId, val add: List<TrackId>, val remove: List<TrackId>) : Observation()

    data class PreferenceSet(override val atMs: Long?, val trackId: TrackId, val preference: Preference) : Observation()

    /**
     * Changes routing for future listening. With [applyHistory], the replacement
     * policy is also reapplied to saved listening over [historyScope] (or, when
     * null, over every route whose effective mode changed).
     */
    data class PolicyChanged(
        override val atMs: Long?,
        val policy: RoutingPolicy,
        val applyHistory: Boolean = false,
        val historyScope: HistoryScope? = null,
    ) : Observation()

    /**
     * Catalog metadata arrived: new tracks, or a tag change on an existing
     * one. An existing track keeps its preference; its history never changes.
     */
    class TracksUpserted(override val atMs: Long?, val tracks: List<Track>) : Observation()

    /** Saves the state to JSON and loads it back in place; nothing may change. */
    class StateReloaded(override val atMs: Long?) : Observation()
}

/** What one observation changed, in order. */
sealed class Transition {
    data class EncounterStarted(val encounterId: EncounterId, val trackId: TrackId, val source: PoolId) : Transition()

    data class MeaningfulExposure(val trackId: TrackId, val source: PoolId) : Transition()

    /** One destination received the effect of one genuine source event. */
    data class DestinationEffect(
        val destination: PoolId,
        val trackId: TrackId,
        val effect: RouteMode,
        val replacesPartial: Boolean,
    ) : Transition()

    data class ClaimClosed(val destination: PoolId, val trackId: TrackId) : Transition()

    data class CycleRollover(val destination: PoolId, val cycle: Int) : Transition()

    data class Qualified(val trackId: TrackId, val source: PoolId, val how: Qualification) : Transition()

    data class EncounterEnded(val encounterId: EncounterId, val countableSeconds: Double, val reason: String?) : Transition()

    data class QueueGenerated(val queueId: QueueId, val pool: PoolId, val digest: String) : Transition()

    data class QueueEdited(val queueId: QueueId, val action: String, val entryId: QueueEntryId) : Transition()

    data class ClaimCancelled(val destination: PoolId, val trackId: TrackId, val was: ClaimStatus) : Transition()

    data class ClaimRestored(val destination: PoolId, val trackId: TrackId, val status: ClaimStatus) : Transition()

    data class ClaimOpened(val destination: PoolId, val trackId: TrackId) : Transition()

    data class PreferenceSet(val trackId: TrackId, val preference: Preference) : Transition()

    data class PolicySet(val epoch: Int) : Transition()

    data class HistoryApplied(val cutoff: Int, val scope: HistoryScope, val shadowSha256: String) : Transition()

    /** [sha256] is the producer's own serialization digest; it is not part of the contract. */
    data class StateReloaded(val sha256: String, val unchanged: Boolean) : Transition()

    /** The wire name of this transition's type. */
    val type: String
        get() = when (this) {
            is EncounterStarted -> "encounter_started"
            is MeaningfulExposure -> "meaningful_exposure"
            is DestinationEffect -> "dest_effect"
            is ClaimClosed -> "claim_closed"
            is CycleRollover -> "cycle_rollover"
            is Qualified -> "qualified"
            is EncounterEnded -> "encounter_ended"
            is QueueGenerated -> "queue_generated"
            is QueueEdited -> "queue_edited"
            is ClaimCancelled -> "claim_cancelled"
            is ClaimRestored -> "claim_restored"
            is ClaimOpened -> "claim_opened"
            is PreferenceSet -> "preference_set"
            is PolicySet -> "policy_set"
            is HistoryApplied -> "history_applied"
            is StateReloaded -> "state_reloaded"
        }

    /** The transition in the vocabulary the fixtures record. */
    fun toJson(): JsonObject {
        val body: List<Pair<String, JsonElement?>> = when (this) {
            is EncounterStarted -> listOf("encounter_id" to CanonicalJson.str(encounterId.value), "track_id" to trackId.json, "source" to source.json)
            is MeaningfulExposure -> listOf("track_id" to trackId.json, "source" to source.json)
            is DestinationEffect -> listOf(
                "dest" to destination.json, "track_id" to trackId.json, "effect" to CanonicalJson.str(effect.wire),
                "replaces" to (if (replacesPartial) CanonicalJson.str("partial") else null),
            )
            is ClaimClosed -> listOf("dest" to destination.json, "track_id" to trackId.json)
            is CycleRollover -> listOf("dest" to destination.json, "cycle" to CanonicalJson.num(cycle))
            is Qualified -> listOf("track_id" to trackId.json, "source" to source.json, "how" to CanonicalJson.str(how.wire))
            is EncounterEnded -> listOf(
                "encounter_id" to CanonicalJson.str(encounterId.value), "countable_seconds" to CanonicalJson.num(countableSeconds),
                "reason" to reason?.let { CanonicalJson.str(it) },
            )
            is QueueGenerated -> listOf("queue_id" to CanonicalJson.str(queueId.value), "pool" to pool.json, "digest" to CanonicalJson.str(digest))
            is QueueEdited -> listOf("queue_id" to CanonicalJson.str(queueId.value), "action" to CanonicalJson.str(action), "entry_id" to CanonicalJson.str(entryId.value))
            is ClaimCancelled -> listOf("dest" to destination.json, "track_id" to trackId.json, "was" to CanonicalJson.str(was.wire))
            is ClaimRestored -> listOf("dest" to destination.json, "track_id" to trackId.json, "status" to CanonicalJson.str(status.wire))
            is ClaimOpened -> listOf("dest" to destination.json, "track_id" to trackId.json)
            is PreferenceSet -> listOf("track_id" to trackId.json, "preference" to CanonicalJson.str(preference.wire))
            is PolicySet -> listOf("epoch" to CanonicalJson.num(epoch))
            is HistoryApplied -> listOf(
                "cutoff" to CanonicalJson.num(cutoff), "scope" to scope.toJson(), "shadow_sha256" to CanonicalJson.str(shadowSha256),
            )
            is StateReloaded -> listOf("sha256" to CanonicalJson.str(sha256), "unchanged" to CanonicalJson.num(unchanged))
        }
        return CanonicalJson.obj(listOf("type" to CanonicalJson.str(type)) + body)
    }
}

sealed interface TransitionResult {
    /** The observation was applied: the next state and what it changed. */
    data class Applied(val state: HistoryState, val transitions: List<Transition>) : TransitionResult

    /** The contract refused the observation. The caller's state is untouched. */
    data class Refused(val reason: String) : TransitionResult
}

/**
 * listening/3: countable playback, exposure, qualification and routing as pure
 * state transitions over a logical UTC millisecond clock. Nothing here reads a
 * system clock, a file or a socket, so every run is reproducible and replayable.
 */
class ListeningReducer {
    /** Applies one observation to a private copy of [state]. */
    fun apply(state: HistoryState, observation: Observation): TransitionResult {
        val next = state.deepCopy()
        val sink = TransitionSink()
        return try {
            next.applyObservation(observation, sink)
            TransitionResult.Applied(next, sink.events.toList())
        } catch (e: ContractException) {
            TransitionResult.Refused(e.message ?: "the observation was refused")
        }
    }

    /** Applies the same rules to saved listening. Only the selected destinations are republished. */
    fun reproject(state: HistoryState, request: HistoryApplication): ProjectionResult = HistoryRouting.reproject(state, request)

    companion object {
        val INSTANCE = ListeningReducer()
    }
}

private fun HistoryState.openEncounter(encounterId: EncounterId): Encounter {
    val enc = encounter
    if (enc == null || enc.encounterId != encounterId || enc.ended) throw ContractException("no open encounter with that id")
    return enc
}

private fun HistoryState.startEncounter(o: Observation.EncounterStarted, sink: TransitionSink) {
    val open = encounter
    if (open != null && !open.ended) throw ContractException("an encounter is already open")
    val pool = poolsById[o.sourcePool]
    if (pool == null || !pool.contains(o.trackId)) throw ContractException("an encounter needs its track in its explicit source pool")
    encounter = Encounter(o.encounterId, o.trackId, o.sourcePool, o.provenance, o.queueEntryId, policyEpoch, policy, clockMs)
    sink.emit(Transition.EncounterStarted(o.encounterId, o.trackId, o.sourcePool))
}

private fun HistoryState.endEncounter(o: Observation.EncounterEnded, sink: TransitionSink) {
    val enc = openEncounter(o.encounterId)
    val stop = o.finalPositionSeconds ?: enc.lastPositionSeconds
    if (stop > enc.lastPositionSeconds) checkpoint(enc, stop, clockMs, sink, playing = true, flags = emptySet())
    val duration = trackMetadata.getValue(enc.trackId).durationSeconds
    if (duration < LISTEN_MIN_SECONDS && !enc.qualified && o.reason == "natural_completion" && o.naturalEnd && !o.seekToEnd &&
        reachesThreshold(enc.countableSeconds, duration)
    ) {
        enc.qualified = true
        enc.qualifiedMs = clockMs
        journal { seq -> SourceFact.Qualified(seq, enc.encounterId, enc.trackId, enc.sourcePool, clockMs, Qualification.NATURAL_END, enc.policy, enc.policyEpoch) }
        sourceQualified(enc.trackId, enc.sourcePool, clockMs, HistoryRouting.resolverFor(enc.policy, poolsById), sink, Qualification.NATURAL_END, enc.partialDestinations)
    }
    enc.ended = true
    sink.emit(Transition.EncounterEnded(enc.encounterId, enc.countableSeconds, o.reason))
}

private fun HistoryState.bindShuffle(o: Observation.Shuffle, sink: TransitionSink) {
    val g = o.generation
    if (o.pool !in poolsById) throw ContractException("a shuffle needs a generation and an existing pool")
    val queue = Queue(QueueId("q$seq"), o.pool)
    for ((i, t) in g.order.withIndex()) {
        queue.entriesMutable += QueueEntry(QueueEntryId("${g.unitId}:${i + 1}"), t, explicit = false)
    }
    queue.generationDigest = g.digest
    queue.method = g.method
    queue.unitId = g.unitId
    queuesByPool[o.pool] = queue
    journal { seq -> SourceFact.Shuffle(seq, g.unitId, g.digest) }
    sink.emit(Transition.QueueGenerated(queue.queueId, o.pool, g.digest))
}

private fun HistoryState.editQueue(o: Observation.QueueEdited, sink: TransitionSink) {
    val queue = queuesByPool[o.pool] ?: throw ContractException("no active queue for that pool")
    val entries = queue.entriesMutable
    val edit = o.edit
    when (edit) {
        is QueueEdit.Add -> {
            if (edit.trackId !in trackMetadata) throw ContractException("unknown track")
            if (entries.any { it.entryId == edit.entryId }) throw ContractException("entry ids are distinct")
            val index = if (edit.afterEntryId == null) entries.size else entryIndex(entries, edit.afterEntryId) + 1
            entries.add(index, QueueEntry(edit.entryId, edit.trackId, explicit = true))
        }
        is QueueEdit.Remove -> {
            val index = entryIndex(entries, edit.entryId)
            val enc = encounter
            // An internal precondition, not a UI policy: the coordinator
            // finalizes the playing entry before removing it.
            if (enc != null && !enc.ended && enc.queueEntryId == edit.entryId) throw ContractException("cannot remove the entry being played")
            entries.removeAt(index)
        }
        is QueueEdit.Move -> {
            if (edit.toIndex !in entries.indices) throw ContractException("move index out of range") // before anything is removed
            val moved = entries.removeAt(entryIndex(entries, edit.entryId))
            entries.add(edit.toIndex, moved)
        }
    }
    sink.emit(Transition.QueueEdited(queue.queueId, edit.wire, edit.entryId))
}

private fun HistoryState.changePolicy(o: Observation.PolicyChanged, sink: TransitionSink) {
    val replacement = RoutingPolicy.validate(o.policy)
    for (override in replacement.overrides) {
        if (override.source !in poolsById || override.destination !in poolsById) throw ContractException("an override names two existing pools")
    }
    if (o.applyHistory && encounter?.ended == false) {
        // the open encounter's fired effects are journalled at its end
        throw ContractException("saved history cannot be applied during an open encounter")
    }
    if (!o.applyHistory && o.historyScope != null) throw ContractException("history_scope requires apply_history")
    // Finalize any open encounter before creating the cutoff; the coordinator
    // resumes in a new encounter if needed.
    val request = if (o.applyHistory) {
        HistoryApplication(
            operationId = "history-$policyEpoch",
            policy = replacement,
            scope = HistoryRouting.selectScope(o.historyScope, policy, replacement, poolsById, seq),
            cutoff = seq,
        )
    } else {
        null
    }
    val shadow = request?.let { HistoryRouting.reproject(this, it) }
    policy = replacement
    policyEpoch += 1
    journal { seq -> SourceFact.Policy(seq, policy, policyEpoch) }
    sink.emit(Transition.PolicySet(policyEpoch))
    if (request != null && shadow != null) {
        // built in full above; this one assignment publishes it
        poolsById.clear()
        poolsById.putAll(shadow.pools)
        journal { seq -> SourceFact.HistoryApplied(seq, request.operationId, request.cutoff, request.scope, policy, shadow.shadowSha256) }
        sink.emit(Transition.HistoryApplied(request.cutoff, request.scope, shadow.shadowSha256))
    }
}

private fun HistoryState.reload(sink: TransitionSink) {
    val before = CanonicalJson.write(toJson())
    replaceAllFrom(HistoryState.fromJson(CanonicalJson.parseObject(before)))
    val unchanged = before == CanonicalJson.write(toJson())
    sink.emit(Transition.StateReloaded(CanonicalJson.digest(CanonicalJson.parseObject(before)), unchanged))
}

private fun HistoryState.applyObservation(o: Observation, sink: TransitionSink) {
    val previous = clockMs
    val now = o.atMs
    if (now != null) {
        if (now < clockMs) throw ContractException("the logical clock must move forward")
        clockMs = now
    }
    try {
        when (o) {
            is Observation.EncounterStarted -> startEncounter(o, sink)
            is Observation.Checkpoint -> {
                val enc = openEncounter(o.encounterId)
                checkpoint(enc, o.positionSeconds, clockMs, sink, o.playing, o.flags)
            }
            is Observation.EncounterEnded -> endEncounter(o, sink)
            is Observation.Shuffle -> bindShuffle(o, sink)
            is Observation.QueueEdited -> editQueue(o, sink)
            is Observation.MembershipChanged -> {
                applyMembership(o.pool, o.add, o.remove, sink)
                journal { seq -> SourceFact.Membership(seq, o.pool, o.add, o.remove) }
            }
            is Observation.PreferenceSet -> {
                val track = trackMetadata[o.trackId] ?: throw ContractException("unknown track")
                trackMetadata[o.trackId] = track.copy(preference = o.preference)
                sink.emit(Transition.PreferenceSet(o.trackId, o.preference))
            }
            is Observation.PolicyChanged -> changePolicy(o, sink)
            is Observation.TracksUpserted -> {
                // Catalog metadata is an input, not listening; it is carried in the same envelope.
                for (track in o.tracks) {
                    val existing = trackMetadata[track.trackId]
                    trackMetadata[track.trackId] = if (existing == null) track else track.copy(preference = existing.preference)
                }
            }
            is Observation.StateReloaded -> reload(sink)
        }
    } catch (e: ContractException) {
        clockMs = previous // a refused action leaves the clock where it was
        throw e
    }
    seq += 1
}
