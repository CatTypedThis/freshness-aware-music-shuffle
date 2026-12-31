package org.kirill.freshshuffle.transfer

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonObject
import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.evidence.ExportComponent
import org.kirill.freshshuffle.evidence.EventEnvelope
import org.kirill.freshshuffle.evidence.ExportManifest
import org.kirill.freshshuffle.evidence.JsonReader
import org.kirill.freshshuffle.evidence.KnownGap
import org.kirill.freshshuffle.evidence.ReplayCapability
import org.kirill.freshshuffle.evidence.SequenceRange
import org.kirill.freshshuffle.evidence.Sha256
import org.kirill.freshshuffle.history.HistoryState
import org.kirill.freshshuffle.model.Versions
import org.kirill.freshshuffle.playback.PlaybackCoordinator
import org.kirill.freshshuffle.shuffle.GeneratorConfig
import org.kirill.freshshuffle.shuffle.ImplementationIdentity
import org.kirill.freshshuffle.storage.JournalStore
import java.io.BufferedOutputStream
import java.io.OutputStream
import java.util.TreeMap
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/**
 * mobile-evidence/1: a consistent ZIP built from one snapshot of the journal.
 *
 * The package carries ids, events, queue inputs, draws and results, and
 * sanitized catalog metadata. It never carries audio, credentials or an
 * ordinary file path. Every component is checksummed in the manifest, and a
 * range whose queue detail is missing is reported history_only, never as a
 * full replay.
 */
class EvidenceExporter(
    private val store: JournalStore,
    private val catalogJson: suspend () -> JsonObject?,
    private val identity: PlaybackCoordinator.RunIdentity,
    private val buildIdentity: String,
) {
    class Result(val manifest: ExportManifest, val packageBytes: Long)

    /** Builds the package from one consistent snapshot and writes it to [output]. */
    suspend fun export(output: OutputStream, unwritten: List<Pair<Long, Long>> = emptyList()): Result = withContext(Dispatchers.IO) {
        val snapshot = store.snapshotForExport()
        val events = snapshot.events
        val components = LinkedHashMap<String, ByteArray>()

        components["events.jsonl"] = (events.joinToString("\n") { CanonicalJson.write(it.toJson()) } + if (events.isEmpty()) "" else "\n").encodeToByteArray()
        val view = if (snapshot.historyJson.containsKey("policy")) HistoryState.fromJson(snapshot.historyJson).view() else JsonObject(emptyMap())
        components["history.json"] = CanonicalJson.write(
            CanonicalJson.obj("listening_version" to CanonicalJson.str(Versions.LISTENING), "view" to view),
        ).encodeToByteArray()
        components["catalog.json"] = CanonicalJson.write(
            catalogJson() ?: CanonicalJson.obj("scan_id" to CanonicalJson.str(""), "state" to CanonicalJson.str("none"), "tracks" to CanonicalJson.arr(emptyList())),
        ).encodeToByteArray()

        val retained = ArrayList<String>()
        for (attachment in snapshot.attachments) {
            if (attachment.reference.kind != PlaybackCoordinator.QUEUE_BUNDLE) continue
            components["queues/${attachment.reference.attachmentId}.json"] = attachment.bytes
            retained += attachment.reference.attachmentId
        }
        val generated = events.filter { it.type == EventEnvelope.OBSERVATION && JsonReader(it.payload).strOrNull("op") == "shuffle" }
            .mapNotNull { JsonReader(it.payload).strOrNull("unit_id") }
        val capability = if (generated.all { it in retained }) ReplayCapability.FULL_QUEUE else ReplayCapability.HISTORY_ONLY

        // A jump in the stored sequences, or a range this run could not write, is a known gap.
        val gaps = TreeMap<Long, KnownGap>()
        for ((before, after) in events.zipWithNext()) {
            if (after.sequence - before.sequence > 1) gaps[before.sequence] = KnownGap(before.sequence, after.sequence, "not recorded")
        }
        for ((first, last) in unwritten) gaps[first - 1] = KnownGap(first - 1, last + 1, "not recorded: a required write failed")

        val manifest = ExportManifest(
            installationId = identity.installationId,
            epochId = identity.epochId,
            exportedUtcMs = System.currentTimeMillis(),
            sourceSha256 = identity.sourceSha256,
            buildIdentity = buildIdentity,
            implementation = ImplementationIdentity(identity.implementationId, identity.sourceSha256).toJson(),
            algorithmConfig = GeneratorConfig().identity,
            components = components.map { (path, bytes) -> ExportComponent(path, Sha256.hex(bytes), bytes.size.toLong()) },
            sequenceRanges = if (events.isEmpty()) emptyList() else listOf(SequenceRange(events.first().sequence, events.last().sequence, capability, retained)),
            knownGaps = gaps.values.toList(),
        )
        val manifestBytes = CanonicalJson.write(manifest.toJson()).encodeToByteArray()

        var total = 0L
        ZipOutputStream(BufferedOutputStream(output)).use { zip ->
            zip.putNextEntry(ZipEntry(ExportManifest.MANIFEST_PATH))
            zip.write(manifestBytes)
            zip.closeEntry()
            total += manifestBytes.size
            for ((path, bytes) in components) {
                zip.putNextEntry(ZipEntry(path))
                zip.write(bytes)
                zip.closeEntry()
                total += bytes.size
            }
        }
        output.flush()
        Result(manifest, total)
    }
}
