package org.kirill.freshshuffle.ui

/*
 * The tracer screen's state and actions. Shared screens take state and action
 * ports only: no service, database, URI or permission object reaches them.
 */

enum class PermissionState { NOT_REQUESTED, GRANTED, DENIED }

data class ScanDisplay(
    val state: String = "not scanned",
    val trackCount: Int = 0,
    val availableCount: Int = 0,
    /** Track ids whose file is missing or cannot be read. */
    val unavailable: List<String> = emptyList(),
)

data class QueueDisplay(
    val unitId: String? = null,
    val method: String? = null,
    val size: Int = 0,
    val position: Int = 0,
    val revision: Long = 0,
)

data class NowPlaying(
    val title: String,
    val artist: String,
    val positionSeconds: Double,
    val durationSeconds: Double,
    val isPlaying: Boolean,
    val entryIndex: Int,
)

/** The recording the evidence indicator expands to: recorded amounts and health. */
data class EvidenceDisplay(
    val listeningSeconds: Double = 0.0,
    val meaningfulExposures: Int = 0,
    val qualifications: Int = 0,
    val openClaims: Int = 0,
    val closedClaims: Int = 0,
    val recordingHealthy: Boolean = true,
)

data class ExportDisplay(val status: String = "not exported", val detail: String? = null)

data class PlayerState(
    /** Conspicuous for the testbed package; null for the personal one. */
    val testLabel: String? = null,
    val permission: PermissionState = PermissionState.NOT_REQUESTED,
    val scan: ScanDisplay = ScanDisplay(),
    val queue: QueueDisplay = QueueDisplay(),
    val nowPlaying: NowPlaying? = null,
    val evidence: EvidenceDisplay = EvidenceDisplay(),
    val export: ExportDisplay = ExportDisplay(),
    val message: String? = null,
) {
    /** An explicit Shuffle needs granted access and at least one available track. */
    val canShuffle: Boolean
        get() = permission == PermissionState.GRANTED && scan.availableCount > 0

    companion object {
        const val TESTBED_LABEL = "TEST BUILD: disposable data only"

        /** The personal package: no test label. */
        fun personal(): PlayerState = PlayerState()

        /** The isolated testbed package: always labelled. */
        fun testbed(): PlayerState = PlayerState(testLabel = TESTBED_LABEL)
    }
}

interface PlayerActions {
    /** Asks for read-only audio access on this deliberate library setup. */
    fun requestPermission()

    /** After a denial: ask again. */
    fun retryPermission()

    /** After a denial: open the system settings for this app. */
    fun openSettings()

    fun scan()

    /** An explicit Shuffle with the armed method. It never reorders the active queue. */
    fun shuffle()

    fun togglePlayPause()

    fun next()

    fun seekForward(seconds: Double)

    fun export()
}
