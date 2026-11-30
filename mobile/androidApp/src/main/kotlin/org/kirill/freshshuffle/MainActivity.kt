package org.kirill.freshshuffle

import android.Manifest
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.os.IBinder
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import org.kirill.freshshuffle.playback.PlaybackService
import org.kirill.freshshuffle.transfer.EvidenceExporter
import org.kirill.freshshuffle.ui.App
import org.kirill.freshshuffle.ui.EvidenceDisplay
import org.kirill.freshshuffle.ui.ExportDisplay
import org.kirill.freshshuffle.ui.NowPlaying
import org.kirill.freshshuffle.ui.PlayerActions
import org.kirill.freshshuffle.ui.PlayerState
import org.kirill.freshshuffle.ui.QueueDisplay
import org.kirill.freshshuffle.ui.ScanDisplay

/**
 * The tracer host: the shared screen, the read-only audio permission, and the
 * bridge to the playback service. The activity only reconnects to the service;
 * it never owns playback or the recording state.
 */
class MainActivity : ComponentActivity() {
    private lateinit var controller: TracerController

    private val requestAudio = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        controller.onPermission(granted)
    }

    private val createDocument = registerForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { uri ->
        controller.onExportTarget(uri)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val runtime = FreshShuffleApp.of(this)
        controller = TracerController(
            context = this,
            runtime = runtime,
            requestAudio = { requestAudio.launch(Manifest.permission.READ_MEDIA_AUDIO) },
            showSettings = {
                startActivity(
                    Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null)),
                )
            },
            chooseExportDocument = { createDocument.launch("freshshuffle-evidence-${BuildConfig.FLAVOR}.zip") },
        )
        setContent {
            val state by controller.state.collectAsState()
            App(state, controller)
        }
    }

    override fun onStart() {
        super.onStart()
        // Binding from the visible activity is the eligible intent that lets the
        // mediaPlayback service exist; playback still starts only on an explicit action.
        controller.start()
    }

    override fun onStop() {
        controller.stop()
        super.onStop()
    }
}

class TracerController(
    private val context: Context,
    private val runtime: TracerRuntime,
    private val requestAudio: () -> Unit,
    private val showSettings: () -> Unit,
    private val chooseExportDocument: () -> Unit,
) : PlayerActions {
    private val latest = MutableStateFlow(if (runtime.testbed) PlayerState.testbed() else PlayerState.personal())
    val state: StateFlow<PlayerState> = latest.asStateFlow()

    private var scope: CoroutineScope? = null
    private var service: PlaybackService? = null
    private var bound = false

    private val connection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName, binder: IBinder) {
            service = (binder as PlaybackService.LocalBinder).service
            refresh()
        }

        override fun onServiceDisconnected(name: ComponentName) {
            service = null
        }
    }

    fun start() {
        if (bound) return
        bound = context.bindService(
            Intent(context, PlaybackService::class.java).setAction(PlaybackService.ACTION_LOCAL),
            connection,
            Context.BIND_AUTO_CREATE,
        )
        if (!bound) {
            latest.update { it.copy(message = "the playback service could not be started") }
            return
        }
        val ui = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
        scope = ui
        refreshPermission()
        ui.launch { runtime.changesFlow.collect { refresh() } }
        ui.launch {
            while (isActive) {
                delay(500)
                refresh()
            }
        }
    }

    fun stop() {
        scope?.cancel()
        scope = null
        if (bound) context.unbindService(connection)
        bound = false
        service = null
    }

    private fun permissionState() =
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.READ_MEDIA_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            org.kirill.freshshuffle.ui.PermissionState.GRANTED
        } else {
            org.kirill.freshshuffle.ui.PermissionState.DENIED
        }

    private fun refreshPermission() {
        latest.update { it.copy(permission = permissionState()) }
    }

    /** Reads the service's mirror. Nothing is derived here that the coordinator has not recorded. */
    private fun refresh() {
        val coordinator = service?.coordinator ?: return
        val mirror = coordinator.mirror()
        latest.update { current ->
            current.copy(
                scan = ScanDisplay(
                    state = if (mirror.catalogSize == 0) "not scanned or empty" else "scanned",
                    trackCount = mirror.catalogSize,
                    availableCount = mirror.catalogSize,
                    unavailable = mirror.unavailable,
                ),
                queue = QueueDisplay(mirror.unitId, mirror.method, mirror.queueSize, mirror.position, coordinator.activeQueue?.revision ?: 0),
                nowPlaying = mirror.title?.let {
                    NowPlaying(it, mirror.artist ?: "", mirror.positionSeconds, mirror.durationSeconds, mirror.isPlaying, mirror.position)
                },
                evidence = EvidenceDisplay(
                    mirror.listeningSeconds, mirror.meaningfulExposures, mirror.qualifications,
                    mirror.openClaims, mirror.closedClaims, mirror.recordingHealthy,
                ),
                message = mirror.message,
            )
        }
    }

    fun onPermission(granted: Boolean) {
        refreshPermission()
        if (granted) scan() // the deliberate library setup: read-only access, then the first scan
    }

    /** A cancelled picker leaves no package and no receipt claim. */
    fun onExportTarget(uri: Uri?) {
        val coordinator = service?.coordinator
        if (uri == null) {
            latest.update { it.copy(export = ExportDisplay("cancelled")) }
            return
        }
        if (coordinator == null) {
            latest.update { it.copy(export = ExportDisplay("export failed", "the player service is not connected")) }
            return
        }
        scope?.launch {
            latest.update { it.copy(export = ExportDisplay("exporting")) }
            try {
                val identity = runtime.identity()
                val exporter = EvidenceExporter(
                    runtime.store, runtime.catalog::lastScanJson, identity,
                    "${BuildConfig.BUILD_TYPE}-${BuildConfig.FLAVOR}/${BuildConfig.VERSION_NAME}",
                )
                val result = context.contentResolver.openOutputStream(uri, "wt")?.use { out ->
                    exporter.export(out, coordinator.unwritten.toList())
                } ?: throw IllegalStateException("the destination could not be opened")
                val range = result.manifest.sequenceRanges.firstOrNull()
                latest.update {
                    it.copy(
                        export = ExportDisplay(
                            "exported",
                            "${result.packageBytes} bytes, ${result.manifest.components.size} components, " +
                                "${result.manifest.sequenceRanges.size} range(s)${range?.let { r -> ", " + r.capability.wire } ?: ""}",
                        ),
                    )
                }
            } catch (e: Exception) {
                latest.update { it.copy(export = ExportDisplay("export failed", e.javaClass.simpleName)) }
            }
        }
    }

    override fun requestPermission() = requestAudio()

    override fun retryPermission() = requestAudio()

    override fun openSettings() = showSettings()

    override fun scan() {
        service?.coordinator?.scan()
    }

    override fun shuffle() {
        service?.coordinator?.shuffle(play = true)
    }

    override fun togglePlayPause() {
        val player = service?.player ?: return
        if (player.isPlaying) player.pause() else player.play()
    }

    override fun next() {
        service?.player?.seekToNextMediaItem()
    }

    override fun seekForward(seconds: Double) {
        val player = service?.player ?: return
        player.seekTo(player.currentMediaItemIndex, player.currentPosition + (seconds * 1000).toLong())
    }

    override fun export() = chooseExportDocument()
}
