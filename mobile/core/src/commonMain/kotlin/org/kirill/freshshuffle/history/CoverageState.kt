package org.kirill.freshshuffle.history

import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.evidence.JsonReader
import org.kirill.freshshuffle.evidence.textList
import org.kirill.freshshuffle.model.PoolId
import org.kirill.freshshuffle.model.PoolKind
import org.kirill.freshshuffle.model.TrackId
import kotlinx.serialization.json.JsonObject

/*
 * Per-destination coverage state.
 *
 * Vocabulary (CONTEXT.md and the shared semantics):
 * - playback encounter: one continuous attempt to hear a track in one source pool
 * - countable playback time: delivered audio while playing and not paused,
 *   seeking, buffering or known-muted
 * - coverage credit: countable time of an encounter that reached 30 seconds.
 *   Credit for the whole encounter is banked once at that boundary, then per
 *   increment; two 20-second encounters never add up
 * - coverage claim: one per pool member per cycle, closed by a qualification in
 *   that pool or by an authorized full import, never by a partial import
 */

/** Seconds of countable playback in one encounter that make it a meaningful exposure. */
const val MEANINGFUL_EXPOSURE_SECONDS = 30.0
const val LISTEN_MIN_SECONDS = 30.0
const val LISTEN_MAX_SECONDS = 240.0

/** Credit required to qualify a track of this duration. */
fun listenedThreshold(durationSeconds: Double): Double =
    maxOf(LISTEN_MIN_SECONDS, minOf(LISTEN_MAX_SECONDS, durationSeconds / 2.0))

/** Threshold comparison under the binary64 exposure tolerance. */
fun reachesThreshold(seconds: Double, threshold: Double): Boolean =
    seconds >= threshold - org.kirill.freshshuffle.model.Versions.EXPOSURE_TOLERANCE_SECONDS

enum class ClaimStatus(val wire: String) {
    OPEN("open"),
    CLOSED("closed");

    companion object {
        fun fromWire(wire: String): ClaimStatus = entries.first { it.wire == wire }
    }
}

/** A track's derived listening state inside one destination pool. */
class DestTrack(
    lastListenMs: Long? = null,
    qAtListen: Int? = null,
    exposureMs: Long? = null,
    qAtExposure: Int? = null,
    credit: Double = 0.0,
) {
    /** Last effective full listen in this destination. */
    var lastListenMs: Long? = lastListenMs
        internal set

    /** Pool counter value right after the last full listen. */
    var qAtListen: Int? = qAtListen
        internal set

    /** Last meaningful-exposure effect. */
    var exposureMs: Long? = exposureMs
        internal set

    /** Pool counter value at that exposure. */
    var qAtExposure: Int? = qAtExposure
        internal set

    /** Exposure credited to the open claim. */
    var credit: Double = credit
        internal set

    /** Other effective qualifying events in this pool since the last full listen. */
    fun listensAgo(counter: Int): Int? = qAtListen?.let { counter - it }

    internal fun copy(): DestTrack = DestTrack(lastListenMs, qAtListen, exposureMs, qAtExposure, credit)

    fun toJson(): JsonObject = CanonicalJson.obj(
        "last_listen_ms" to lastListenMs?.let { CanonicalJson.num(it) },
        "q_at_listen" to qAtListen?.let { CanonicalJson.num(it) },
        "exposure_ms" to exposureMs?.let { CanonicalJson.num(it) },
        "q_at_exposure" to qAtExposure?.let { CanonicalJson.num(it) },
        "credit" to CanonicalJson.num(credit),
    )

    companion object {
        fun fromJson(o: JsonObject): DestTrack {
            val r = JsonReader(o)
            return DestTrack(r.longOrNull("last_listen_ms"), r.intOrNull("q_at_listen"), r.longOrNull("exposure_ms"), r.intOrNull("q_at_exposure"), r.double("credit"))
        }
    }
}

/** One pool member's claim for the current cycle. */
class Claim(status: ClaimStatus, openedSeq: Int) {
    var status: ClaimStatus = status
        internal set

    /** Action index at which this claim opened. */
    var openedSeq: Int = openedSeq
        internal set

    internal fun copy(): Claim = Claim(status, openedSeq)

    fun toJson(): JsonObject = CanonicalJson.obj("status" to CanonicalJson.str(status.wire), "opened_seq" to CanonicalJson.num(openedSeq))

    companion object {
        fun fromJson(o: JsonObject): Claim {
            val r = JsonReader(o)
            return Claim(ClaimStatus.fromWire(r.str("status")), r.int("opened_seq"))
        }
    }
}

/** A removed member's claim status, kept for the rest of its cycle. */
class Tombstone(val cycle: Int, val status: ClaimStatus, val openedSeq: Int) {
    fun toJson(): JsonObject = CanonicalJson.obj(
        "cycle" to CanonicalJson.num(cycle),
        "status" to CanonicalJson.str(status.wire),
        "opened_seq" to CanonicalJson.num(openedSeq),
    )

    companion object {
        fun fromJson(o: JsonObject): Tombstone {
            val r = JsonReader(o)
            return Tombstone(r.int("cycle"), ClaimStatus.fromWire(r.str("status")), r.int("opened_seq"))
        }
    }
}

/**
 * One destination pool: its members in insertion order, the claims of the
 * current cycle, and each ever-inserted track's listening state. Members read
 * the state; only the reducer changes it.
 */
class Pool(val poolId: PoolId, val kind: PoolKind) {
    private val memberList = ArrayList<TrackId>()
    private val memberSet = LinkedHashSet<TrackId>()
    private val trackStates = LinkedHashMap<TrackId, DestTrack>()
    private val claimById = LinkedHashMap<TrackId, Claim>()
    private val stones = LinkedHashMap<TrackId, Tombstone>()

    var cycle: Int = 1
        internal set

    /** Effective qualifying events in this destination. */
    var counter: Int = 0
        internal set

    /** An empty pool stays dormant until its first insertion starts the next cycle. */
    var dormant: Boolean = false
        internal set

    /** Current members in insertion order. */
    val members: List<TrackId> get() = memberList
    val tracks: Map<TrackId, DestTrack> get() = trackStates
    val claims: Map<TrackId, Claim> get() = claimById
    val tombstones: Map<TrackId, Tombstone> get() = stones

    internal val tracksMutable: MutableMap<TrackId, DestTrack> get() = trackStates
    internal val claimsMutable: MutableMap<TrackId, Claim> get() = claimById
    internal val tombstonesMutable: MutableMap<TrackId, Tombstone> get() = stones

    fun contains(trackId: TrackId): Boolean = memberSet.contains(trackId)

    internal fun addMember(trackId: TrackId) {
        memberList += trackId
        memberSet += trackId
    }

    internal fun removeMember(trackId: TrackId) {
        memberList.remove(trackId)
        memberSet.remove(trackId)
    }

    fun claim(trackId: TrackId): Claim? = claimById[trackId]

    fun isListened(trackId: TrackId): Boolean = claimById[trackId]?.status == ClaimStatus.CLOSED

    internal fun deepCopy(): Pool {
        val copy = Pool(poolId, kind)
        copy.memberList.addAll(memberList)
        copy.memberSet.addAll(memberSet)
        for ((t, d) in trackStates) copy.trackStates[t] = d.copy()
        for ((t, c) in claimById) copy.claimById[t] = c.copy()
        copy.stones.putAll(stones)
        copy.cycle = cycle
        copy.counter = counter
        copy.dormant = dormant
        return copy
    }

    fun toJson(): JsonObject = CanonicalJson.obj(
        "pool_id" to poolId.json,
        "kind" to CanonicalJson.str(kind.wire),
        "members" to CanonicalJson.arr(members.map { it.json }),
        "cycle" to CanonicalJson.num(cycle),
        "counter" to CanonicalJson.num(counter),
        "dormant" to CanonicalJson.num(dormant),
        "tracks" to CanonicalJson.obj(trackStates.keys.sorted().map { it.value to trackStates.getValue(it).toJson() }),
        "claims" to CanonicalJson.obj(claimById.keys.sorted().map { it.value to claimById.getValue(it).toJson() }),
        "tombstones" to CanonicalJson.obj(stones.keys.sorted().map { it.value to stones.getValue(it).toJson() }),
    )

    companion object {
        fun fromJson(o: JsonObject): Pool {
            val r = JsonReader(o)
            val pool = Pool(PoolId(r.str("pool_id")), PoolKind.fromWire(r.str("kind")))
            for (name in textList(r.arr("members"))) pool.addMember(TrackId(name))
            for ((t, v) in r.obj("tracks")) pool.trackStates[TrackId(t)] = DestTrack.fromJson(v as JsonObject)
            for ((t, v) in r.obj("claims")) pool.claimById[TrackId(t)] = Claim.fromJson(v as JsonObject)
            for ((t, v) in r.obj("tombstones")) pool.stones[TrackId(t)] = Tombstone.fromJson(v as JsonObject)
            pool.cycle = r.int("cycle")
            pool.counter = r.int("counter")
            pool.dormant = r.bool("dormant")
            return pool
        }
    }
}
