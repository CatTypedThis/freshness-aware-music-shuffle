package org.kirill.freshshuffle.model

import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.evidence.JsonReader
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/*
 * Typed identities, contract versions and the vocabulary shared by generation,
 * listening and evidence. Nothing here knows a platform, a clock or a file.
 */

/** An action the contract does not permit. The caller's state is left as it was. */
class ContractException(message: String) : RuntimeException(message)

fun idJson(value: String): JsonPrimitive = CanonicalJson.str(value)

fun List<String>.idsJson() = CanonicalJson.arr(map { CanonicalJson.str(it) })

/** Identifiers are assigned values, never a URI, a path or a queue position. */
@JvmInline
value class TrackId(val value: String) : Comparable<TrackId> {
    override fun compareTo(other: TrackId): Int = value.compareTo(other.value)
    override fun toString(): String = value
    val json: JsonPrimitive get() = CanonicalJson.str(value)
}

@JvmInline
value class PoolId(val value: String) : Comparable<PoolId> {
    override fun compareTo(other: PoolId): Int = value.compareTo(other.value)
    override fun toString(): String = value
    val json: JsonPrimitive get() = CanonicalJson.str(value)
}

@JvmInline
value class EncounterId(val value: String) : Comparable<EncounterId> {
    override fun compareTo(other: EncounterId): Int = value.compareTo(other.value)
    override fun toString(): String = value
}

@JvmInline
value class QueueEntryId(val value: String) : Comparable<QueueEntryId> {
    override fun compareTo(other: QueueEntryId): Int = value.compareTo(other.value)
    override fun toString(): String = value
    val json: JsonPrimitive get() = CanonicalJson.str(value)
}

@JvmInline
value class QueueId(val value: String) {
    override fun toString(): String = value
}

/** One generation unit: the id under which a tape was allocated and a queue was generated. */
@JvmInline
value class GenerationUnitId(val value: String) {
    override fun toString(): String = value
}

/** Contract versions. Event, package, algorithm and store versions evolve separately. */
object Versions {
    const val LISTENING = "listening/3"
    const val ALGORITHM = "shuffle/2"
    const val NUMERIC_POLICY = "binary64-exposure-1e-9/2"
    const val DRAWS = "recorded-integers-and-binary64-keys/1"
    const val FIXTURE = "portable-v3/1"
    const val EVENT = "event/1"
    const val EVIDENCE_PACKAGE = "mobile-evidence/1"
    const val STORE_SCHEMA = "mobile-store/1"
    const val AUDIO_PAYLOAD_FINGERPRINT = "audio-payload/1"

    /** Seconds: delivered time and exposure compare within this tolerance. */
    const val EXPOSURE_TOLERANCE_SECONDS = 1e-9
}

/** An explicit track preference. It only scales flexible weight; nothing is excluded. */
enum class Preference(val wire: String, val multiplier: Double) {
    LESS("less", 0.5),
    NEUTRAL("neutral", 1.0),
    LIKED("liked", 1.5),
    FAVORITE("favorite", 2.0);

    companion object {
        fun fromWire(wire: String): Preference =
            entries.firstOrNull { it.wire == wire } ?: throw ContractException("unknown preference $wire")

        fun fromJson(value: String?): Preference = if (value == null) NEUTRAL else fromWire(value)
    }
}

/** Library metadata. Only the explicit preference changes after import. */
data class Track(
    val trackId: TrackId,
    val artist: String,
    val album: String,
    val durationSeconds: Double,
    val preference: Preference = Preference.NEUTRAL,
) {
    init {
        require(durationSeconds > 0.0) { "$trackId needs a positive duration" }
    }
}

enum class PoolKind(val wire: String) {
    ALL_SONGS("all_songs"),
    PLAYLIST("playlist");

    companion object {
        fun fromWire(wire: String): PoolKind =
            entries.firstOrNull { it.wire == wire } ?: throw ContractException("unknown pool kind $wire")
    }
}

/** How listening in one source pool reaches another destination pool. */
enum class RouteMode(val wire: String) {
    NONE("none"),
    PARTIAL("partial"),
    FULL("full");

    companion object {
        fun fromWire(wire: String): RouteMode =
            entries.firstOrNull { it.wire == wire } ?: throw ContractException("unknown route mode $wire")
    }
}

/**
 * full_authorized_only: a permitted full import closes the destination's claim.
 * source_only: the experimental contrast; it refreshes recency and the counter
 * but leaves the destination claim open.
 */
enum class ClaimPolicy(val wire: String) {
    FULL_AUTHORIZED_ONLY("full_authorized_only"),
    SOURCE_ONLY("source_only");

    companion object {
        fun fromWire(wire: String): ClaimPolicy =
            entries.firstOrNull { it.wire == wire } ?: throw ContractException("unknown claim policy")
    }
}

/** How an encounter began. Exploration evidence depends on it; shared history does not. */
enum class Provenance(val wire: String) {
    QUEUE("queue"),
    MANUAL("manual"),
    REPLAY("replay"),
    REPEAT("repeat");

    companion object {
        fun fromWire(wire: String): Provenance =
            entries.firstOrNull { it.wire == wire } ?: throw ContractException("unknown provenance $wire")
    }
}

/** Conditions under which track position advances without delivered audio. */
enum class CountableFlag(val wire: String) {
    PAUSED("paused"),
    SEEKED("seeked"),
    BUFFERING("buffering"),
    MUTED("muted");

    companion object {
        val ORDER: List<CountableFlag> = entries.toList()
    }
}

/** A pool as it was declared. Membership operations are journalled separately. */
data class PoolDeclaration(val poolId: PoolId, val kind: PoolKind, val members: List<TrackId>)

/** One explicit exception to the general routing defaults. */
data class RouteOverride(val source: PoolId, val destination: PoolId, val mode: RouteMode)

/**
 * A routing policy. An explicit exception for a route wins; otherwise the
 * destination's general default applies. A pool's own listening is always direct.
 */
data class RoutingPolicy(val generalAllSongs: RouteMode, val generalPlaylists: RouteMode, val overrides: List<RouteOverride>) {
    fun toJson(): JsonObject = CanonicalJson.obj(
        "general" to CanonicalJson.obj(
            "all_songs" to CanonicalJson.str(generalAllSongs.wire),
            "playlists" to CanonicalJson.str(generalPlaylists.wire),
        ),
        "overrides" to CanonicalJson.arr(overrides.map { o ->
            CanonicalJson.obj(
                "source" to o.source.json,
                "destination" to o.destination.json,
                "mode" to CanonicalJson.str(o.mode.wire),
            )
        }),
    )

    companion object {
        /** The initial policy: no route imports anything. */
        val ISOLATED = RoutingPolicy(RouteMode.NONE, RouteMode.NONE, emptyList())

        /**
         * Checks a policy's shape and returns a normalized copy. An override
         * with mode "inherit" reverts to inheritance and is dropped.
         */
        fun validate(policy: RoutingPolicy): RoutingPolicy {
            val kept = ArrayList<RouteOverride>()
            for (o in policy.overrides) {
                if (o.source == o.destination) throw ContractException("a pool's own listening is direct, not a route")
                kept += o
            }
            return RoutingPolicy(policy.generalAllSongs, policy.generalPlaylists, kept)
        }

        fun fromJson(policy: JsonObject): RoutingPolicy {
            val reader = JsonReader(policy)
            if (reader.keys != setOf("general", "overrides")) throw ContractException("policy needs exactly general and overrides")
            val general = reader.obj("general")
            val generalReader = JsonReader(general)
            if (generalReader.keys != setOf("all_songs", "playlists")) throw ContractException("policy.general needs all_songs and playlists")
            val overrides = reader.arr("overrides").map { item ->
                val o = item as? JsonObject ?: throw ContractException("override needs source, destination and mode")
                val r = JsonReader(o)
                if (r.keys != setOf("source", "destination", "mode")) throw ContractException("override needs source, destination and mode")
                val mode = r.str("mode")
                if (mode == "inherit") return@map null  // reversion to inheritance removes the exception
                RouteOverride(PoolId(r.str("source")), PoolId(r.str("destination")), RouteMode.fromWire(mode))
            }.filterNotNull()
            return validate(RoutingPolicy(
                RouteMode.fromWire(generalReader.str("all_songs")),
                RouteMode.fromWire(generalReader.str("playlists")),
                overrides,
            ))
        }
    }
}
