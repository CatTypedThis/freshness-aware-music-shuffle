package org.kirill.freshshuffle.catalog

import android.content.ContentResolver
import android.content.ContentUris
import android.content.ContentValues
import android.database.sqlite.SQLiteDatabase
import android.net.Uri
import android.provider.MediaStore
import androidx.media3.datasource.DataSource
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonObject
import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.model.TrackId
import org.kirill.freshshuffle.ports.Catalog
import org.kirill.freshshuffle.ports.CatalogTrack
import org.kirill.freshshuffle.ports.ScanBatch
import org.kirill.freshshuffle.ports.ScanState
import org.kirill.freshshuffle.storage.AppDatabase
import java.io.IOException
import java.util.UUID

/**
 * Read-only MediaStore enumeration with stable identities.
 *
 * A playable locator (a content URI) and the track's identity are separate.
 * The first sighting of a locator assigns a random TrackId; every later
 * sighting of that locator keeps it. When a locator disappears, an unchanged
 * byte copy (whole-file SHA-256) or, failing that, the same audio payload
 * (audio-payload/1) relinks exactly one missing identity. A rescan therefore
 * keeps history, and one missing file becomes a controlled "unavailable".
 *
 * Files are never written. Nothing here asks for more than read-only audio
 * access, and nothing runs on the audio or UI thread.
 */
class MediaCatalog(
    private val resolver: ContentResolver,
    private val database: AppDatabase,
    private val dataSources: DataSource.Factory,
    private val io: CoroutineDispatcher = Dispatchers.IO,
    private val utcMillis: () -> Long = System::currentTimeMillis,
) : Catalog {

    private data class LocatorRow(val trackId: String, val available: Boolean)

    override fun scan(): Flow<ScanBatch> = flow {
        val scanId = UUID.randomUUID().toString()
        val db = database.writableDatabase
        db.insertOrThrow(
            "scans", null,
            ContentValues().apply {
                put("scan_id", scanId)
                put("source", SOURCE)
                put("state", ScanState.PARTIAL.wire)
                put("started_utc_ms", utcMillis())
            },
        )
        val tracks = ArrayList<CatalogTrack>()
        val notes = ArrayList<String>()
        try {
            val collection: Uri = MediaStore.Audio.Media.EXTERNAL_CONTENT_URI
            resolver.query(collection, PROJECTION, null, null, null)?.use { c ->
                val id = c.getColumnIndexOrThrow(MediaStore.MediaColumns._ID)
                val title = c.getColumnIndexOrThrow(MediaStore.MediaColumns.TITLE)
                val artist = c.getColumnIndexOrThrow(MediaStore.Audio.AudioColumns.ARTIST)
                val album = c.getColumnIndexOrThrow(MediaStore.Audio.AudioColumns.ALBUM)
                val duration = c.getColumnIndexOrThrow(MediaStore.MediaColumns.DURATION)
                val mime = c.getColumnIndexOrThrow(MediaStore.MediaColumns.MIME_TYPE)
                while (c.moveToNext()) {
                    currentCoroutineContext().ensureActive() // cancellable
                    val locator = ContentUris.withAppendedId(collection, c.getLong(id)).toString()
                    val durationMs = c.getLong(duration)
                    if (durationMs <= 0) continue // not playable audio
                    val resolved = resolve(
                        db, scanId, Uri.parse(locator), c.getString(title), c.getString(artist), c.getString(album),
                        durationMs / 1000.0, c.getString(mime), notes,
                    )
                    if (resolved != null) tracks += resolved
                }
            } ?: throw IOException("the audio collection could not be queried")
            // Only now, after every row was visited, may unseen locators be marked unavailable.
            db.execSQL("UPDATE locators SET available = 0 WHERE last_seen_scan <> ?", arrayOf(scanId))
            db.execSQL("UPDATE scans SET state = ?, finished_utc_ms = ?, track_count = ? WHERE scan_id = ?", arrayOf(ScanState.COMPLETE.wire, utcMillis(), tracks.size, scanId))
            emit(ScanBatch(scanId, SOURCE, ScanState.COMPLETE, tracks, failure = notes.takeIf { it.isNotEmpty() }?.joinToString("; "))
        } catch (e: CancellationException) {
            db.execSQL("UPDATE scans SET state = ? WHERE scan_id = ?", arrayOf(ScanState.PARTIAL.wire, scanId))
            throw e
        } catch (e: Exception) {
            // Identities are kept; nothing is marked unavailable by a failed scan.
            db.execSQL("UPDATE scans SET state = ?, finished_utc_ms = ? WHERE scan_id = ?", arrayOf(ScanState.FAILED.wire, utcMillis(), scanId))
            emit(ScanBatch(scanId, SOURCE, ScanState.FAILED, emptyList(), failure = e.javaClass.simpleName))
        }
    }.flowOn(io)

    override suspend fun lastScanJson(): JsonObject? = withContext(io) {
        val db = database.readableDatabase
        val tracks = ArrayList<JsonObject>()
        db.rawQuery(
            "SELECT t.track_id, t.title, t.artist, t.album, t.duration_seconds, " +
                "(SELECT COUNT(*) FROM locators l WHERE l.track_id = t.track_id AND l.available = 1) FROM tracks t ORDER BY t.track_id",
            null,
        ).use { c ->
            while (c.moveToNext()) {
                tracks += CanonicalJson.obj(
                    "track_id" to CanonicalJson.str(c.getString(0)),
                    "title" to CanonicalJson.str(c.getString(1)),
                    "artist" to CanonicalJson.str(c.getString(2)),
                    "album" to CanonicalJson.str(c.getString(3)),
                    "duration_seconds" to CanonicalJson.num(c.getDouble(4)),
                    "available" to CanonicalJson.num(c.getInt(5) > 0),
                )
            }
        }
        val scan = db.rawQuery("SELECT scan_id, state FROM scans ORDER BY started_utc_ms DESC LIMIT 1", null).use { c ->
            if (c.moveToFirst()) c.getString(0) to c.getString(1) else return@withContext null
        }
        CanonicalJson.obj(
            "scan_id" to CanonicalJson.str(scan.first),
            "state" to CanonicalJson.str(scan.second),
            "tracks" to CanonicalJson.arr(tracks),
        )
    }

    /** Every track with a readable locator right now. */
    suspend fun availableTracks(): List<CatalogTrack> = withContext(io) {
        val db = database.readableDatabase
        db.rawQuery(
            "SELECT l.locator, t.track_id, t.title, t.artist, t.album, t.duration_seconds FROM locators l " +
                "JOIN tracks t ON t.track_id = l.track_id WHERE l.available = 1 ORDER BY t.track_id",
            null,
        ).use { c ->
            val out = ArrayList<CatalogTrack>()
            while (c.moveToNext()) {
                out += CatalogTrack(
                    TrackId(c.getString(1)), c.getString(2), c.getString(3), c.getString(4), c.getDouble(5), c.getString(0),
                )
            }
            out
        }
    }

    /** Resolves one locator to its identity inside a transaction of its own. */
    private fun resolve(
        db: SQLiteDatabase,
        scanId: String,
        uri: Uri,
        title: String?,
        artist: String?,
        album: String?,
        durationSeconds: Double,
        mime: String?,
        notes: MutableList<String>,
    ): CatalogTrack? {
        val locator = uri.toString()
        db.beginTransactionNonExclusive()
        try {
            val existing = locatorRow(db, locator)
            if (existing != null) {
                // A known locator keeps its identity. A file that is gone or can no longer be
                // read becomes unavailable; its identity, history and queues stay.
                val readable = canRead(uri)
                if (readable) {
                    db.execSQL("UPDATE locators SET available = 1, last_seen_scan = ? WHERE locator = ?", arrayOf(scanId, locator))
                } else {
                    db.execSQL("UPDATE locators SET available = 0 WHERE locator = ?", arrayOf(locator))
                }
                db.setTransactionSuccessful()
                return if (readable) trackFor(db, existing.trackId, locator) else null
            }
            var fileSha: String? = null
            var payload: String? = null
            try {
                fileSha = PayloadFingerprint.fileSha256(dataSources.createDataSource(), uri)
                if (mime == "audio/mpeg") payload = PayloadFingerprint.mp3(dataSources.createDataSource(), uri)
            } catch (e: Exception) {
                notes += "fingerprint failed (${e.javaClass.simpleName}) for one new file"
            }
            // Relink only to exactly one missing identity: an ambiguous match is
            // reported, and a fingerprint failure never becomes a metadata match.
            var relink = fileSha?.let { singleMissing(db, "file_sha256", it) }
            if (relink == null && payload != null) relink = singleMissing(db, "payload_fingerprint", payload)
            val trackId = relink ?: UUID.randomUUID().toString()
            if (relink == null) {
                db.insertOrThrow(
                    "tracks", null,
                    ContentValues().apply {
                        put("track_id", trackId)
                        put("title", title?.takeIf { it.isNotBlank() } ?: "Unknown title")
                        put("artist", artist?.takeIf { it.isNotBlank() } ?: "Unknown artist")
                        put("album", album?.takeIf { it.isNotBlank() } ?: "Unknown album")
                        put("duration_seconds", durationSeconds)
                        put("preference", "neutral")
                    },
                )
            }
            db.insertOrThrow(
                "locators", null,
                ContentValues().apply {
                    put("locator", locator)
                    put("track_id", trackId)
                    put("available", 1)
                    put("file_sha256", fileSha)
                    put("payload_fingerprint", payload)
                    put("last_seen_scan", scanId)
                },
            )
            db.setTransactionSuccessful()
            return trackFor(db, trackId, locator)
        } finally {
            db.endTransaction()
        }
    }

    /** Whether the locator's bytes can be opened read-only right now. */
    private fun canRead(uri: Uri): Boolean = try {
        resolver.openAssetFileDescriptor(uri, "r")?.use { true } ?: false
    } catch (e: Exception) {
        false
    }

    private fun singleMissing(db: SQLiteDatabase, column: String, value: String): String? {
        require(column == "file_sha256" || column == "payload_fingerprint")
        val ids = ArrayList<String>()
        db.rawQuery("SELECT track_id FROM locators WHERE available = 0 AND $column = ?", arrayOf(value)).use { c ->
            while (c.moveToNext()) ids += c.getString(0)
        }
        return ids.distinct().singleOrNull()
    }

    private fun locatorRow(db: SQLiteDatabase, locator: String): LocatorRow? =
        db.rawQuery("SELECT track_id, available FROM locators WHERE locator = ?", arrayOf(locator)).use { c ->
            if (c.moveToFirst()) LocatorRow(c.getString(0), c.getInt(1) != 0) else null
        }

    private fun trackFor(db: SQLiteDatabase, trackId: String, locator: String): CatalogTrack? =
        db.rawQuery("SELECT title, artist, album, duration_seconds FROM tracks WHERE track_id = ?", arrayOf(trackId)).use { c ->
            if (c.moveToFirst()) CatalogTrack(TrackId(trackId), c.getString(0), c.getString(1), c.getString(2), c.getDouble(3), locator) else null
        }

    companion object {
        const val SOURCE = "mediastore-audio"
        private val PROJECTION = arrayOf(
            MediaStore.MediaColumns._ID, MediaStore.MediaColumns.TITLE, MediaStore.Audio.AudioColumns.ARTIST,
            MediaStore.Audio.AudioColumns.ALBUM, MediaStore.MediaColumns.DURATION, MediaStore.MediaColumns.MIME_TYPE,
        )
    }
}
