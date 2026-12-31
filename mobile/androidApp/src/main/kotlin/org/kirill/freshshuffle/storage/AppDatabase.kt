package org.kirill.freshshuffle.storage

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

/**
 * mobile-store/1: one ordered journal of events, the derived history state,
 * the active queue and immutable attachments. Derived rows are rebuildable
 * from the journal; source facts are immutable. WAL, foreign keys and a single
 * serialized writer, never on the audio callback.
 */
class AppDatabase(context: Context, name: String = "freshshuffle.db") :
    SQLiteOpenHelper(context, name, null, SCHEMA_VERSION) {

    init {
        setWriteAheadLoggingEnabled(true)
    }

    override fun onConfigure(db: SQLiteDatabase) {
        super.onConfigure(db)
        db.setForeignKeyConstraintsEnabled(true)
    }

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE epochs (epoch_id TEXT PRIMARY KEY NOT NULL, installation_id TEXT NOT NULL, started_utc_ms INTEGER NOT NULL, listening_version TEXT NOT NULL)")
        db.execSQL("CREATE TABLE metadata (key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL)")
        db.execSQL("CREATE TABLE event_envelopes (sequence INTEGER PRIMARY KEY NOT NULL, event_id TEXT NOT NULL UNIQUE, type TEXT NOT NULL, type_version TEXT NOT NULL, observed_utc_ms INTEGER NOT NULL, monotonic_ms INTEGER, logical_ms INTEGER NOT NULL, run_id TEXT NOT NULL, epoch_id TEXT NOT NULL REFERENCES epochs(epoch_id), installation_id TEXT NOT NULL, queue_id TEXT, queue_revision INTEGER, encounter_id TEXT, track_id TEXT, entry_id TEXT, cause TEXT, payload TEXT NOT NULL, payload_sha256 TEXT NOT NULL)")
        db.execSQL("CREATE INDEX event_envelopes_epoch ON event_envelopes(epoch_id, sequence)")
        db.execSQL("CREATE TABLE history_state (id INTEGER PRIMARY KEY CHECK (id = 1), revision INTEGER NOT NULL, state_json TEXT NOT NULL, state_sha256 TEXT NOT NULL)")
        db.execSQL("CREATE TABLE active_queue (id INTEGER PRIMARY KEY CHECK (id = 1), queue_id TEXT NOT NULL, pool_id TEXT NOT NULL, method TEXT NOT NULL, unit_id TEXT NOT NULL, generation_digest TEXT NOT NULL, position INTEGER NOT NULL, position_ms INTEGER NOT NULL, revision INTEGER NOT NULL, algorithm_config TEXT NOT NULL)")
        db.execSQL("CREATE TABLE queue_entries (queue_id TEXT NOT NULL, position INTEGER NOT NULL, entry_id TEXT NOT NULL, track_id TEXT NOT NULL, explicit INTEGER NOT NULL, PRIMARY KEY (queue_id, position))")
        db.execSQL("CREATE TABLE attachments (attachment_id TEXT PRIMARY KEY NOT NULL, kind TEXT NOT NULL, sha256 TEXT NOT NULL, bytes INTEGER NOT NULL, path TEXT NOT NULL, refcount INTEGER NOT NULL DEFAULT 1)")
        db.execSQL("CREATE TABLE tracks (track_id TEXT PRIMARY KEY NOT NULL, title TEXT NOT NULL, artist TEXT NOT NULL, album TEXT NOT NULL, duration_seconds REAL NOT NULL, preference TEXT NOT NULL)")
        db.execSQL("CREATE TABLE locators (locator TEXT PRIMARY KEY NOT NULL, track_id TEXT NOT NULL REFERENCES tracks(track_id), available INTEGER NOT NULL, file_sha256 TEXT, payload_fingerprint TEXT, last_seen_scan TEXT)")
        db.execSQL("CREATE INDEX locators_track ON locators(track_id)")
        db.execSQL("CREATE TABLE scans (scan_id TEXT PRIMARY KEY NOT NULL, source TEXT NOT NULL, state TEXT NOT NULL, started_utc_ms INTEGER NOT NULL, finished_utc_ms INTEGER, track_count INTEGER NOT NULL DEFAULT 0)")
        db.execSQL("CREATE TABLE health_gaps (gap_id TEXT PRIMARY KEY NOT NULL, recorded_utc_ms INTEGER NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL)")
        db.execSQL("INSERT INTO metadata (key, value) VALUES ('schema_version', '$SCHEMA')")
        db.execSQL("INSERT INTO metadata (key, value) VALUES ('revision', '0')")
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        // A schema upgrade checkpoints, migrates and verifies before anything is
        // replaced (ticket 20). Until then no older schema exists.
        throw IllegalStateException("mobile-store/1 has no upgrade path from schema $oldVersion")
    }

    companion object {
        const val SCHEMA = "mobile-store/1"
        const val SCHEMA_VERSION = 1
    }
}
