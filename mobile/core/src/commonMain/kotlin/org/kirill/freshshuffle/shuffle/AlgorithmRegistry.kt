package org.kirill.freshshuffle.shuffle

import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.evidence.Sha256
import org.kirill.freshshuffle.model.ContractException
import org.kirill.freshshuffle.model.GenerationUnitId
import org.kirill.freshshuffle.model.Method
import org.kirill.freshshuffle.model.TrackId
import org.kirill.freshshuffle.model.Versions
import kotlinx.serialization.json.JsonObject

/*
 * The immutable algorithm registry and the identity of one build's generation
 * implementation. The phone runtime has a distinct identity: it is never
 * relabelled as the Python engine and claims no shared-seed parity with it.
 */

/** Which methods a build offers. A control stays unshipped until its own-rule checks pass. */
enum class Availability(val wire: String) {
    NORMAL("normal"),
    PENDING_OWN_RULE_CHECKS("pending_own_rule_checks"),
    DIAGNOSTIC("diagnostic"),
}

data class AlgorithmDescriptor(val method: Method, val title: String, val availability: Availability)

/**
 * What a retained queue must name: implementation source hash, method,
 * algorithm, listening/numeric/config versions, the random-draw scheme and the
 * immutable configuration.
 */
data class ImplementationIdentity(
    val implementationId: String,
    val sourceSha256: String,
    val algorithmVersion: String = Versions.ALGORITHM,
    val listeningVersion: String = Versions.LISTENING,
    val numericPolicy: String = Versions.NUMERIC_POLICY,
    val drawsScheme: String = DrawAllocation.ALLOCATION_VERSION,
    val config: GeneratorConfig = GeneratorConfig(),
) {
    init {
        if (!sourceSha256.matches(Regex("[0-9a-f]{64}"))) throw ContractException("the implementation source hash must be a sha256")
    }

    /** Stable digest of the whole identity. */
    val digest: String
        get() = CanonicalJson.digest(toJson())

    fun toJson(): JsonObject = CanonicalJson.obj(
        "implementation_id" to CanonicalJson.str(implementationId),
        "source_sha256" to CanonicalJson.str(sourceSha256),
        "algorithm_version" to CanonicalJson.str(algorithmVersion),
        "listening_version" to CanonicalJson.str(listeningVersion),
        "numeric_policy" to CanonicalJson.str(numericPolicy),
        "draws_scheme" to CanonicalJson.str(drawsScheme),
        "config" to config.identity,
    )

    companion object {
        /** The identity of this core module's source tree. */
        fun ofSources(implementationId: String, sources: Map<String, ByteArray>): ImplementationIdentity {
            val index = CanonicalJson.obj(sources.keys.sorted().map { path ->
                path to CanonicalJson.str(Sha256.hex(sources.getValue(path)))
            })
            return ImplementationIdentity(implementationId, CanonicalJson.digest(index))
        }
    }
}

object AlgorithmRegistry {
    /** B remains the provisional default until every validation gate passes. */
    val PROVISIONAL_DEFAULT: Method = Method.CANDIDATE_B

    val SUPPORTED: List<AlgorithmDescriptor> = listOf(
        AlgorithmDescriptor(Method.CANDIDATE_B, "Rediscovery B", Availability.NORMAL),
        AlgorithmDescriptor(Method.CANDIDATE_A, "Rediscovery A", Availability.NORMAL),
        AlgorithmDescriptor(Method.FRESH_UNIFORM, "Fresh uniform", Availability.NORMAL),
        AlgorithmDescriptor(Method.WEIGHTS_ONLY, "Weights only", Availability.PENDING_OWN_RULE_CHECKS),
        AlgorithmDescriptor(Method.OLDEST_FIRST, "Oldest first", Availability.DIAGNOSTIC),
    )

    fun descriptor(method: Method): AlgorithmDescriptor =
        SUPPORTED.firstOrNull { it.method == method } ?: throw ContractException("unsupported method ${method.wire}")

    /** The registry as recorded in a queue bundle. */
    fun describe(identity: ImplementationIdentity): JsonObject = CanonicalJson.obj(
        "implementation" to identity.toJson(),
        "provisional_default" to CanonicalJson.str(PROVISIONAL_DEFAULT.wire),
        "methods" to CanonicalJson.arr(SUPPORTED.map { d ->
            CanonicalJson.obj(
                "method" to CanonicalJson.str(d.method.wire),
                "title" to CanonicalJson.str(d.title),
                "availability" to CanonicalJson.str(d.availability.wire),
            )
        }),
    )
}

/** A generation together with the runtime tape that produced it, as retained in the queue bundle. */
class RuntimeGeneration(val result: GenerationResult, val tape: DrawTape)

/**
 * Generates with runtime draws and keeps everything the generation consumed.
 * Keys and choices are retained because logarithm differences between
 * implementations may change close ranks; the retained tape replays exactly.
 */
fun generateWithRuntimeDraws(
    snapshot: PoolSnapshot,
    method: Method,
    unitId: GenerationUnitId,
    allocation: DrawAllocation,
    config: GeneratorConfig = GeneratorConfig(),
    engine: ShuffleEngine = DefaultShuffleEngine,
): RuntimeGeneration {
    val now = snapshot.nowMs
    val laneWeights = snapshot.tracks.keys.sorted().associateWith { t ->
        val w = weights(config.recency, snapshot.tracks.getValue(t), now)
        w.flexible to w.coverage
    }
    val n = snapshot.tracks.size
    val reserve = if (method == Method.CANDIDATE_B) {
        minOf(config.floors[0].horizon, n)..minOf(config.floors[1].horizon, n)
    } else {
        null
    }
    val tape = RuntimeDraws.buildTape(allocation, laneWeights, lanesFor(method), n, reserve)
    val result = engine.generate(GenerationInput(snapshot, method, unitId, config), tape)
    return RuntimeGeneration(result, tape)
}
