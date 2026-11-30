@file:OptIn(UnstableApi::class)

package org.kirill.freshshuffle.playback

import android.app.PendingIntent
import android.content.Intent
import android.os.Binder
import android.os.IBinder
import androidx.annotation.OptIn
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSessionService
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import org.kirill.freshshuffle.FreshShuffleApp
import org.kirill.freshshuffle.MainActivity

/**
 * One ExoPlayer behind one MediaSession, plus the recording coordinator.
 *
 * The session gives the system its notification, lock-screen and media button
 * controls; the service keeps the player's own shuffle off and lets the
 * platform's focus handling pause on transient loss (resuming only if no user
 * pause superseded it), require Play after permanent loss, and pause when the
 * output disconnects. Nothing here resumes audio on its own.
 */
class PlaybackService : MediaSessionService() {
    private var mediaSession: MediaSession? = null
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    /** The service's own binder: the visible activity reaches the coordinator through it. */
    inner class LocalBinder : Binder() {
        val service: PlaybackService get() = this@PlaybackService
    }

    var coordinator: PlaybackCoordinator? = null
        private set

    var player: ExoPlayer? = null
        private set

    override fun onCreate() {
        super.onCreate()
        val runtime = (application as FreshShuffleApp).runtime
        val exoPlayer = ExoPlayer.Builder(this)
            .setAudioAttributes(
                AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_MUSIC).build(),
                /* handleAudioFocus = */ true,
            )
            .setHandleAudioBecomingNoisy(true) // pause when the output disconnects; never fall back to the speaker playing
            .setWakeMode(C.WAKE_MODE_LOCAL)
            .build()
        player = exoPlayer
        coordinator = PlaybackCoordinator(exoPlayer, runtime.store, runtime.catalog, runtime.identity(), runtime.clock, scope) {
            runtime.markChanged()
        }.also { it.start() }
        mediaSession = MediaSession.Builder(
            this,
            exoPlayer,
        )
            .setSessionActivity(
                PendingIntent.getActivity(
                    this,
                    0,
                    Intent(this, MainActivity::class.java),
                    PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
                ),
            )
            .build()
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaSession? = mediaSession

    override fun onBind(intent: Intent?): IBinder? =
        if (intent?.action == ACTION_LOCAL) LocalBinder() else super.onBind(intent)

    override fun onDestroy() {
        coordinator?.stop()
        coordinator = null
        mediaSession?.release()
        mediaSession = null
        player?.release()
        player = null
        scope.cancel()
        super.onDestroy()
    }

    companion object {
        /** Asked for by the visible activity only. System controllers use the session's own binding. */
        const val ACTION_LOCAL = "org.kirill.freshshuffle.LOCAL"
    }
}
