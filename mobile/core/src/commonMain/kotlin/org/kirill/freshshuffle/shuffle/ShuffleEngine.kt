package org.kirill.freshshuffle.shuffle

import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.evidence.JsonReader
import org.kirill.freshshuffle.evidence.JsonValueException
import org.kirill.freshshuffle.model.ContractException
import org.kirill.freshshuffle.model.GenerationUnitId
import org.kirill.freshshuffle.model.PoolId
import org.kirill.freshshuffle.model.Preference
import org.kirill.freshshuffle.model.TrackId
import org.kirill.freshshuffle.model.Versions
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min

/*
 * shuffle/2: the five methods, fed by recorded portable draws.
 *
 * A generation reads an immutable snapshot of one destination pool, a
 * configuration and the draws for its unit, and returns a stable order plus
 * per-position evidence. It mutates nothing and reads no clock.
 */

enum class Method(val wire: String) {
    CANDIDATE_A("candidate_a"),
    CANDIDATE_B("candidate_b"),
    FRESH_UNIFORM("fresh_uniform"),
    WEIGHTS_ONLY("weights_only"),
    OLDEST_FIRST("oldest_first");

    /** Reads a coverage lane beside the flexible one. */
    val usesCoverageLane: Boolean get() = this == CANDIDATE_A || this == CANDIDATE_B

    /** Owes the coverage floors. Weights only promises none. */
    val owesFloors: Boolean get() = usesCoverageLane

    companion object {
        fun fromWire(wire: String): Method =
            entries.firstOrNull { it.wire == wire } ?: throw ContractException("unknown method $wire")
    }
}

enum class RecencyModel(val wire: String) {
    HYBRID("hybrid"),
    TIME_ONLY("time_only"),
    COUNT_ONLY("count_only");

    companion object {
        fun fromWire(wire: String): RecencyModel =
            entries.firstOrNull { it.wire == wire } ?: throw ContractException("unknown recency model $wire")
    }
}

/** A requested coverage floor: [count] open claims within the first [horizon] positions. */
data class Floor(val horizon: Int, val count: Int)

/** Immutable generator configuration. */
data class GeneratorConfig(
    val recency: RecencyModel = RecencyModel.HYBRID,
    val floors: List<Floor> = DEFAULT_FLOORS,
) {
    init {
        if (floors.size != 2 || floors[0].horizon >= floors[1].horizon || floors[0].count > floors[1].count) {
            throw ContractException("two nested horizons with nondecreasing counts are required")
        }
    }

    val identity: JsonObject
        get() = CanonicalJson.obj(
            "recency" to CanonicalJson.str(recency.wire),
            "floors" to CanonicalJson.arr(floors.map { f ->
                CanonicalJson.arr(listOf(CanonicalJson.num(f.horizon), CanonicalJson.num(f.count)))
            }),
        )

    companion object {
        /** 10 of the first 30 positions and 25 of the first 70. */
        val DEFAULT_FLOORS: List<Floor> = listOf(Floor(30, 10), Floor(70, 25))

        fun fromJson(config: JsonObject): GeneratorConfig {
            val r = JsonReader(config)
            val floors = r.arr("floors").map { item ->
                val pair = item as? JsonArray ?: throw JsonValueException("floors must be pairs of horizon and count")
                if (pair.size != 2) throw JsonValueException("floors must be pairs of horizon and count")
                val p = JsonReader(CanonicalJson.obj("h" to pair[0], "c" to pair[1]))
                Floor(p.int("h"), p.int("c"))
            }
            return GeneratorConfig(RecencyModel.fromWire(r.str("recency")), floors)
        }
    }
}

/** One track's listening state inside the destination pool, as the generator sees it. */
data class TrackView(
    val trackId: TrackId,
    val artist: String,
    val album: String,
    val preference: Preference,
    /** Last effective full listen in this destination, or null when never listened. */
    val lastListenMs: Long?,
    /** Other effective qualifying events in this pool since the last full listen. */
    val listensAgo: Int?,
    /** Last meaningful-exposure effect, or null. */
    val exposureMs: Long?,
    val exposureListensAgo: Int?,
    val claimOpen: Boolean,
)

/** One destination pool frozen at a logical time. */
data class PoolSnapshot(val poolId: PoolId, val nowMs: Long, val cycle: Int, val tracks: Map<TrackId, TrackView>)

/** Everything one generation reads. Nothing in it may change while the tape is consumed. */
data class GenerationInput(
    val snapshot: PoolSnapshot,
    val method: Method,
    val unitId: GenerationUnitId,
    val config: GeneratorConfig = GeneratorConfig(),
)

/** Recency-softened weights of one track. The coverage lane omits the preference. */
data class Weights(
    val ageDays: Double,
    val base: Double,
    val soft: Double,
    val coverage: Double,
    val flexible: Double,
    val rFull: Double?,
    val rExposure: Double?,
) {
    fun toJson(): JsonObject = CanonicalJson.obj(
        "age_days" to CanonicalJson.num(ageDays),
        "base" to CanonicalJson.num(base),
        "soft" to CanonicalJson.num(soft),
        "coverage" to CanonicalJson.num(coverage),
        "flexible" to CanonicalJson.num(flexible),
        "r_full" to rFull?.let { CanonicalJson.num(it) },
        "r_exposure" to rExposure?.let { CanonicalJson.num(it) },
    )
}

enum class DiversityRelaxation(val wire: String) {
    NONE("none"),
    ALBUM("album"),
    ARTIST("artist");

    companion object {
        fun fromWire(wire: String): DiversityRelaxation =
            entries.firstOrNull { it.wire == wire } ?: throw ContractException("unknown relaxation $wire")
    }
}

/** The forced least-recent pick at a protected position with no non-recent track left. */
data class HardFallback(val remaining: Int, val r: Double)

/** Why one position holds its track. */
data class PositionEvidence(
    val position: Int,
    val trackId: TrackId,
    val lane: Lane,
    val relaxation: DiversityRelaxation,
    val protectionTriggered: Boolean,
    val hardFallback: HardFallback?,
    val alternatives: List<TrackId>,
    val claimOpen: Boolean?,
    val raceKey: Double?,
    val rFull: Double?,
    val rExposure: Double?,
) {
    fun toJson(): JsonObject = CanonicalJson.obj(
        "position" to CanonicalJson.num(position),
        "track_id" to trackId.json,
        "lane" to CanonicalJson.str(lane.wire),
        "diversity_relaxation" to CanonicalJson.str(relaxation.wire),
        "protection_triggered" to CanonicalJson.num(protectionTriggered),
        "hard_fallback" to hardFallback?.let {
            CanonicalJson.obj("remaining" to CanonicalJson.num(it.remaining), "r" to CanonicalJson.num(it.r))
        },
        "alternatives" to CanonicalJson.arr(alternatives.map { it.json }),
        "claim_open" to claimOpen?.let { CanonicalJson.num(it) },
        "race_key" to raceKey?.let { CanonicalJson.num(it) },
        "r_full" to rFull?.let { CanonicalJson.num(it) },
        "r_exposure" to rExposure?.let { CanonicalJson.num(it) },
    )
}

/** One floor: what was requested, what was attainable and what the order achieved. */
data class FloorTarget(
    val horizon: Int,
    val count: Int,
    val effectiveHorizon: Int,
    val availableOpen: Int,
    val feasible: Int,
    val achieved: Int = 0,
) {
    val relaxed: Boolean get() = feasible < count

    /** Which limit bound the target: the request, the pool horizon or the open claims available. */
    val binding: String
        get() = when {
            feasible == count -> "request"
            feasible == effectiveHorizon -> "horizon"
            else -> "available_open"
        }

    fun toJson(): JsonObject = CanonicalJson.obj(
        "horizon" to CanonicalJson.num(horizon),
        "count" to CanonicalJson.num(count),
        "effective_horizon" to CanonicalJson.num(effectiveHorizon),
        "available_open" to CanonicalJson.num(availableOpen),
        "feasible" to CanonicalJson.num(feasible),
        "achieved" to CanonicalJson.num(achieved),
        "relaxed" to CanonicalJson.num(relaxed),
        "binding" to CanonicalJson.str(binding),
    )
}

class FloorReport(val targets: List<FloorTarget>, val applicable: Boolean, val satisfied: Boolean?) {
    fun toJson(): JsonObject = CanonicalJson.obj(
        "targets" to CanonicalJson.arr(targets.map { it.toJson() }),
        "applicable" to CanonicalJson.num(applicable),
        "satisfied" to satisfied?.let { CanonicalJson.num(it) },
    )

    companion object {
        /** Uniform and oldest-first promise no hard guard, floor or spacing. */
        val UNPROMISED = FloorReport(emptyList(), applicable = false, satisfied = null)
    }
}

/** One stable queue: the order, why each position holds its track, the weights and the digest. */
class GenerationResult(
    val method: Method,
    val unitId: GenerationUnitId,
    val order: List<TrackId>,
    val evidence: List<PositionEvidence>,
    val floors: FloorReport,
    val weights: Map<TrackId, Weights>,
    val digest: String,
) {
    fun toJson(): JsonObject = CanonicalJson.obj(
        "method" to CanonicalJson.str(method.wire),
        "algorithm_version" to CanonicalJson.str(Versions.ALGORITHM),
        "unit_id" to CanonicalJson.str(unitId.value),
        "order" to CanonicalJson.arr(order.map { it.json }),
        "evidence" to CanonicalJson.arr(evidence.map { it.toJson() }),
        "floors" to floors.toJson(),
        "weights" to CanonicalJson.obj(weights.keys.sorted().map { it.value to weights.getValue(it).toJson() }),
        "digest" to CanonicalJson.str(digest),
    )

    companion object {
        /** The order digest covers only identifiers, never a float's printed form. */
        fun orderDigest(method: Method, unitId: GenerationUnitId, order: List<TrackId>): String =
            CanonicalJson.digest(CanonicalJson.obj(
                "method" to CanonicalJson.str(method.wire),
                "algorithm_version" to CanonicalJson.str(Versions.ALGORITHM),
                "unit_id" to CanonicalJson.str(unitId.value),
                "order" to CanonicalJson.arr(order.map { it.json }),
            ))
    }
}

interface ShuffleEngine {
    /** One stable queue from a snapshot and its recorded draws. No state mutation. */
    fun generate(input: GenerationInput, draws: DrawTape): GenerationResult
}

/**
 * The reference generation. It is a fixed rank order per lane, a hard guard over
 * the first 30 positions, jointly attainable coverage floors and an
 * artist/album spacing rule, all decided by the recorded draws.
 */
object DefaultShuffleEngine : ShuffleEngine {
    override fun generate(input: GenerationInput, draws: DrawTape): GenerationResult {
        val ids = input.snapshot.tracks.keys.sorted()
        if (ids.isEmpty()) throw ContractException("cannot generate from an empty pool")
        return when (input.method) {
            Method.FRESH_UNIFORM -> {
                val order = fisherYates(ids, draws.fisherYates)
                result(input, order, plainEvidence(order), FloorReport.UNPROMISED, emptyMap())
            }
            Method.OLDEST_FIRST -> {
                val order = oldestFirst(input.snapshot, draws.tieKeys)
                result(input, order, plainEvidence(order), FloorReport.UNPROMISED, emptyMap())
            }
            else -> weighted(input, draws, ids)
        }
    }

    private fun result(
        input: GenerationInput,
        order: List<TrackId>,
        evidence: List<PositionEvidence>,
        floors: FloorReport,
        weights: Map<TrackId, Weights>,
    ) = GenerationResult(
        input.method, input.unitId, order, evidence, floors, weights,
        GenerationResult.orderDigest(input.method, input.unitId, order),
    )

    /** Uniform and oldest-first promise no hard guard, floor or spacing. */
    private fun plainEvidence(order: List<TrackId>): List<PositionEvidence> = order.mapIndexed { i, t ->
        PositionEvidence(i + 1, t, Lane.FLEXIBLE, DiversityRelaxation.NONE, false, null, emptyList(), null, null, null, null)
    }

    /** Uniform Fisher-Yates over sorted ids, driven by recorded integer choices. */
    private fun fisherYates(ids: List<TrackId>, choices: List<Int>): List<TrackId> {
        val out = ids.toMutableList()
        if (choices.size != max(0, out.size - 1)) throw ContractException("fisher-yates needs one recorded choice per swap")
        for (i in out.size - 1 downTo 1) {
            val j = choices[out.size - 1 - i]
            if (j !in 0..i) throw ContractException("fisher-yates choice out of range")
            val moved = out[i]
            out[i] = out[j]
            out[j] = moved
        }
        return out
    }

    /** Never-listened first, then ascending destination-effective last listen. */
    private fun oldestFirst(snapshot: PoolSnapshot, tieKeys: Map<TrackId, Double>): List<TrackId> =
        snapshot.tracks.keys.sortedWith(
            compareBy<TrackId>(
                { if (snapshot.tracks.getValue(it).lastListenMs == null) 0 else 1 },
                { snapshot.tracks.getValue(it).lastListenMs ?: 0L },
                { tieKeys.getValue(it) },
                { it },
            ),
        )

    private class Pick(val track: TrackId, val relaxation: DiversityRelaxation, val skipped: List<TrackId>)

    private fun weighted(input: GenerationInput, tape: DrawTape, ids: List<TrackId>): GenerationResult {
        val tracks = input.snapshot.tracks
        val n = ids.size
        val now = input.snapshot.nowMs
        val model = input.config.recency
        val method = input.method
        val w: Map<TrackId, Weights> = ids.associateWith { weights(model, tracks.getValue(it), now) }
        val lanes = lanesFor(method)
        // An exponential race with one draw per track is a fixed rank order per
        // lane; an exact tie goes to the lower id.
        val ranked: Map<Lane, List<TrackId>> = lanes.associateWith { lane ->
            ids.sortedWith(compareBy<TrackId>({ tape.raceKey(it, lane) }, { it }))
        }
        val hard: Map<TrackId, Boolean> = ids.associateWith { hardRecent(model, tracks.getValue(it), now) }
        val opens: Map<TrackId, Boolean> = ids.associateWith { tracks.getValue(it).claimOpen }
        val guard = min(HARD_POSITIONS, n)

        // Recent tracks in least-recent order: the fallback when non-recent tracks
        // are exhausted, ties by race key then id.
        val leastRecent = ids.filter { hard.getValue(it) }.sortedWith(
            compareBy<TrackId>({ fallbackR(model, tracks.getValue(it), now) }, { tape.raceKey(it, Lane.FLEXIBLE) }, { it }),
        )
        val targets = feasibleTargets(input.snapshot, input.config.floors, model, leastRecent)
        val reserved: Set<Int> = if (method == Method.CANDIDATE_B) {
            val t1 = targets[0].feasible
            val t2 = targets[1].feasible
            val h1 = targets[0].effectiveHorizon
            val h2 = targets[1].effectiveHorizon
            val b1 = max(t1, t2 - (h2 - h1))
            tape.reservedFirst.take(b1).toSet() + tape.reservedSecond.take(t2 - b1).toSet()
        } else {
            emptySet()
        }

        val remaining = ids.toMutableSet()
        var eligibleLeft = n - leastRecent.size
        val queue = ArrayList<TrackId>(n)
        val artists = ArrayList<String>(n)
        val albums = ArrayList<String>(n)
        val evidence = ArrayList<PositionEvidence>(n)
        val cursor = HashMap<Lane, Int>()
        var opensSoFar = 0

        fun inWindow(history: List<String>, window: Int, value: String): Boolean {
            val from = max(0, history.size - window)
            for (i in from until history.size) if (history[i] == value) return true
            return false
        }

        // The best remaining hard-eligible track in a lane, as pick, relaxation
        // and passed-over alternatives. An artist in the last 3 positions and an
        // album in the last 5 are avoided when possible; the album window relaxes
        // first, then the artist window. Empty metadata is missing, never one
        // shared performer or release.
        fun take(lane: Lane): Pick? {
            val source = ranked.getValue(lane)
            val skipped = ArrayList<TrackId>()
            for (relax in DiversityRelaxation.entries) {
                var i = cursor[lane] ?: 0
                while (i < source.size) {
                    val t = source[i]
                    if (t !in remaining) {
                        if (i == (cursor[lane] ?: 0)) cursor[lane] = i + 1
                        i++
                        continue
                    }
                    if (queue.size < guard && hard.getValue(t)) {
                        i++ // protected for now; still reachable once the guard ends
                        continue
                    }
                    if (lane == Lane.COVERAGE && !opens.getValue(t)) {
                        i++
                        continue
                    }
                    val view = tracks.getValue(t)
                    val artistClash = view.artist.isNotEmpty() && inWindow(artists, ARTIST_WINDOW, view.artist)
                    val albumClash = view.album.isNotEmpty() && inWindow(albums, ALBUM_WINDOW, view.album)
                    if ((relax == DiversityRelaxation.NONE && (artistClash || albumClash)) ||
                        (relax == DiversityRelaxation.ALBUM && artistClash)
                    ) {
                        if (relax == DiversityRelaxation.NONE && skipped.size < 3) skipped += t
                        i++
                        continue
                    }
                    return Pick(t, relax, skipped)
                }
            }
            return null
        }

        // Would taking this non-open track make a feasible target unattainable?
        fun floorAtRisk(position: Int, taken: TrackId): Boolean {
            var eligible = 0
            var opensEligible = 0
            for (t in remaining) {
                if (t == taken || hard.getValue(t)) continue
                eligible++
                if (opens.getValue(t)) opensEligible++
            }
            val opensRecent = ArrayList<Boolean>()
            for (t in leastRecent) if (t != taken && t in remaining) opensRecent += opens.getValue(t)
            for (target in targets) {
                val end = target.effectiveHorizon
                if (position > end) continue
                val achievable = opensSoFar + maxOpenPrefix(
                    opensEligible, eligible, opensRecent, max(0, min(guard, end) - position), end - position,
                )
                if (achievable < target.feasible) return true
            }
            return false
        }

        for (position in 1..n) {
            var lane: Lane
            var relaxation: DiversityRelaxation
            var pick: TrackId
            var skipped: List<TrackId>
            var protectionTriggered = false
            var fallback: HardFallback? = null
            if (eligibleLeft == 0 && position <= guard) {
                // Hard eligibility cannot fill a protected position: non-recent
                // tracks are exhausted, so take the least recent, ties by race key
                // then id. Beyond the guard every remaining track competes again.
                pick = leastRecent.first { it in remaining }
                lane = Lane.FLEXIBLE
                relaxation = DiversityRelaxation.NONE
                skipped = emptyList()
                fallback = HardFallback(remaining.size, fallbackR(model, tracks.getValue(pick), now))
            } else {
                // Candidate B's reserved slots take the coverage lane; every other
                // position runs flexible unless a floor is at risk.
                lane = if (position in reserved) Lane.COVERAGE else Lane.FLEXIBLE
                var choice = take(lane)
                if (choice == null) { // no eligible open claim for a reserved slot
                    lane = Lane.FLEXIBLE
                    choice = take(Lane.FLEXIBLE)
                }
                if (choice == null) throw ContractException("no track is placeable at position $position")
                pick = choice.track
                relaxation = choice.relaxation
                skipped = choice.skipped
                if (method != Method.WEIGHTS_ONLY && lane == Lane.FLEXIBLE && !opens.getValue(pick) && floorAtRisk(position, pick)) {
                    val cover = take(Lane.COVERAGE)
                    if (cover != null) {
                        lane = Lane.COVERAGE
                        pick = cover.track
                        relaxation = cover.relaxation
                        skipped = cover.skipped
                        protectionTriggered = true
                    }
                }
            }
            queue += pick
            artists += tracks.getValue(pick).artist
            albums += tracks.getValue(pick).album
            evidence += PositionEvidence(
                position, pick, lane, relaxation, protectionTriggered, fallback, skipped, opens.getValue(pick),
                tape.raceKey(pick, lane), w.getValue(pick).rFull, w.getValue(pick).rExposure,
            )
            remaining -= pick
            if (opens.getValue(pick)) opensSoFar++
            if (!hard.getValue(pick)) eligibleLeft--
        }

        val achieved = targets.map { target -> queue.take(target.effectiveHorizon).count { opens.getValue(it) } }
        val report = FloorReport(
            targets.mapIndexed { i, t -> t.copy(achieved = achieved[i]) },
            applicable = method.owesFloors,
            satisfied = targets.indices.all { achieved[it] >= targets[it].feasible },
        )
        return result(input, queue, evidence, report, w)
    }
}

private const val HARD_POSITIONS = 30
private const val ARTIST_WINDOW = 3
private const val ALBUM_WINDOW = 5
const val SOFT_FLOOR = 0.05
const val NEVER_LISTENED_AGE_DAYS = 1460.0
const val AGE_CAP_DAYS = 730.0
private const val DAY_MS = 86_400_000.0

private fun elapsedDays(now: Long, then: Long): Double = max(0.0, (now - then).toDouble() / DAY_MS)

/** log1p without a platform library call, so every target computes the same base weight. */
private fun log1p(x: Double): Double {
    // Near zero the series avoids losing x in 1 + x; elsewhere one rounding of ln is within tolerance.
    if (x > -1e-4 && x < 1e-4) {
        val x2 = x * x
        return x * (1.0 - x2 * (1.0 / 2.0 - x2 * (1.0 / 3.0 - x2 * (1.0 / 4.0 - x2 / 5.0))))
    }
    return ln(1.0 + x)
}

/**
 * Soft recency in 0..1, or null without that anchor. Hybrid releases at 7 days
 * OR 30 listens; time-only and count-only each release at their own anchor.
 */
private fun softRecency(model: RecencyModel, days: Double?, listens: Int?): Double? = when (model) {
    RecencyModel.TIME_ONLY -> days?.let { max(0.0, 1.0 - it / 7.0) }
    RecencyModel.COUNT_ONLY -> listens?.let { max(0.0, 1.0 - it / 30.0) }
    RecencyModel.HYBRID ->
        if (days == null || listens == null) null
        else min(max(0.0, 1.0 - days / 7.0), max(0.0, 1.0 - listens / 30.0))
}

/** Full-listen and exposure recency of one track; each may be absent. */
private fun recency(model: RecencyModel, view: TrackView, now: Long): Pair<Double?, Double?> {
    val full = view.lastListenMs?.let { softRecency(model, elapsedDays(now, it), view.listensAgo) }
    val exposure = view.exposureMs?.let { softRecency(model, elapsedDays(now, it), view.exposureListensAgo) }
    return full to exposure
}

/** Excluded from positions 1-30 while every anchor of the model is unreleased. */
fun hardRecent(model: RecencyModel, view: TrackView, now: Long): Boolean {
    val last = view.lastListenMs ?: return false
    val days = elapsedDays(now, last)
    val listens = view.listensAgo ?: 0
    return when (model) {
        RecencyModel.TIME_ONLY -> days < 7.0
        RecencyModel.COUNT_ONLY -> listens < 30
        RecencyModel.HYBRID -> days < 7.0 && listens < 30
    }
}

/**
 * Base, coverage-lane and flexible weights of one track.
 *
 * The freshness base carries the open-claim factor. Both lanes multiply it by
 * the soft recency multiplier (the smaller of the full-listen and exposure
 * effects, never their product); flexible also takes the preference.
 */
fun weights(model: RecencyModel, view: TrackView, now: Long): Weights {
    val age = if (view.lastListenMs == null) {
        NEVER_LISTENED_AGE_DAYS
    } else {
        val days = elapsedDays(now, view.lastListenMs)
        val span = 7.0 * (view.listensAgo ?: 0) / 30.0
        min(
            when (model) {
                RecencyModel.HYBRID -> max(days, span)
                RecencyModel.TIME_ONLY -> days
                RecencyModel.COUNT_ONLY -> span
            },
            AGE_CAP_DAYS,
        )
    }
    var base = 1.0 + 0.55 * log1p(age / 7.0)
    if (view.claimOpen) base *= 1.18
    val (full, exposure) = recency(model, view, now)
    var soft = 1.0
    if (full != null) soft = min(soft, max(SOFT_FLOOR, 1.0 - 0.95 * full))
    if (exposure != null) soft = min(soft, max(SOFT_FLOOR, 1.0 - 0.475 * exposure))
    val coverage = base * soft
    return Weights(age, base, soft, coverage, coverage * view.preference.multiplier, full, exposure)
}

/**
 * Most open claims placeable in a prefix of [total] positions.
 *
 * The [guarded] leading positions take hard-eligible tracks or, once those run
 * out, recent tracks in least-recent order ([opensRecentByR] lists the recent
 * tracks' open flags in that order). Diversity never lowers this.
 */
fun maxOpenPrefix(opensEligible: Int, eligible: Int, opensRecentByR: List<Boolean>, guarded: Int, total: Int): Int {
    if (total <= 0) return 0
    val g = min(max(guarded, 0), total)
    val inside: Int
    if (eligible >= g) {
        inside = min(g, opensEligible)
    } else {
        // Every hard-eligible track is used, then fallback slots in r order.
        val fallbackOpens = opensRecentByR.take((g - eligible).coerceAtLeast(0)).count { it }
        inside = opensEligible + fallbackOpens
    }
    val rest = min(total - g, opensEligible + opensRecentByR.count { it } - inside)
    return inside + max(0, rest)
}

/** Soft recency that orders the least-recent hard-guard fallback. */
fun fallbackR(model: RecencyModel, view: TrackView, now: Long): Double {
    val days = elapsedDays(now, view.lastListenMs ?: return 0.0)
    val listens = view.listensAgo ?: 0
    return when (model) {
        RecencyModel.TIME_ONLY -> max(0.0, 1.0 - days / 7.0)
        RecencyModel.COUNT_ONLY -> max(0.0, 1.0 - listens / 30.0)
        RecencyModel.HYBRID -> min(max(0.0, 1.0 - days / 7.0), max(0.0, 1.0 - listens / 30.0))
    }
}

/**
 * Requested, feasible and jointly consistent prefix targets.
 *
 * [recentOrder] lists the hard-recent tracks in the fallback order the
 * generation will use; without it, id order breaks recency ties.
 */
fun feasibleTargets(
    snapshot: PoolSnapshot,
    floors: List<Floor>,
    model: RecencyModel,
    recentOrder: List<TrackId>? = null,
): List<FloorTarget> {
    val tracks = snapshot.tracks
    val n = tracks.size
    val now = snapshot.nowMs
    val guard = min(HARD_POSITIONS, n)
    val recentIds: List<TrackId> = recentOrder ?: tracks.keys.sorted()
        .filter { hardRecent(model, tracks.getValue(it), now) }
        .sortedWith(compareBy<TrackId>({ fallbackR(model, tracks.getValue(it), now) }, { it }))
    val eligible = n - recentIds.size
    var opensEligible = 0
    for (t in tracks.keys) {
        if (!hardRecent(model, tracks.getValue(t), now) && tracks.getValue(t).claimOpen) opensEligible++
    }
    val opensRecent = recentIds.map { tracks.getValue(it).claimOpen }
    return floors.map { floor ->
        val h = min(floor.horizon, n)
        val available = maxOpenPrefix(opensEligible, eligible, opensRecent, min(guard, h), h)
        FloorTarget(floor.horizon, floor.count, h, available, min(floor.count, min(h, min(n, available))))
    }
}
