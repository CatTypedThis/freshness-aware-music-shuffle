@file:OptIn(UnstableApi::class)

package org.kirill.freshshuffle

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.os.IBinder
import android.media.MediaScannerConnection
import android.provider.MediaStore
import android.view.accessibility.AccessibilityNodeInfo
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.kirill.freshshuffle.history.SourceFact
import org.kirill.freshshuffle.model.PoolId
import org.kirill.freshshuffle.playback.PlaybackCoordinator
import org.kirill.freshshuffle.playback.PlaybackService
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.math.abs

/**
 * The connected tracer, run on the testbed package only.
 *
 * One test records the slice in one process: access, scan, shuffle, play with
 * a seek, a pause, system controls, background playback, then the state as the
 * process leaves it. The host then stops the process and runs the second test,
 * which proves the restart (queue and position restored paused), an unchanged
 * rescan, one missing file, and the export through the screen's own button.
 *
 * Prerequisites, reported by name when absent: disposable audio files pushed
 * under Music on the device, and for the second phase the path of one of them
 * to remove. An emulator run is not proof of phone audio.
 */
@RunWith(AndroidJUnit4::class)
class TracerInstrumentedTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val context: Context = instrumentation.targetContext
    private val arguments = InstrumentationRegistry.getArguments()
    private val phase = arguments.getString("tracerPhase", PHASE_RECORD)
    private val runtime by lazy { FreshShuffleApp.of(context) }

    private val markerFile get() = File(context.filesDir, "tracer-marker.json")

    private fun <T> onMain(block: () -> T): T {
        var result: T? = null
        val done = CountDownLatch(1)
        instrumentation.runOnMainSync {
            result = block()
            done.countDown()
        }
        if (!done.await(15, TimeUnit.SECONDS)) fail("the main thread did not answer")
        @Suppress("UNCHECKED_CAST")
        return result as T
    }

    private fun await(what: String, timeoutMs: Long = 30_000, condition: () -> Boolean) {
        val until = System.currentTimeMillis() + timeoutMs
        while (System.currentTimeMillis() < until) {
            if (onMain(condition)) return
            Thread.sleep(200)
        }
        fail("timed out waiting for $what")
    }

    private fun shell(command: String): String {
        val descriptor = instrumentation.uiAutomation.executeShellCommand(command)
        return FileInputStream(descriptor.fileDescriptor).bufferedReader().use { it.readText() }.also { descriptor.close() }
    }

    private fun shellAsync(command: String) {
        instrumentation.uiAutomation.executeShellCommand(command).close()
    }

    private fun grantAudioRead() {
        shell("pm grant ${context.packageName} android.permission.READ_MEDIA_AUDIO")
        shell("pm grant ${context.packageName} android.permission.POST_NOTIFICATIONS")
    }

    private fun countAudio(): Int {
        var count = 0
        context.contentResolver.query(MediaStore.Audio.Media.EXTERNAL_CONTENT_URI, arrayOf(MediaStore.MediaColumns._ID), null, null, null)?.use { c ->
            count = c.count
        }
        return count
    }

    /** Asks MediaStore to index the disposable files the host pushed. Paths only; nothing is written. */
    private fun indexPushedMedia() {
        val directory = arguments.getString("tracerMediaDir", "/sdcard/Music/FreshShuffleTracer") ?: return
        val listing = shell("ls $directory").lines().map { it.trim() }.filter { it.endsWith(".mp3") }
        if (listing.isEmpty()) return
        val done = CountDownLatch(listing.size)
        onMain {
            MediaScannerConnection.scanFile(
                context,
                Array(listing.size) { "$directory/${listing[it]}" },
                Array(listing.size) { "audio/mpeg" },
            ) { _, _ -> done.countDown() }
        }
        done.await(30, TimeUnit.SECONDS)
    }

    private fun bind(): PlaybackService {
        var service: PlaybackService? = null
        val connected = CountDownLatch(1)
        val connection = object : ServiceConnection {
            override fun onServiceConnected(name: ComponentName, binder: IBinder) {
                service = (binder as PlaybackService.LocalBinder).service
                connected.countDown()
            }

            override fun onServiceDisconnected(name: ComponentName) = Unit
        }
        onMain {
            assertTrue(context.bindService(Intent(context, PlaybackService::class.java).setAction(PlaybackService.ACTION_LOCAL), connection, Context.BIND_AUTO_CREATE))
        }
        assertTrue("the playback service did not connect", connected.await(20, TimeUnit.SECONDS))
        return service!!
    }

    private fun awaitCommits(service: PlaybackService) {
        // Everything applied so far is on disk before the process is allowed to stop.
        val coordinator = service.coordinator!!
        await("the journal to accept every record", 20_000) { coordinator.recordingHealthy }
        Thread.sleep(1_500)
    }

    @Test
    fun recordTheConnectedSlice() {
        assumeTrue(PHASE_RECORD == phase)
        grantAudioRead()
        indexPushedMedia()
        val media = countAudio()
        assertTrue("prerequisite missing: at least $MIN_TRACKS disposable audio files under Music; found $media", media >= MIN_TRACKS)
        assertEquals("org.kirill.freshshuffle.testapp", context.packageName) // scripted runs never touch the personal app

        ActivityScenario.launch(MainActivity::class.java).use {
            val service = bind()
            val coordinator = service.coordinator!!
            val player = service.player!!

            // 1. Access and scan: identities are assigned, the pool matches what can play.
            onMain { coordinator.scan() }
            await("the scan to populate the pool", 60_000) { (coordinator.recordingState.pools[ALL]?.members?.size ?: 0) >= media }
            val identities = kotlinx.coroutines.runBlocking { runtime.catalog.availableTracks() }.map { it.trackId.value }.sorted()
            assertEquals(media, identities.size)

            // 2. An explicit Shuffle with B is committed, then handed to the player in its exact order.
            onMain { coordinator.shuffle(play = true) }
            await("the generated queue", 30_000) { coordinator.activeQueue != null && player.mediaItemCount > 0 }
            val queue = onMain { coordinator.activeQueue!! }
            assertEquals("candidate_b", queue.method)
            assertEquals(media, queue.entries.size)
            assertEquals(media, queue.entries.map { it.trackId }.toSet().size) // generated entries are unique
            onMain {
                assertEquals(queue.entries.map { it.trackId.value }, (0 until player.mediaItemCount).map { player.getMediaItemAt(it).mediaId })
                assertTrue("the player must never apply a second shuffle", !player.shuffleModeEnabled)
            }
            await("playback to start", 30_000) { player.isPlaying }
            await("the first encounter", 10_000) { coordinator.recordingState.encounter != null }

            // 3. The ticket-15 seek regression: about 10 s, seek forward 30 s, about 5 s.
            Thread.sleep(10_000)
            onMain { player.seekTo(player.currentMediaItemIndex, player.currentPosition + 30_000) }
            Thread.sleep(5_000)
            onMain { player.pause() }
            await("the pause", 10_000) { !player.isPlaying }
            val delivered = onMain { coordinator.recordingState.encounter!!.countableSeconds }
            assertTrue("delivered $delivered s around the seek; expected about 15, and never the 45 a position jump would give", delivered in 12.0..19.0)

            // 4. Background playback and system controls: the app leaves the screen, audio continues,
            //    the screen goes dark, a media key pauses, another resumes.
            shellAsync("input keyevent KEYCODE_HOME")
            Thread.sleep(3_000)
            onMain { player.play() }
            await("audio in the background", 15_000) { player.isPlaying }
            shellAsync("input keyevent KEYCODE_POWER")
            Thread.sleep(8_000)
            assertTrue("audio must continue with the app in the background and the screen off", onMain { player.isPlaying })
            shellAsync("input keyevent KEYCODE_MEDIA_PAUSE")
            await("the media key to pause", 15_000) { !player.isPlaying }
            shellAsync("input keyevent KEYCODE_POWER")
            shellAsync("input keyevent KEYCODE_MEDIA_PLAY")
            await("the media key to resume", 15_000) { player.isPlaying }

            // 5. A meaningful exposure: 30 s of delivered audio in one encounter.
            await("a meaningful exposure", 60_000) { coordinator.recordingState.sourceFacts.any { it is SourceFact.Meaningful } }
            await("a checkpoint every 15 s", 40_000) { coordinator.recordingState.sourceFacts.any { it is SourceFact.Credit } }

            // 6. Next: the following entry opens its own encounter, bound to its queue entry.
            onMain { player.seekToNextMediaItem() }
            await("the second entry's encounter", 20_000) { coordinator.recordingState.encounter?.queueEntryId == queue.entries[1].entryId }
            Thread.sleep(4_000)

            // The marker the restart phase checks against.
            val marker = JSONObject()
                .put("unitId", queue.unitId)
                .put("size", queue.entries.size)
                .put("position", onMain { player.currentMediaItemIndex })
                .put("positionMs", onMain { player.currentPosition })
                .put("identities", org.json.JSONArray(identities))
                .put("deliveredBeforeStop", onMain { coordinator.recordingState.encounter!!.countableSeconds })
            FileOutputStream(markerFile).use { it.write(marker.toString().toByteArray()) }

            awaitCommits(service)
            onMain { coordinator.recordingState.encounter!!.let { e -> assertTrue("the process stops with an encounter open, as a lost process would", !e.ended) } }
            // The host force-stops the process right after this test; nothing is finalized here.
        }
    }

    @Test
    fun aLostProcessRestoresTheQueuePausedAndTheEvidenceExports() {
        assumeTrue(PHASE_RESTART == phase)
        grantAudioRead()
        indexPushedMedia()
        assertTrue("prerequisite missing: the record phase's marker", markerFile.isFile)
        val marker = JSONObject(markerFile.readText())
        val missingFile = arguments.getString("tracerMissingFile")
            ?: fail("prerequisite missing: tracerMissingFile, the path of one disposable audio file")

        ActivityScenario.launch(MainActivity::class.java).use {
            val service = bind()
            val coordinator = service.coordinator!!
            val player = service.player!!

            // 1. The queue and position come back, paused. Nothing resumes on its own.
            await("the saved queue to be restored", 30_000) { coordinator.activeQueue?.unitId == marker.getString("unitId") }
            onMain {
                assertEquals(marker.getInt("size"), player.mediaItemCount)
                assertEquals(marker.getInt("position"), player.currentMediaItemIndex)
                assertTrue("restored at the committed position", abs(player.currentPosition - marker.getLong("positionMs")) < 5_000)
                assertTrue("restored paused: audio resumes only on an explicit action", !player.playWhenReady && !player.isPlaying)
                assertTrue(!player.shuffleModeEnabled)
            }
            // What the lost process left open was closed with what had been committed: never
            // more than was played, and at most the checkpoint interval short of it.
            val lost = requireNotNull(coordinator.recordingState.encounter) { "no encounter is resurrected live" }
            assertTrue("no encounter is resurrected live", lost.ended)
            val played = marker.getDouble("deliveredBeforeStop")
            assertTrue("${lost.countableSeconds} s committed after at most ${played + 2.5} s played", lost.countableSeconds <= played + 2.5)
            assertTrue("${played - lost.countableSeconds} s unknown; at most 15 s is allowed", played - lost.countableSeconds <= 15.5)
            val endedReasons = kotlinx.coroutines.runBlocking { runtime.store.events() }
                .filter { it.type == "observation" }
                .map { org.kirill.freshshuffle.evidence.JsonReader(it.payload) }
                .filter { it.strOrNull("op") == "end" }
                .map { it.strOrNull("reason") }
            assertTrue("the interrupted encounter is recorded as such: $endedReasons", "process_lost" in endedReasons)

            // 2. An unchanged rescan keeps every identity.
            onMain { coordinator.scan() }
            await("the rescan", 60_000) {
                (coordinator.recordingState.pools[ALL]?.members?.size ?: 0) >= marker.getJSONArray("identities").length()
            }
            val identities = kotlinx.coroutines.runBlocking { runtime.catalog.availableTracks() }.map { it.trackId.value }.sorted()
            val expected = (0 until marker.getJSONArray("identities").length()).map { marker.getJSONArray("identities").getString(it) }
            assertEquals(expected, identities)

            // 3. One file goes missing: a controlled result. The identity, its history and the queue stay.
            val before = coordinator.recordingState.sourceFacts.size
            val openClaimsBefore = coordinator.recordingState.pools[ALL]!!.claims.size
            shell("rm -f '$missingFile'")
            onMain { coordinator.scan() }
            await("the missing file to become unavailable", 60_000) { coordinator.recordingState.pools[ALL]!!.members.size < identities.size }
            onMain {
                assertEquals(identities.size, player.mediaItemCount)            // the queue snapshot is unchanged
                assertEquals(before, coordinator.recordingState.sourceFacts.size) // history is neither lost nor invented
                assertEquals(identities.size, openClaimsBefore)
                assertEquals(marker.getString("unitId"), coordinator.activeQueue!!.unitId)
            }

            // 4. The export, through the screen's own button and the system's document picker.
            clickText("Export evidence")
            clickText("SAVE", timeoutMs = 20_000)
            await("the screen to confirm the export", 60_000) { nodeWithText("exported") != null }
            val pulled = shell("ls /sdcard/Download/freshshuffle-evidence-testbed.zip")
            assertTrue("the package was not written where the picker saved it", pulled.contains("freshshuffle-evidence-testbed.zip"))
            awaitCommits(service)
        }
    }

    private fun nodeWithText(text: String): AccessibilityNodeInfo? {
        var node: AccessibilityNodeInfo? = null
        instrumentation.uiAutomation.windows.forEach { window ->
            if (node == null) node = window.root?.findAccessibilityNodeInfosByText(text)?.firstOrNull()
        }
        if (node == null) node = instrumentation.uiAutomation.rootInActiveWindow?.findAccessibilityNodeInfosByText(text)?.firstOrNull()
        return node
    }

    private fun clickText(text: String, timeoutMs: Long = 15_000) {
        val until = System.currentTimeMillis() + timeoutMs
        while (System.currentTimeMillis() < until) {
            val node = nodeWithText(text)
            if (node != null && node.isClickable) {
                node.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                return
            }
            Thread.sleep(300)
        }
        fail("no clickable '$text' appeared")
    }

    companion object {
        const val PHASE_RECORD = "record"
        const val PHASE_RESTART = "restart"
        const val MIN_TRACKS = 6
        val ALL: PoolId = PlaybackCoordinator.ALL_SONGS
    }
}
