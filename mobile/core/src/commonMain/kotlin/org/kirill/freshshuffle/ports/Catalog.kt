package org.kirill.freshshuffle.ports

import kotlinx.coroutines.flow.Flow
import kotlinx.serialization.json.JsonObject
import org.kirill.freshshuffle.model.TrackId

/*
 * The catalog port. Music files are read-only. A track's identity is an
 * assigned id; the locator that plays it is platform-owned and opaque here.
 */

/** A playable file as the catalog sees it. */
data class CatalogTrack(
    val trackId: TrackId,
    val title: String,
    val artist: String,
    val album: String,
    val durationSeconds: Double,
    /** Opaque to the core: a content URI, a document URI or a file handle, never an id. */
    val locator: String,
)

enum class ScanState(val wire: String) {
    /** Every readable item of the source was visited. Only now may unseen locators be marked unavailable. */
    COMPLETE("complete"),

    /** Stopped partway; identities are kept and nothing is marked unavailable. */
    PARTIAL("partial"),

    FAILED("failed"),
}

/** A published batch of one scan. */
data class ScanBatch(
    val scanId: String,
    val source: String,
    val state: ScanState,
    val tracks: List<CatalogTrack>,
    /** Set when the scan failed; sanitized, with no ordinary path. */
    val failure: String? = null,
)

interface Catalog {
    /** Scans read-only and cancellably, off the audio and UI threads, and publishes complete batches in order. */
    fun scan(): Flow<ScanBatch>

    /** The stored metadata snapshot of a scan, for export, or null when there is none. */
    suspend fun lastScanJson(): JsonObject?
}
