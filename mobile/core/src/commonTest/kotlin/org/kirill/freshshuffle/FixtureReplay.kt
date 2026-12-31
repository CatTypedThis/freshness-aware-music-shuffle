package org.kirill.freshshuffle

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.evidence.JsonCompare
import org.kirill.freshshuffle.evidence.JsonReader
import org.kirill.freshshuffle.evidence.ObservationJson
import org.kirill.freshshuffle.evidence.Sha256
import org.kirill.freshshuffle.evidence.asText
import org.kirill.freshshuffle.evidence.TransitionJson
import org.kirill.freshshuffle.evidence.textList
import org.kirill.freshshuffle.history.HistoryState
import org.kirill.freshshuffle.history.ListeningReducer
import org.kirill.freshshuffle.history.TransitionResult
import org.kirill.freshshuffle.model.ClaimPolicy
import org.kirill.freshshuffle.model.ContractException
import org.kirill.freshshuffle.model.GenerationUnitId
import org.kirill.freshshuffle.shuffle.Method
import org.kirill.freshshuffle.model.PoolDeclaration
import org.kirill.freshshuffle.model.PoolId
import org.kirill.freshshuffle.model.PoolKind
import org.kirill.freshshuffle.model.Preference
import org.kirill.freshshuffle.model.RoutingPolicy
import org.kirill.freshshuffle.model.Track
import org.kirill.freshshuffle.model.TrackId
import org.kirill.freshshuffle.model.Versions
import org.kirill.freshshuffle.shuffle.DefaultShuffleEngine
import org.kirill.freshshuffle.shuffle.DrawTape
import org.kirill.freshshuffle.shuffle.GenerationInput
import org.kirill.freshshuffle.shuffle.GeneratorConfig
import org.kirill.freshshuffle.shuffle.ShuffleEngine

/**
 * Replays one committed fixture through this implementation and reports every
 * difference. It follows validation/replay.py's driver: the generation is
 * compared by exact order, evidence and weights, then each action's transitions
 * and state by structural comparison at the fixture's tolerances. An
 * unsupported version, a refused action or an exception is a difference, never
 * a skip.
 */
object FixtureReplay {
    class Report(
        val fixtureId: String,
        val actions: Int = 0,
        val checks: Map<String, Int> = emptyMap(),
        val differences: List<JsonCompare.Difference>,
    ) {
        val ok: Boolean get() = differences.isEmpty()

        fun summary(): String = "$fixtureId: " + (
            if (ok) "ok ($actions actions, $checks)" else differences.take(6).joinToString(prefix = "${differences.size} difference(s): ")
            )
    }

    /** The producer's own serialization digests are not part of the contract. */
    private val UNCOMPARED_KEYS = setOf("sha256", "shadow_sha256")

    /** The committed hash index: fixture id to its manifest hash, file hashes and tags. */
    fun index(): JsonObject = JsonReader(CanonicalJson.parseObject(FixtureFiles.readIndex().decodeToString())).obj("fixtures")

    /**
     * Runs one fixture. [replace] may substitute the text of a fixture file
     * before it is used; it exists so a test can prove an edited fixture fails.
     */
    fun run(fixtureId: String, replace: (fileName: String) -> String? = { null }): Report {
        fun text(name: String): String = replace(name) ?: Fixtures.text(fixtureId, name)
        val differences = ArrayList<JsonCompare.Difference>()
        val checks = LinkedHashMap<String, Int>()
        fun count(name: String) { checks[name] = (checks[name] ?: 0) + 1 }

        val input = CanonicalJson.parseObject(text("input.json"))
        val actions = CanonicalJson.parse(text("actions.json")) as JsonArray
        val tape = CanonicalJson.parseObject(text("tape.json"))
        val expected = CanonicalJson.parseObject(text("expected.json"))
        val reader = JsonReader(input)
        val required = listOf(
            "fixture_version" to Versions.FIXTURE,
            "listening_version" to Versions.LISTENING,
            "algorithm_version" to Versions.ALGORITHM,
            "numeric_policy" to Versions.NUMERIC_POLICY,
            "draws_version" to Versions.DRAWS,
        )
        for ((key, supported) in required) {
            val found = reader.strOrNull(key)
            if (found != supported) differences += JsonCompare.Difference("input.$key", supported, "unsupported: $found")
        }
        if (differences.isNotEmpty()) return Report(fixtureId, checks = checks, differences = differences)

        val tolerances = JsonReader(reader.obj("tolerances"))
        val timeTolerance = tolerances.double("time_seconds")
        val weightTolerance = tolerances.double("weight_absolute")

        try {
            val tracks = ArrayList<Track>()
            for ((_, v) in reader.obj("tracks")) {
                val t = JsonReader(v as JsonObject)
                tracks += Track(
                    TrackId(t.str("track_id")), t.str("artist"), t.str("album"),
                    t.double("duration_seconds"), Preference.fromWire(t.str("preference")),
                )
            }
            val pools = reader.arr("pools").map { item ->
                val p = JsonReader(item as JsonObject)
                PoolDeclaration(PoolId(p.str("pool_id")), PoolKind.fromWire(p.str("kind")), textList(p.arr("members")).map { TrackId(it) })
            }
            var state = HistoryState.create(tracks, pools, RoutingPolicy.fromJson(reader.obj("policy")), ClaimPolicy.fromWire(reader.str("claim_policy")))
            val config = GeneratorConfig.fromJson(reader.obj("config"))
            val tapes = LinkedHashMap<String, DrawTape>()
            for ((unitId, unit) in JsonReader(tape).obj("units")) {
                if (JsonReader(unit as JsonObject).str("draws_version") != Versions.DRAWS) {
                    differences += JsonCompare.Difference("tape.units.$unitId.draws_version", Versions.DRAWS, "unsupported")
                }
                tapes[unitId] = DrawTape.fromJson(unit)
            }
            val generations = JsonReader(expected).obj("generations")
            val expectedTransitions = expected.getValue("transitions") as JsonArray
            val expectedStates = expected.getValue("states") as JsonArray
            val engine: ShuffleEngine = DefaultShuffleEngine
            val reducer = ListeningReducer()

            fun compare(want: JsonElement?, got: JsonElement?, tolerance: Double, path: String) {
                JsonCompare.compare(want, got, tolerance, path, differences)
            }

            /** Drops the producer's own digests before a transition is compared. */
            fun stripped(events: JsonArray): JsonArray = JsonArray(events.map { event ->
                JsonObject((event as JsonObject).filterKeys { it !in UNCOMPARED_KEYS })
            })

            for ((i, actionElement) in actions.withIndex()) {
                val action = actionElement as JsonObject
                val actionReader = JsonReader(action)
                val atMs = actionReader.longOrNull("at_ms")
                val observation = if (actionReader.str("op") == "shuffle") {
                    // the generation reads the state as of this action's own clock
                    val poolId = PoolId(actionReader.str("pool"))
                    val unitId = actionReader.str("unit_id")
                    val tapeForUnit = tapes[unitId] ?: throw ContractException("no tape for unit $unitId")
                    val result = engine.generate(
                        GenerationInput(state.snapshotFor(poolId, atMs ?: state.clockMs), Method.fromWire(actionReader.str("method")), GenerationUnitId(unitId), config),
                        tapeForUnit,
                    )
                    val want = generations[unitId] as? JsonObject ?: throw ContractException("no expected generation for unit $unitId")
                    val got = result.toJson()
                    compare(want["order"], got["order"], 0.0, "$unitId.order")
                    compare(want["evidence"], got["evidence"], timeTolerance, "$unitId.evidence")
                    compare(want["weights"], got["weights"], weightTolerance, "$unitId.weights")
                    val wantDigest = JsonReader(want).str("digest")
                    if (result.digest != wantDigest) differences += JsonCompare.Difference("$unitId.digest", wantDigest, result.digest)
                    count("generations")
                    count("weights")
                    ObservationJson.shuffleOf(action, result.order, result.digest)
                } else {
                    ObservationJson.fromJson(action)
                }

                val applied = when (val outcome = reducer.apply(state, observation)) {
                    is TransitionResult.Refused -> {
                        differences += JsonCompare.Difference("transitions[$i]", "applied", "refused: ${outcome.reason}")
                        return Report(fixtureId, i, checks, differences)
                    }
                    is TransitionResult.Applied -> outcome
                }
                state = applied.state
                if (i >= expectedTransitions.size || i >= expectedStates.size) {
                    differences += JsonCompare.Difference("transitions[$i]", "no further expected action", "unexpected action")
                    continue
                }
                compare(stripped(expectedTransitions[i] as JsonArray), stripped(TransitionJson.toJson(applied.transitions)), timeTolerance, "transitions[$i]")
                count("transitions")
                compare(expectedStates[i], state.view(), timeTolerance, "states[$i]")
                count("states")
            }
            if (actions.size != expectedTransitions.size || actions.size != expectedStates.size) {
                differences += JsonCompare.Difference("actions", "len ${expectedTransitions.size}", "len ${actions.size}")
            }
        } catch (e: Exception) {
            differences += JsonCompare.Difference("exception", null, "${e::class.simpleName}: ${e.message}")
        }
        return Report(fixtureId, actions.size, checks, differences)
    }

    /** The manifest hash in the index, and every file hash the manifest declares. */
    fun hashIndexDifferences(fixtureId: String): List<String> {
        val problems = ArrayList<String>()
        val entry = JsonReader(index().getValue(fixtureId) as JsonObject)
        val manifestBytes = FixtureFiles.read(fixtureId, "manifest.json")
        val manifestHash = Sha256.hex(manifestBytes)
        if (manifestHash != entry.str("manifest_sha256")) problems += "$fixtureId/manifest.json sha256 $manifestHash is not the indexed ${entry.str("manifest_sha256")}"
        val manifest = JsonReader(CanonicalJson.parseObject(manifestBytes.decodeToString()))
        if (manifest.keys != setOf("files", "fixture_id", "tags", "tolerances")) problems += "$fixtureId/manifest.json keys ${manifest.keys}"
        val files = manifest.obj("files")
        if (files.keys != setOf("actions.json", "expected.json", "input.json", "tape.json")) problems += "$fixtureId/manifest.json lists ${files.keys}"
        for ((name, want) in files) {
            val got = Sha256.hex(FixtureFiles.read(fixtureId, name))
            if (got != asText(want)) problems += "$fixtureId/$name sha256 $got is not the declared ${asText(want)}"
        }
        return problems
    }
}
