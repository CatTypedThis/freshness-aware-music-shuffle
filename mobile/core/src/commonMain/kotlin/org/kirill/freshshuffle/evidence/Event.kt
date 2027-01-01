package org.kirill.freshshuffle.evidence

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import org.kirill.freshshuffle.history.GeneratedOrder
import org.kirill.freshshuffle.history.HistoryScope
import org.kirill.freshshuffle.history.Observation
import org.kirill.freshshuffle.history.QueueEdit
import org.kirill.freshshuffle.history.Transition
import org.kirill.freshshuffle.model.ContractException
import org.kirill.freshshuffle.model.CountableFlag
import org.kirill.freshshuffle.model.EncounterId
import org.kirill.freshshuffle.model.PoolId
import org.kirill.freshshuffle.model.Preference
import org.kirill.freshshuffle.model.Provenance
import org.kirill.freshshuffle.model.QueueEntryId
import org.kirill.freshshuffle.model.RoutingPolicy
import org.kirill.freshshuffle.model.Track
import org.kirill.freshshuffle.model.TrackId
import org.kirill.freshshuffle.model.Versions

/*
 * The versioned event schema (event/1).
 *
 * A journal event is an envelope around a typed payload. Playback, queue,
 * membership and policy observations use the portable action vocabulary that
 * the committed fixtures use, so an independent reader meets the same shapes
 * the Python engine was checked against. Versions evolve separately; an
 * unknown required version fails replay instead of being skipped.
 */

private typealias PairList = List<Pair<String, JsonElement?>>

/** Observations in the portable action vocabulary. */
object ObservationJson {
    /** Reads one action. A shuffle carries no order here; bind it with [shuffleOf]. */
    fun fromJson(action: JsonObject): Observation {
        val r = JsonReader(action)
        val atMs = r.longOrNull("at_ms")
        return when (val op = r.str("op")) {
            "start" -> Observation.EncounterStarted(
                atMs, EncounterId(r.str("encounter_id")), TrackId(r.str("track_id")), PoolId(r.str("source_pool")),
                r.strOrNull("provenance")?.let { Provenance.fromWire(it) } ?: Provenance.QUEUE,
                r.strOrNull("queue_entry_id")?.let { QueueEntryId(it) },
            )
            "checkpoint" -> Observation.Checkpoint(
                atMs, EncounterId(r.str("encounter_id")), r.double("position_seconds"),
                r.boolOrNull("playing") ?: true,
                CountableFlag.ORDER.filter { r.boolOrNull(it.wire) == true }.toSet(),
            )
            "end" -> Observation.EncounterEnded(
                atMs, EncounterId(r.str("encounter_id")), r.doubleOrNull("final_position_seconds"), r.strOrNull("reason"),
                r.boolOrNull("natural_end") ?: false, r.boolOrNull("seek_to_end") ?: false,
            )
            "shuffle" -> throw ContractException("a shuffle observation needs its generated order; bind it with shuffleOf")
            "queue_edit" -> {
                val entryId = QueueEntryId(r.str("entry_id"))
                val edit = when (val kind = r.str("action")) {
                    "add" -> QueueEdit.Add(entryId, TrackId(r.str("track_id")), r.strOrNull("after_entry_id")?.let { QueueEntryId(it) })
                    "remove" -> QueueEdit.Remove(entryId)
                    "move" -> QueueEdit.Move(entryId, r.int("to_index"))
                    else -> throw ContractException("unknown queue edit $kind")
                }
                Observation.QueueEdited(atMs, PoolId(r.str("pool")), edit)
            }
            "membership" -> Observation.MembershipChanged(
                atMs, PoolId(r.str("pool")),
                // both lists are optional in the reference: an absent one is no change
                textList(r.arrOrEmpty("add")).map { TrackId(it) }, textList(r.arrOrEmpty("remove")).map { TrackId(it) },
            )
            "preference" -> Observation.PreferenceSet(atMs, TrackId(r.str("track_id")), Preference.fromWire(r.str("preference")))
            "policy" -> Observation.PolicyChanged(
                atMs, RoutingPolicy.fromJson(r.obj("policy")), r.boolOrNull("apply_history") ?: false,
                (action["history_scope"] as? JsonObject)?.let { HistoryScope.fromJson(it) },
            )
            "reload" -> Observation.StateReloaded(atMs)
            "tracks_upserted" -> Observation.TracksUpserted(
                atMs,
                r.arr("tracks").map { item ->
                    val t = JsonReader(item as JsonObject)
                    Track(
                        TrackId(t.str("track_id")), t.str("artist"), t.str("album"), t.double("duration_seconds"),
                        Preference.fromWire(t.str("preference")),
                    )
                },
            )
            else -> throw ContractException("unsupported observation $op")
        }
    }

    /** A shuffle action bound to the order and digest a generation produced for it. */
    fun shuffleOf(action: JsonObject, order: List<TrackId>, digest: String): Observation.Shuffle {
        val r = JsonReader(action)
        if (r.str("op") != "shuffle") throw ContractException("not a shuffle action")
        val unitId = r.str("unit_id")
        return Observation.Shuffle(r.longOrNull("at_ms"), PoolId(r.str("pool")), GeneratedOrder(unitId, r.str("method"), order, digest))
    }

    fun toJson(o: Observation): JsonObject {
        val at: PairList = listOf("at_ms" to o.atMs?.let { CanonicalJson.num(it) })
        fun obj(pairs: PairList): JsonObject = CanonicalJson.obj(pairs)
        fun op(name: String): Pair<String, JsonElement?> = "op" to CanonicalJson.str(name)
        fun id(value: String): JsonElement = CanonicalJson.str(value)
        fun ids(values: List<TrackId>): JsonElement = CanonicalJson.arr(values.map { it.json })
        return when (o) {
            is Observation.EncounterStarted -> obj(at + listOf(
                op("start"), "encounter_id" to id(o.encounterId.value), "track_id" to o.trackId.json,
                "source_pool" to o.sourcePool.json, "provenance" to id(o.provenance.wire),
                "queue_entry_id" to o.queueEntryId?.let { id(it.value) },
            ))
            is Observation.Checkpoint -> obj(at + listOf(
                op("checkpoint"), "encounter_id" to id(o.encounterId.value),
                "position_seconds" to CanonicalJson.num(o.positionSeconds), "playing" to CanonicalJson.num(o.playing),
            ) + CountableFlag.ORDER.filter { it in o.flags }.map { it.wire to CanonicalJson.num(true) })
            is Observation.EncounterEnded -> obj(at + listOf(
                op("end"), "encounter_id" to id(o.encounterId.value),
                "final_position_seconds" to o.finalPositionSeconds?.let { CanonicalJson.num(it) },
                "reason" to o.reason?.let { CanonicalJson.str(it) },
                "natural_end" to CanonicalJson.num(o.naturalEnd), "seek_to_end" to CanonicalJson.num(o.seekToEnd),
            ))
            is Observation.Shuffle -> obj(at + listOf(
                op("shuffle"), "pool" to o.pool.json, "method" to id(o.generation.method),
                "unit_id" to id(o.generation.unitId), "order" to ids(o.generation.order),
                "digest" to id(o.generation.digest),
            ))
            is Observation.QueueEdited -> {
                val common: PairList = at + listOf(
                    op("queue_edit"), "pool" to o.pool.json, "action" to id(o.edit.wire),
                    "entry_id" to id(o.edit.entryId.value),
                )
                when (val e = o.edit) {
                    is QueueEdit.Add -> obj(common + listOf(
                        "track_id" to e.trackId.json, "after_entry_id" to e.afterEntryId?.let { id(it.value) },
                    ))
                    is QueueEdit.Remove -> obj(common)
                    is QueueEdit.Move -> obj(common + listOf("to_index" to CanonicalJson.num(e.toIndex)))
                }
            }
            is Observation.MembershipChanged -> obj(at + listOf(
                op("membership"), "pool" to o.pool.json, "add" to ids(o.add), "remove" to ids(o.remove),
            ))
            is Observation.PreferenceSet -> obj(at + listOf(
                op("preference"), "track_id" to o.trackId.json, "preference" to id(o.preference.wire),
            ))
            is Observation.PolicyChanged -> obj(at + listOf(
                op("policy"), "policy" to o.policy.toJson(), "apply_history" to CanonicalJson.num(o.applyHistory),
                "history_scope" to o.historyScope?.toJson(),
            ))
            is Observation.StateReloaded -> obj(at + listOf(op("reload")))
            is Observation.TracksUpserted -> obj(at + listOf(
                op("tracks_upserted"),
                "tracks" to CanonicalJson.arr(o.tracks.map { t ->
                    CanonicalJson.obj(
                        "track_id" to t.trackId.json, "artist" to CanonicalJson.str(t.artist), "album" to CanonicalJson.str(t.album),
                        "duration_seconds" to CanonicalJson.num(t.durationSeconds), "preference" to CanonicalJson.str(t.preference.wire),
                    )
                }),
            ))
        }
    }

    fun toJson(observations: Collection<Observation>): JsonArray = CanonicalJson.arr(observations.map { toJson(it) })
}

/** Transitions in the vocabulary the fixtures record. */
object TransitionJson {
    fun toJson(transitions: Collection<Transition>): JsonArray = CanonicalJson.arr(transitions.map { it.toJson() })
}

/**
 * One journal event. The sequence is unique per epoch and gap-detectable; the
 * payload version evolves separately from the package version.
 */
class EventEnvelope(
    val eventId: String,
    val sequence: Long,
    val type: String,
    val typeVersion: String,
    val observedUtcMs: Long,
    val monotonicMs: Long?,
    val logicalMs: Long,
    val runId: String,
    val epochId: String,
    val installationId: String,
    val payload: JsonObject,
    val queueId: String? = null,
    val queueRevision: Long? = null,
    val encounterId: String? = null,
    val trackId: String? = null,
    val entryId: String? = null,
    val cause: String? = null,
) {
    fun toJson(): JsonObject = CanonicalJson.obj(
        "event_id" to CanonicalJson.str(eventId),
        "sequence" to CanonicalJson.num(sequence),
        "type" to CanonicalJson.str(type),
        "type_version" to CanonicalJson.str(typeVersion),
        "observed_utc_ms" to CanonicalJson.num(observedUtcMs),
        "monotonic_ms" to monotonicMs?.let { CanonicalJson.num(it) },
        "logical_ms" to CanonicalJson.num(logicalMs),
        "run_id" to CanonicalJson.str(runId),
        "epoch_id" to CanonicalJson.str(epochId),
        "installation_id" to CanonicalJson.str(installationId),
        "queue_id" to queueId?.let { CanonicalJson.str(it) },
        "queue_revision" to queueRevision?.let { CanonicalJson.num(it) },
        "encounter_id" to encounterId?.let { CanonicalJson.str(it) },
        "track_id" to trackId?.let { CanonicalJson.str(it) },
        "entry_id" to entryId?.let { CanonicalJson.str(it) },
        "cause" to cause?.let { CanonicalJson.str(it) },
        "payload" to payload,
    )

    companion object {
        const val OBSERVATION = "observation"
        const val OBSERVATION_VERSION: String = Versions.EVENT

        fun fromJson(o: JsonObject): EventEnvelope {
            val r = JsonReader(o)
            return EventEnvelope(
                eventId = r.str("event_id"),
                sequence = r.long("sequence"),
                type = r.str("type"),
                typeVersion = r.str("type_version"),
                observedUtcMs = r.long("observed_utc_ms"),
                monotonicMs = r.longOrNull("monotonic_ms"),
                logicalMs = r.long("logical_ms"),
                runId = r.str("run_id"),
                epochId = r.str("epoch_id"),
                installationId = r.str("installation_id"),
                payload = r.obj("payload"),
                queueId = r.strOrNull("queue_id"),
                queueRevision = r.longOrNull("queue_revision"),
                encounterId = r.strOrNull("encounter_id"),
                trackId = r.strOrNull("track_id"),
                entryId = r.strOrNull("entry_id"),
                cause = r.strOrNull("cause"),
            )
        }
    }
}
