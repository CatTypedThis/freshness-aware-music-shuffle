package org.kirill.freshshuffle

import android.content.Context
import android.os.SystemClock
import androidx.annotation.OptIn
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultDataSource
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import org.kirill.freshshuffle.catalog.MediaCatalog
import org.kirill.freshshuffle.model.Versions
import org.kirill.freshshuffle.playback.PlaybackCoordinator
import org.kirill.freshshuffle.ports.Clock
import org.kirill.freshshuffle.shuffle.AlgorithmRegistry
import org.kirill.freshshuffle.storage.AppDatabase
import org.kirill.freshshuffle.storage.JournalStore
import org.kirill.freshshuffle.storage.SnapshotStore
import java.io.File
import java.util.UUID

/**
 * The process-wide wiring of the native adapters behind the core ports.
 *
 * The testbed and personal packages never share a store: each flavor has its
 * own database file, and both keep everything in the app's private directory.
 */
@OptIn(UnstableApi::class)
class TracerRuntime(context: Context, val testbed: Boolean) {
    val database = AppDatabase(context, if (testbed) "freshshuffle-testbed.db" else "freshshuffle.db")
    val attachments = SnapshotStore(File(context.filesDir, "attachments"), File(context.filesDir, "attachments-tmp"))
    val store = JournalStore(database, attachments)
    val catalog = MediaCatalog(context.contentResolver, database, DefaultDataSource.Factory(context))

    val clock: Clock = object : Clock {
        override fun utcMillis(): Long = System.currentTimeMillis()
        override fun monotonicMillis(): Long = SystemClock.elapsedRealtime()
    }

    private val changes = MutableStateFlow(0L)

    /** Increments whenever the recording state may have moved; the UI reads the mirror after it. */
    val changesFlow: StateFlow<Long> = changes.asStateFlow()

    fun markChanged() {
        changes.value = changes.value + 1
    }

    private val newInstallationId = UUID.randomUUID().toString()

    /** Who is recording: the installation, the usage-data epoch, this run, and the implementation's source identity. */
    suspend fun identity(): PlaybackCoordinator.RunIdentity {
        val loaded = store.load()
        return PlaybackCoordinator.RunIdentity(
            installationId = loaded.installationId ?: newInstallationId,
            epochId = loaded.epochId ?: UUID.randomUUID().toString(),
            runId = UUID.randomUUID().toString(),
            sourceSha256 = BuildConfig.CORE_SOURCE_SHA256,
            implementationId = IMPLEMENTATION_ID,
        )
    }

    /** The SQLite library this device actually runs, read from it. */
    suspend fun sqliteVersion(): String = withContext(Dispatchers.IO) {
        database.readableDatabase.rawQuery("SELECT sqlite_version()", null).use { c -> if (c.moveToFirst()) c.getString(0) else "unknown" }
    }

    val listeningVersion: String = Versions.LISTENING
    val provisionalDefault: String get() = AlgorithmRegistry.PROVISIONAL_DEFAULT.wire

    companion object {
        const val IMPLEMENTATION_ID = "kotlin-freshshuffle-core/1"
    }
}
