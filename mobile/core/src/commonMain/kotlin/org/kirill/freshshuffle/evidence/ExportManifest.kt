package org.kirill.freshshuffle.evidence

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import org.kirill.freshshuffle.model.ContractException
import org.kirill.freshshuffle.model.Versions

/*
 * mobile-evidence/1: the manifest of an evidence export.
 *
 * An export is a consistent ZIP. The manifest names the installation and
 * epoch, the source/algorithm/config identities, the covered sequence ranges
 * and the replay capability of each range, and the SHA-256 and byte length of
 * every component. A range whose queue detail was compacted reports
 * history_only; it never claims a successful full replay.
 */

/** What an independent verifier can rebuild for one sequence range. */
enum class ReplayCapability(val wire: String) {
    /** Queue order from the draws and archived inputs, plus listening and progress from the observations. */
    FULL_QUEUE("full_queue"),

    /** Listening and progress from retained facts; exact queue replay is unavailable. */
    HISTORY_ONLY("history_only");

    companion object {
        fun fromWire(wire: String): ReplayCapability =
            entries.firstOrNull { it.wire == wire } ?: throw ContractException("unknown replay capability $wire")
    }
}

/** One file of the package, addressed by its path inside the ZIP. */
data class ExportComponent(val path: String, val sha256: String, val bytes: Long) {
    fun toJson(): JsonObject = CanonicalJson.obj(
        "path" to CanonicalJson.str(path),
        "sha256" to CanonicalJson.str(sha256),
        "bytes" to CanonicalJson.num(bytes),
    )

    companion object {
        fun fromJson(o: JsonObject): ExportComponent {
            val r = JsonReader(o)
            return ExportComponent(r.str("path"), r.str("sha256"), r.long("bytes"))
        }
    }
}

/** Journal events of one epoch between two sequence numbers, inclusive. */
data class SequenceRange(
    val firstSequence: Long,
    val lastSequence: Long,
    val capability: ReplayCapability,
    /** Generation units whose full inputs and tapes are retained in this range. */
    val queueUnitIds: List<String> = emptyList(),
) {
    fun toJson(): JsonObject = CanonicalJson.obj(
        "first_sequence" to CanonicalJson.num(firstSequence),
        "last_sequence" to CanonicalJson.num(lastSequence),
        "replay_capability" to CanonicalJson.str(capability.wire),
        "queue_unit_ids" to CanonicalJson.arr(queueUnitIds.map { CanonicalJson.str(it) }),
    )

    companion object {
        fun fromJson(o: JsonObject): SequenceRange {
            val r = JsonReader(o)
            val units = if (r.has("queue_unit_ids")) textList(r.arr("queue_unit_ids")) else emptyList()
            return SequenceRange(r.long("first_sequence"), r.long("last_sequence"), ReplayCapability.fromWire(r.str("replay_capability")), units)
        }
    }
}

/** A stretch of sequence numbers that was not recorded, with why. */
data class KnownGap(val afterSequence: Long, val beforeSequence: Long, val reason: String) {
    fun toJson(): JsonObject = CanonicalJson.obj(
        "after_sequence" to CanonicalJson.num(afterSequence),
        "before_sequence" to CanonicalJson.num(beforeSequence),
        "reason" to CanonicalJson.str(reason),
    )

    companion object {
        fun fromJson(o: JsonObject): KnownGap {
            val r = JsonReader(o)
            return KnownGap(r.long("after_sequence"), r.long("before_sequence"), r.str("reason"))
        }
    }
}

class ExportManifest(
    val installationId: String,
    val epochId: String,
    val exportedUtcMs: Long,
    val sourceSha256: String,
    val buildIdentity: String,
    val implementation: JsonObject,
    val algorithmConfig: JsonObject,
    val components: List<ExportComponent>,
    val sequenceRanges: List<SequenceRange>,
    val knownGaps: List<KnownGap> = emptyList(),
    /** Entries are compacted bundles; empty until retention removes queue detail. */
    val compactionLedger: List<JsonObject> = emptyList(),
    val formatVersion: String = Versions.EVIDENCE_PACKAGE,
    val eventVersion: String = Versions.EVENT,
    val listeningVersion: String = Versions.LISTENING,
    val algorithmVersion: String = Versions.ALGORITHM,
    val numericPolicy: String = Versions.NUMERIC_POLICY,
    val drawsVersion: String = Versions.DRAWS,
) {
    /** No export ever establishes algorithm quality. */
    val algorithmQuality: String = "not_established"

    /** The manifest file inside the package. */
    val path: String get() = MANIFEST_PATH

    fun toJson(): JsonObject = CanonicalJson.obj(
        "format_version" to CanonicalJson.str(formatVersion),
        "installation_id" to CanonicalJson.str(installationId),
        "epoch_id" to CanonicalJson.str(epochId),
        "exported_utc_ms" to CanonicalJson.num(exportedUtcMs),
        "source_sha256" to CanonicalJson.str(sourceSha256),
        "build_identity" to CanonicalJson.str(buildIdentity),
        "implementation" to implementation,
        "algorithm_config" to algorithmConfig,
        "event_version" to CanonicalJson.str(eventVersion),
        "listening_version" to CanonicalJson.str(listeningVersion),
        "algorithm_version" to CanonicalJson.str(algorithmVersion),
        "numeric_policy" to CanonicalJson.str(numericPolicy),
        "draws_version" to CanonicalJson.str(drawsVersion),
        "algorithm_quality" to CanonicalJson.str(algorithmQuality),
        "components" to CanonicalJson.arr(components.map { it.toJson() }),
        "sequence_ranges" to CanonicalJson.arr(sequenceRanges.map { it.toJson() }),
        "known_gaps" to CanonicalJson.arr(knownGaps.map { it.toJson() }),
        "compaction_ledger" to CanonicalJson.arr(compactionLedger),
    )

    companion object {
        const val MANIFEST_PATH = "manifest.json"

        /**
         * Reads a manifest. An unknown required format or contract version is
         * unsupported: it is reported, never treated as a pass or skipped.
         */
        fun fromJson(o: JsonObject): ExportManifest {
            val r = JsonReader(o)
            val format = r.str("format_version")
            val supported = mapOf(
                "format_version" to (format to Versions.EVIDENCE_PACKAGE),
                "event_version" to (r.str("event_version") to Versions.EVENT),
                "listening_version" to (r.str("listening_version") to Versions.LISTENING),
                "algorithm_version" to (r.str("algorithm_version") to Versions.ALGORITHM),
                "numeric_policy" to (r.str("numeric_policy") to Versions.NUMERIC_POLICY),
                "draws_version" to (r.str("draws_version") to Versions.DRAWS),
            )
            for ((name, pair) in supported) {
                if (pair.first != pair.second) throw ContractException("unsupported $name ${pair.first}; this build reads ${pair.second}")
            }
            return ExportManifest(
                installationId = r.str("installation_id"),
                epochId = r.str("epoch_id"),
                exportedUtcMs = r.long("exported_utc_ms"),
                sourceSha256 = r.str("source_sha256"),
                buildIdentity = r.str("build_identity"),
                implementation = r.obj("implementation"),
                algorithmConfig = r.obj("algorithm_config"),
                components = r.arr("components").map { ExportComponent.fromJson(it as JsonObject) },
                sequenceRanges = r.arr("sequence_ranges").map { SequenceRange.fromJson(it as JsonObject) },
                knownGaps = r.arr("known_gaps").map { KnownGap.fromJson(it as JsonObject) },
                compactionLedger = (r.arr("compaction_ledger") as JsonArray).map { it as JsonObject },
                formatVersion = format,
            )
        }
    }
}
