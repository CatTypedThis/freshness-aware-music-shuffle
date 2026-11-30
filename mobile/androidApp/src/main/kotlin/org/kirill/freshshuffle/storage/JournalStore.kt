package org.kirill.freshshuffle.storage

import android.content.ContentValues
import android.database.sqlite.SQLiteDatabase
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.evidence.EventEnvelope
import org.kirill.freshshuffle.evidence.Sha256
import org.kirill.freshshuffle.history.HistoryState
import org.kirill.freshshuffle.history.QueueEntry
import org.kirill.freshshuffle.ports.AttachmentContent
import org.kirill.freshshuffle.ports.AttachmentReference
import org.kirill.freshshuffle.ports.CommitBatch
import org.kirill.freshshuffle.ports.CommitResult
import org.kirill.freshshuffle.ports.ConsistentSnapshot
import org.kirill.freshshuffle.ports.QueueSnapshot
import org.kirill.freshshuffle.ports.Store
import java.util.UUID

/**
 * The ordered journal and its derived projections (mobile-store/1).
 *
 * A commit publishes events, the derived history state, the active queue and
 * attachment references in one transaction, only when the stored revision still
 * equals the expected one. Stale work is refused without partial publication.
 * Store success is required before a queue reaches the player.
 */
class JournalStore(
    private val database: AppDatabase,
    val attachments: SnapshotStore,
    private val io: CoroutineDispatcher = Dispatchers.IO,
) : Store {

    data class ActiveQueue(val snapshot: QueueSnapshot, val positionMs: Long)

    data class Loaded(
        val revision: Long,
        val history: HistoryState?,
        val queue: ActiveQueue?,
        val lastSequence: Long,
        val epochId: String?,
        val installationId: String?,
    )

    /** Records a new usage-data epoch. A fresh Android store needs no other migration. */
    suspend fun initializeEpoch(installationId: String, epochId: String): Boolean = withContext(io) {
        val db = database.writableDatabase
        db.beginTransactionNonExclusive()
        try {
            if (metadata(db).epochId != null) return@withContext false // never merges or replaces an epoch silently
            val values = ContentValues().apply {
                put("epoch_id", epochId)
                put("installation_id", installationId)
                put("started_utc_ms", System.currentTimeMillis())
                put("listening_version", org.kirill.freshshuffle.model.Versions.LISTENING)
            }
            db.insertOrThrow("epochs", null, values)
            putMeta(db, "epoch_id", epochId)
            putMeta(db, "installation_id", installationId)
            db.setTransactionSuccessful()
            true
        } catch (e: Exception) {
            false
        } finally {
            db.endTransaction()
        }
    }

    suspend fun load(): Loaded = withContext(io) {
        val db = database.readableDatabase
        db.beginTransactionNonExclusive()
        try {
            val meta = metadata(db)
            val history = db.rawQuery("SELECT state_json FROM history_state WHERE id = 1", null).use { c ->
                if (c.moveToFirst()) HistoryState.fromJson(CanonicalJson.parseObject(c.getString(0))) else null
            }
            Loaded(meta.revision, history, loadQueue(db), lastSequence(db), meta.epochId, meta.installationId)
        } finally {
            db.endTransaction()
        }
    }

    /** The journal as it is stored, oldest first. */
    suspend fun events(): List<EventEnvelope> = withContext(io) {
        val db = database.readableDatabase
        db.rawQuery(
            "SELECT event_id, sequence, type, type_version, observed_utc_ms, monotonic_ms, logical_ms, run_id, epoch_id, " +
                "installation_id, queue_id, queue_revision, encounter_id, track_id, entry_id, cause, payload FROM event_envelopes ORDER BY sequence",
            null,
        ).use { c -> readEnvelopes(c) }
    }

    override suspend fun commit(expectedRevision: Long, batch: CommitBatch): CommitResult = withContext(io) {
        val db = database.writableDatabase
        db.beginTransactionNonExclusive()
        try {
            val current = metadata(db).revision
            if (current != expectedRevision) return@withContext CommitResult.Stale(expectedRevision, current)
            for (envelope in batch.events) {
                // Sequences only move forward. A failed write leaves a detectable gap, never a rewrite.
                if (envelope.sequence <= lastSequence(db)) throw IllegalStateException("event ${envelope.eventId} repeats an earlier sequence")
                sequence = envelope.sequence
                val payload = CanonicalJson.write(envelope.payload)
                val values = ContentValues().apply {
                    put("sequence", envelope.sequence)
                    put("event_id", envelope.eventId)
                    put("type", envelope.type)
                    put("type_version", envelope.typeVersion)
                    put("observed_utc_ms", envelope.observedUtcMs)
                    envelope.monotonicMs?.let { put("monotonic_ms", it) }
                    put("logical_ms", envelope.logicalMs)
                    put("run_id", envelope.runId)
                    put("epoch_id", envelope.epochId)
                    put("installation_id", envelope.installationId)
                    envelope.queueId?.let { put("queue_id", it) }
                    envelope.queueRevision?.let { put("queue_revision", it) }
                    envelope.encounterId?.let { put("encounter_id", it) }
                    envelope.trackId?.let { put("track_id", it) }
                    envelope.entryId?.let { put("entry_id", it) }
                    envelope.cause?.let { put("cause", it) }
                    put("payload", payload)
                    put("payload_sha256", Sha256.hexUtf8(payload))
                }
                db.insertOrThrow("event_envelopes", null, values)
            }
            batch.historyJson?.let { history ->
                val json = CanonicalJson.write(history)
                val values = ContentValues().apply {
                    put("id", 1)
                    put("revision", expectedRevision + 1)
                    put("state_json", json)
                    put("state_sha256", Sha256.hexUtf8(json))
                }
                db.insertWithOnConflict("history_state", null, values, SQLiteDatabase.CONFLICT_REPLACE)
            }
            batch.queue?.let { saveQueue(db, it) }
            for (reference in batch.attachments) {
                val bytes = attachments.read(reference) ?: throw IllegalStateException("attachment ${reference.attachmentId} is missing or fails its checksum")
                val existing = db.rawQuery("SELECT sha256, bytes FROM attachments WHERE attachment_id = ?", arrayOf(reference.attachmentId)).use { c ->
                    if (c.moveToFirst()) c.getString(0) to c.getLong(1) else null
                }
                if (existing == null) {
                    val values = ContentValues().apply {
                        put("attachment_id", reference.attachmentId)
                        put("kind", reference.kind)
                        put("sha256", reference.sha256)
                        put("bytes", reference.bytes)
                        put("path", attachments.directory().name + "/" + reference.sha256 + ".json")
                        put("refcount", 1)
                    }
                    db.insertOrThrow("attachments", null, values)
                } else if (existing.first != reference.sha256 || existing.second != reference.bytes) {
                    throw IllegalStateException("attachment ${reference.attachmentId} already names other bytes")
                } else {
                    db.execSQL("UPDATE attachments SET refcount = refcount + 1 WHERE attachment_id = ?", arrayOf(reference.attachmentId))
                }
            }
            putMeta(db, "revision", (expectedRevision + 1).toString())
            db.setTransactionSuccessful()
            CommitResult.Committed(expectedRevision + 1)
        } catch (e: Exception) {
            CommitResult.Failed(e.message ?: e.javaClass.simpleName)
        } finally {
            db.endTransaction()
        }
    }

    override suspend fun snapshotForExport(): ConsistentSnapshot = withContext(io) {
        val db = database.readableDatabase
        db.beginTransactionNonExclusive()
        try {
            val revision = metadata(db).revision
            val events = db.rawQuery(
                "SELECT event_id, sequence, type, type_version, observed_utc_ms, monotonic_ms, logical_ms, run_id, epoch_id, " +
                    "installation_id, queue_id, queue_revision, encounter_id, track_id, entry_id, cause, payload FROM event_envelopes ORDER BY sequence",
                null,
            ).use { c -> readEnvelopes(c) }
            val history = db.rawQuery("SELECT state_json FROM history_state WHERE id = 1", null).use { c ->
                if (c.moveToFirst()) CanonicalJson.parseObject(c.getString(0)) else JsonObject(emptyMap())
            }
            val references = db.rawQuery("SELECT attachment_id, kind, sha256, bytes FROM attachments ORDER BY sha256", null).use { c ->
                val out = ArrayList<AttachmentReference>()
                while (c.moveToNext()) out += AttachmentReference(c.getString(0), c.getString(1), c.getString(2), c.getLong(3))
                out
            }
            val content = attachments.readAll(references) ?: throw IllegalStateException("a referenced attachment is missing or fails its checksum")
            ConsistentSnapshot(revision, events, history, loadQueue(db)?.snapshot, content)
        } finally {
            db.endTransaction()
        }
    }

    /**
     * Records a recording failure. It is attempted even when the journal itself
     * cannot be written; the result says whether it could be.
     */
    suspend fun recordGap(kind: String, detail: String, utcMs: Long): Boolean = withContext(io) {
        try {
            val db = database.writableDatabase
            val values = ContentValues().apply {
                put("gap_id", UUID.randomUUID().toString())
                put("recorded_utc_ms", utcMs)
                put("kind", kind)
                put("detail", detail)
            }
            db.insertOrThrow("health_gaps", null, values)
            true
        } catch (e: Exception) {
            false
        }
    }

    /** Removes temporary leftovers and files no committed row references. */
    suspend fun recoverAttachments(): List<String> = withContext(io) {
        val db = database.readableDatabase
        val referenced = db.rawQuery("SELECT DISTINCT sha256 FROM attachments", null).use { c ->
            val out = HashSet<String>()
            while (c.moveToNext()) out += c.getString(0)
            out
        }
        attachments.sweepOrphans(referenced)
    }

    private fun loadQueue(db: SQLiteDatabase): ActiveQueue? {
        val row = db.rawQuery("SELECT queue_id, pool_id, method, unit_id, generation_digest, position, position_ms, revision, algorithm_config FROM active_queue WHERE id = 1", null).use { c ->
            if (!c.moveToFirst()) return null
            ActiveQueue(
                QueueSnapshot(
                    c.getString(0), org.kirill.freshshuffle.model.PoolId(c.getString(1)), c.getString(2), c.getString(3), c.getString(4),
                    emptyList(), c.getInt(5), c.getLong(7), CanonicalJson.parseObject(c.getString(8)),
                ),
                c.getLong(6),
            )
        }
        val entries = db.rawQuery("SELECT entry_id, track_id, explicit FROM queue_entries WHERE queue_id = ? ORDER BY position", arrayOf(row.snapshot.queueId)).use { c ->
            val out = ArrayList<QueueEntry>()
            while (c.moveToNext()) out += QueueEntry(org.kirill.freshshuffle.model.QueueEntryId(c.getString(0)), org.kirill.freshshuffle.model.TrackId(c.getString(1)), c.getInt(2) != 0)
            out
        }
        return ActiveQueue(row.snapshot.copy(entries = entries), row.positionMs)
    }

    private fun saveQueue(db: SQLiteDatabase, queue: QueueSnapshot) {
        val values = ContentValues().apply {
            put("id", 1)
            put("queue_id", queue.queueId)
            put("pool_id", queue.poolId.value)
            put("method", queue.method)
            put("unit_id", queue.unitId)
            put("generation_digest", queue.generationDigest)
            put("position", queue.position)
            put("position_ms", 0L)
            put("revision", queue.revision)
            put("algorithm_config", CanonicalJson.write(queue.algorithmConfig))
        }
        db.insertWithOnConflict("active_queue", null, values, SQLiteDatabase.CONFLICT_REPLACE)
        db.delete("queue_entries", null, null)
        for ((index, entry) in queue.entries.withIndex()) {
            val entryValues = ContentValues().apply {
                put("queue_id", queue.queueId)
                put("position", index)
                put("entry_id", entry.entryId.value)
                put("track_id", entry.trackId.value)
                put("explicit", if (entry.explicit) 1 else 0)
            }
            db.insertOrThrow("queue_entries", null, entryValues)
        }
    }

    private data class Meta(val revision: Long, val epochId: String?, val installationId: String?)

    private fun metadata(db: SQLiteDatabase): Meta {
        val values = HashMap<String, String>()
        db.rawQuery("SELECT key, value FROM metadata", null).use { c ->
            while (c.moveToNext()) values[c.getString(0)] = c.getString(1)
        }
        return Meta(values["revision"]?.toLongOrNull() ?: 0L, values["epoch_id"], values["installation_id"])
    }

    private fun putMeta(db: SQLiteDatabase, key: String, value: String) {
        val values = ContentValues().apply {
            put("key", key)
            put("value", value)
        }
        db.insertWithOnConflict("metadata", null, values, SQLiteDatabase.CONFLICT_REPLACE)
    }

    private fun lastSequence(db: SQLiteDatabase): Long =
        db.rawQuery("SELECT COALESCE(MAX(sequence), 0) FROM event_envelopes", null).use { c -> if (c.moveToFirst()) c.getLong(0) else 0L }

    private fun readEnvelopes(c: android.database.Cursor): List<EventEnvelope> {
        val out = ArrayList<EventEnvelope>()
        while (c.moveToNext()) {
            fun text(column: Int): String? = if (c.isNull(column)) null else c.getString(column)
            fun number(column: Int): JsonElement? = if (c.isNull(column)) null else CanonicalJson.num(c.getLong(column))
            out += EventEnvelope.fromJson(
                CanonicalJson.obj(
                    "event_id" to CanonicalJson.str(c.getString(0)),
                    "sequence" to CanonicalJson.num(c.getLong(1)),
                    "type" to CanonicalJson.str(c.getString(2)),
                    "type_version" to CanonicalJson.str(c.getString(3)),
                    "observed_utc_ms" to CanonicalJson.num(c.getLong(4)),
                    "monotonic_ms" to number(5),
                    "logical_ms" to CanonicalJson.num(c.getLong(6)),
                    "run_id" to CanonicalJson.str(c.getString(7)),
                    "epoch_id" to CanonicalJson.str(c.getString(8)),
                    "installation_id" to CanonicalJson.str(c.getString(9)),
                    "queue_id" to text(10)?.let { CanonicalJson.str(it) },
                    "queue_revision" to number(11),
                    "encounter_id" to text(12)?.let { CanonicalJson.str(it) },
                    "track_id" to text(13)?.let { CanonicalJson.str(it) },
                    "entry_id" to text(14)?.let { CanonicalJson.str(it) },
                    "cause" to text(15)?.let { CanonicalJson.str(it) },
                    "payload" to CanonicalJson.parse(c.getString(16)),
                ),
            )
        }
        return out
    }
}
