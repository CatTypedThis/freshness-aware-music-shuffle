package org.kirill.freshshuffle.shuffle

import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.evidence.JsonReader
import org.kirill.freshshuffle.evidence.JsonValueException
import org.kirill.freshshuffle.evidence.Sha256
import org.kirill.freshshuffle.model.ContractException
import org.kirill.freshshuffle.model.GenerationUnitId
import org.kirill.freshshuffle.model.TrackId
import org.kirill.freshshuffle.model.Versions
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlin.math.ln

/*
 * Draws: recorded tapes and the runtime hash stream.
 *
 * Randomness is a SHA-256 stream over length-prefixed UTF-8 fields, so the same
 * unit yields the same uniforms on every platform without sharing a PRNG
 * (validation/draws.py). A tape stores what a generator consumes: race keys and
 * tie keys as binary64 hex strings, Fisher-Yates and reservation choices as
 * integers. A generation reads the keys and integers only and never recomputes a
 * logarithm, so a recorded tape reproduces its exact order.
 */

enum class Lane(val wire: String) {
    FLEXIBLE("flexible"),
    COVERAGE("coverage");

    companion object {
        fun fromWire(wire: String): Lane =
            entries.firstOrNull { it.wire == wire } ?: throw ContractException("unknown lane $wire")
    }
}

/** The lanes a method reads from its tape. */
fun lanesFor(method: Method): List<Lane> =
    if (method.usesCoverageLane) listOf(Lane.FLEXIBLE, Lane.COVERAGE) else listOf(Lane.FLEXIBLE)

object Binary64Hex {
    /** Python's float.hex() form, for example 0x1.5e4bfeab87eebp-5. */
    fun format(value: Double): String {
        require(value.isFinite()) { "a binary64 key cannot be NaN or infinite" }
        val bits = value.toRawBits()
        val sign = if (bits < 0) "-" else ""
        val exponentField = ((bits ushr 52) and 0x7ff).toInt()
        val fraction = bits and 0xfffffffffffffL
        if (exponentField == 0 && fraction == 0L) return sign + "0x0.0p+0"
        val lead: String
        val unbiased: Int
        if (exponentField == 0) {
            lead = "0" // subnormal: 0.fraction times 2^-1022
            unbiased = -1022
        } else {
            lead = "1"
            unbiased = exponentField - 1023
        }
        return sign + "0x" + lead + "." + fraction.toString(16).padStart(13, '0') + "p" +
            (if (unbiased < 0) "-" else "+") + kotlin.math.abs(unbiased)
    }

    fun parse(text: String): Double {
        var s = text
        var negative = false
        if (s.startsWith("-")) { negative = true; s = s.substring(1) } else if (s.startsWith("+")) s = s.substring(1)
        if (!s.startsWith("0x") && !s.startsWith("0X")) throw JsonValueException("not a binary64 hex string: $text")
        s = s.substring(2)
        val p = s.indexOfFirst { it == 'p' || it == 'P' }
        if (p < 0) throw JsonValueException("not a binary64 hex string: $text")
        val exponent = s.substring(p + 1).toIntOrNull() ?: throw JsonValueException("bad exponent: $text")
        val mantissa = s.substring(0, p)
        val dot = mantissa.indexOf('.')
        val whole = if (dot >= 0) mantissa.substring(0, dot) else mantissa
        val fraction = if (dot >= 0) mantissa.substring(dot + 1) else ""
        if (whole.isEmpty() || whole.length > 1 || fraction.length > 13) throw JsonValueException("bad mantissa: $text")
        var significand = whole.toLongOrNull(16) ?: throw JsonValueException("bad mantissa: $text")
        for (ch in fraction) {
            significand = (significand shl 4) or (ch.digitToIntOrNull(16)
                ?: throw JsonValueException("bad mantissa: $text")).toLong()
        }
        val magnitude = scale(significand, exponent - 4 * fraction.length)
        return if (negative) -magnitude else magnitude
    }

    /** Exactly significand times 2^exponent, rounded once. */
    private fun scale(significand: Long, exponent: Int): Double {
        if (significand == 0L) return 0.0
        var m = significand
        var e = exponent
        while (m and 1L == 0L) { m = m ushr 1; e += 1 } // at most 53 significant bits remain
        var value = m.toDouble()
        if (e >= -1022) {
            while (e > 1023) { value *= powerOfTwo(1023); e -= 1023 }
            return value * powerOfTwo(e)
        }
        // A subnormal result: scale to exactly m * 2^-1022 first, then round once.
        value *= powerOfTwo(-1022)
        val rest = e + 1022
        if (rest < -1074) return 0.0
        return value * powerOfTwo(rest)
    }

    private fun powerOfTwo(e: Int): Double = when {
        e in -1022..1023 -> Double.fromBits((e + 1023).toLong() shl 52)
        e > 1023 -> Double.POSITIVE_INFINITY
        e < -1074 -> 0.0
        else -> Double.fromBits(1L shl (e + 1074)) // -1074..-1023: exact subnormal powers
    }
}

/**
 * One generation unit's recorded draws, in the shape generators consume.
 * [upstreamUniforms] are kept beside the keys for audit only.
 */
class DrawTape(
    val drawsVersion: String,
    val raceKeys: Map<TrackId, Map<Lane, Double>>,
    val fisherYates: List<Int>,
    val tieKeys: Map<TrackId, Double>,
    val reservedFirst: List<Int>,
    val reservedSecond: List<Int>,
    val upstreamUniforms: Map<TrackId, Map<Lane, Double>> = emptyMap(),
) {
    fun raceKey(track: TrackId, lane: Lane): Double =
        raceKeys[track]?.get(lane) ?: throw ContractException("the tape has no ${lane.wire} key for $track")

    fun tieKey(track: TrackId): Double =
        tieKeys[track] ?: throw ContractException("the tape has no tie key for $track")

    fun toJson(): JsonObject {
        fun lanes(values: Map<Lane, Double>): JsonObject =
            CanonicalJson.obj(values.keys.sortedBy { it.wire }.map { lane -> lane.wire to CanonicalJson.str(Binary64Hex.format(values.getValue(lane))) })
        fun byTrack(values: Map<TrackId, Map<Lane, Double>>): JsonObject =
            CanonicalJson.obj(values.keys.sorted().map { t -> t.value to lanes(values.getValue(t)) })
        return CanonicalJson.obj(
            "draws_version" to CanonicalJson.str(drawsVersion),
            "race_keys" to byTrack(raceKeys),
            "upstream_uniforms" to byTrack(upstreamUniforms),
            "fisher_yates" to CanonicalJson.arr(fisherYates.map { CanonicalJson.num(it) }),
            "tie_keys" to CanonicalJson.obj(tieKeys.keys.sorted().map { t -> t.value to CanonicalJson.str(Binary64Hex.format(tieKeys.getValue(t))) }),
            "reserved" to CanonicalJson.obj(
                "first" to CanonicalJson.arr(reservedFirst.map { CanonicalJson.num(it) }),
                "second" to CanonicalJson.arr(reservedSecond.map { CanonicalJson.num(it) }),
            ),
        )
    }

    companion object {
        const val VERSION: String = Versions.DRAWS

        /** A recorded unit. Unknown draw versions are unsupported, never skipped. */
        fun fromJson(unit: JsonObject): DrawTape {
            val r = JsonReader(unit)
            val version = r.str("draws_version")
            if (version != VERSION) throw ContractException("unsupported draws version $version")
            fun keyed(name: String): Map<TrackId, Map<Lane, Double>> {
                val out = LinkedHashMap<TrackId, Map<Lane, Double>>()
                for ((track, value) in r.obj(name)) {
                    val lanes = value as? JsonObject ?: throw JsonValueException("$name.$track must be an object")
                    val m = LinkedHashMap<Lane, Double>()
                    for ((laneWire, hex) in lanes) m[Lane.fromWire(laneWire)] = Binary64Hex.parse((hex as JsonPrimitive).content)
                    out[TrackId(track)] = m
                }
                return out
            }
            val ties = LinkedHashMap<TrackId, Double>()
            for ((track, hex) in r.obj("tie_keys")) ties[TrackId(track)] = Binary64Hex.parse((hex as JsonPrimitive).content)
            val reserved = r.obj("reserved")
            val reservedReader = JsonReader(reserved)
            fun ints(elements: List<JsonElement>): List<Int> = elements.map { item ->
                val primitive = item as? JsonPrimitive ?: throw JsonValueException("an integer choice was expected")
                if (!CanonicalJson.isIntegerLiteral(primitive)) throw JsonValueException("an integer choice was expected")
                primitive.content.toInt()
            }
            return DrawTape(
                drawsVersion = version,
                raceKeys = keyed("race_keys"),
                fisherYates = ints(r.arr("fisher_yates")),
                tieKeys = ties,
                reservedFirst = ints(reservedReader.arr("first")),
                reservedSecond = ints(reservedReader.arr("second")),
                upstreamUniforms = if (r.has("upstream_uniforms")) keyed("upstream_uniforms") else emptyMap(),
            )
        }
    }
}

/** The runtime hash stream of validation/draws.py: one uniform per field list. */
object DrawStream {
    /** SHA-256 over domain-separated, length-prefixed UTF-8 fields. */
    fun digest(vararg fields: String): ByteArray {
        var length = 0
        val encoded = ArrayList<ByteArray>(fields.size)
        for (f in fields) {
            val raw = f.encodeToByteArray()
            length += 4 + raw.size
            encoded += raw
        }
        val message = ByteArray(length)
        var offset = 0
        for (raw in encoded) {
            val size = raw.size
            message[offset] = (size ushr 24).toByte()
            message[offset + 1] = (size ushr 16).toByte()
            message[offset + 2] = (size ushr 8).toByte()
            message[offset + 3] = size.toByte()
            raw.copyInto(message, offset + 4)
            offset += 4 + size
        }
        return Sha256.digest(message)
    }

    /** Lower-case hexadecimal of the field list's digest. */
    fun digestHex(vararg fields: String): String = Sha256.formatHex(digest(*fields))

    /** A binary64 in [0, 1) with 53 explicit bits. */
    fun uniform(vararg fields: String): Double {
        val d = digest(*fields)
        var top = 0L
        for (i in 0 until 8) top = (top shl 8) or (d[i].toLong() and 0xffL)
        return (top ushr 11).toDouble() / 9_007_199_254_740_992.0
    }

    /** Exponential race key -ln(U)/weight for one track in one lane. */
    fun raceKey(uniform: Double, weight: Double): Double = -ln(uniform) / weight
}

/**
 * What allocates one runtime unit's draws. The phone runtime has its own
 * identity: it is never labelled as the Python fixture stream and claims no
 * shared-seed parity with it.
 */
data class DrawAllocation(val installationId: String, val epochId: String, val unitId: GenerationUnitId, val method: Method) {
    companion object {
        const val ALLOCATION_VERSION = "phone-runtime-sha256-53/1"
    }
}

object RuntimeDraws {
    /** Record every draw a generation consumes, keeping the actual keys and integers. */
    fun buildTape(
        allocation: DrawAllocation,
        weights: Map<TrackId, Pair<Double, Double>>,
        lanes: List<Lane>,
        n: Int,
        reserveRange: IntRange? = null,
    ): DrawTape {
        fun identity(purpose: String, vararg rest: String): Array<out String> = arrayOf(
            DrawAllocation.ALLOCATION_VERSION, allocation.installationId, allocation.epochId,
            allocation.unitId.value, allocation.method.wire, purpose, *rest,
        )
        fun unit(purpose: String, vararg rest: String): Double = DrawStream.uniform(*identity(purpose, *rest))

        val raceKeys = LinkedHashMap<TrackId, Map<Lane, Double>>()
        val upstream = LinkedHashMap<TrackId, Map<Lane, Double>>()
        for (t in weights.keys.sorted()) {
            val keys = LinkedHashMap<Lane, Double>()
            val uniforms = LinkedHashMap<Lane, Double>()
            for (lane in lanes) {
                var u = unit("race", lane.wire, t.value)
                u = minOf(maxOf(u, 1e-300), 1.0 - 1e-16) // keep U inside (0, 1)
                uniforms[lane] = u
                val w = when (lane) { Lane.FLEXIBLE -> weights.getValue(t).first; Lane.COVERAGE -> weights.getValue(t).second }
                keys[lane] = DrawStream.raceKey(u, w)
            }
            raceKeys[t] = keys
            upstream[t] = uniforms
        }
        fun choices(purpose: String, first: Int, last: Int): List<Int> {
            val out = ArrayList<Int>()
            for (i in last downTo first + 1) out += (unit(purpose, i.toString()) * (i + 1)).toInt()
            return out
        }
        fun shuffledRange(purpose: String, first: Int, last: Int): List<Int> {
            val out = (first..last).toMutableList()
            for (i in out.size - 1 downTo 1) {
                val j = (unit(purpose, i.toString()) * (i + 1)).toInt()
                val tmp = out[i]; out[i] = out[j]; out[j] = tmp
            }
            return out
        }
        val reserved: Pair<List<Int>, List<Int>> = if (reserveRange == null || reserveRange.last < reserveRange.first) {
            emptyList<Int>() to emptyList<Int>()
        } else {
            shuffledRange("reserve-first", 1, reserveRange.first) to
                shuffledRange("reserve-second", reserveRange.first + 1, reserveRange.last)
        }
        return DrawTape(
            drawsVersion = DrawTape.VERSION,
            raceKeys = raceKeys,
            fisherYates = choices("fisher-yates", 0, n - 1),
            tieKeys = weights.keys.sorted().associateWith { unit("oldest-tie", it.value) },
            reservedFirst = reserved.first,
            reservedSecond = reserved.second,
            upstreamUniforms = upstream,
        )
    }
}
