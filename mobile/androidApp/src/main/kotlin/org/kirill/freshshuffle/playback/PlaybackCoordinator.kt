@file:OptIn(UnstableApi::class)

package org.kirill.freshshuffle.playback

import androidx.annotation.OptIn
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonObject
import org.kirill.freshshuffle.catalog.MediaCatalog
import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.evidence.EventEnvelope
import org.kirill.freshshuffle.evidence.ObservationJson
import org.kirill.freshshuffle.history.GeneratedOrder
import org.kirill.freshshuffle.history.HistoryState
import org.kirill.freshshuffle.history.ListeningReducer
import org.kirill.freshshuffle.history.Observation
import org.kirill.freshshuffle.history.QueueEntry
import org.kirill.freshshuffle.history.SourceFact
import org.kirill.freshshuffle.history.TransitionResult
import org.kirill.freshshuffle.model.ClaimPolicy
import org.kirill.freshshuffle.model.ClaimStatus
import org.kirill.freshshuffle.model.CountableFlag
import org.kirill.freshshuffle.model.EncounterId
import org.kirill.freshshuffle.model.GenerationUnitId
import org.kirill.freshshuffle.model.PoolDeclaration
import org.kirill.freshshuffle.model.PoolId
import org.kirill.freshshuffle.model.PoolKind
import org.kirill.freshshuffle.model.Provenance
import org.kirill.freshshuffle.model.QueueEntryId
import org.kirill.freshshuffle.model.RoutingPolicy
import org.kirill.freshshuffle.model.Track
import org.kirill.freshshuffle.model.TrackId
import org.kirill.freshshuffle.model.Versions
import org.kirill.freshshuffle.ports.AttachmentReference
import org.kirill.freshshuffle.ports.CatalogTrack
import org.kirill.freshshuffle.ports.Clock
import org.kirill.freshshuffle.ports.CommitBatch
import org.kirill.freshshuffle.ports.CommitResult
import org.kirill.freshshuffle.ports.HistoryClock
import org.kirill.freshshuffle.ports.QueueSnapshot
import org.kirill.freshshuffle.ports.ScanState
import org.kirill.freshshuffle.shuffle.AlgorithmRegistry
import org.kirill.freshshuffle.shuffle.DrawAllocation
import org.kirill.freshshuffle.shuffle.GeneratorConfig
import org.kirill.freshshuffle.shuffle.Method
import org.kirill.freshshuffle.shuffle.PoolSnapshot
import org.kirill.freshshuffle.shuffle.RuntimeGeneration
import org.kirill.freshshuffle.shuffle.generateWithRuntimeDraws
import org.kirill.freshshuffle.storage.JournalStore
import java.util.UUID
import kotlin.math.max

/**
 * The service-side recording coordinator.
 *
 * It hands each committed queue to one player sequentially, with the player's
 * own shuffle disabled, and turns player boundaries into listening records.
 * Every record is written before anything is claimed from it: a queue reaches
 * the player only after its commit succeeded, and when a required write fails,
 * playback may continue but the evidence is marked degraded and the gap stays
 * visible. After a restart the queue and position come back paused; audio
 * resumes only on an explicit user or system action.
 *
 * Everything here runs on the player's application thread.
 */
class PlaybackCoordinator(
    private val player: ExoPlayer,
    private val store: JournalStore,
    private val catalog: MediaCatalog,
    private val identity: RunIdentity,
    private val clock: Clock,
    private val scope: CoroutineScope,
    private val changed: () -> Unit,
) : Player.Listener {

    data class RunIdentity(
        val installationId: String,
        val epochId: String,
        val runId: String,
        val sourceSha256: String,
        val implementationId: String,
    )

    /** What the UI reads. All of it is derived on the player thread. */
    data class Mirror(
        val unitId: String?,
        val method: String?,
        val queueSize: Int,
        val position: Int,
        val title: String?,
        val artist: String?,
        val positionSeconds: Double,
        val durationSeconds: Double,
        val isPlaying: Boolean,
        val listeningSeconds: Double,
        val meaningfulExposures: Int,
        val qualifications: Int,
        val openClaims: Int,
        val closedClaims: Int,
        val recordingHealthy: Boolean,
        val message: String?,
        /** Library counts as the recording sees them. */
        val catalogSize: Int,
        val poolSize: Int,
        /** Track ids in the pool whose file is missing or unreadable right now. */
        val unavailable: List<String>,
    )

    private class OpenEncounter(val id: EncounterId, val entryId: QueueEntryId, val trackId: TrackId, var reported: Double)

    private class Commit(
        val state: HistoryState,
        val events: List<EventEnvelope>,
        val queue: QueueSnapshot?,
        val attachments: List<AttachmentReference>,
        val done: CompletableDeferred<Boolean>?,
    )

    private val reducer = ListeningReducer()
    private val historyClock = HistoryClock(clock)
    private val delivery = DeliveryClock { clock.monotonicMillis() }
    private val commits = Channel<Commit>(Channel.UNLIMITED)

    private var state: HistoryState = HistoryState.create(emptyList(), emptyList(), RoutingPolicy.ISOLATED)
    private var revision = 0L
    private var nextSequence = 1L
    private var active: JournalStore.ActiveQueue? = null
    private var open: OpenEncounter? = null
    private var tracks: Map<TrackId, CatalogTrack> = emptyMap()
    private val attempted = HashSet<QueueEntryId>()
    private var muted = false
    private var generating = false
    private var started = false
    private var checkpointJob: Job? = null

    /** False once a required write failed. It never becomes true again in this run. */
    var recordingHealthy = true
        private set

    /** Sequence ranges this run could not write, for the export's known gaps. */
    val unwritten = ArrayList<Pair<Long, Long>>()

    var message: String? = null
        private set

    val recordingState: HistoryState get() = state
    val activeQueue: QueueSnapshot? get() = active?.snapshot
    val clockAnomalies: Int get() = historyClock.anomalies.size

    /** Loads the saved state, closes what a lost process left open, and restores the queue paused. */
    fun start() {
        if (started) return
        started = true
        player.addListener(this)
        player.shuffleModeEnabled = false
        player.repeatMode = Player.REPEAT_MODE_OFF
        scope.launch {
            val orphaned = store.recoverAttachments().size
            val loaded = store.load()
            revision = loaded.revision
            nextSequence = loaded.lastSequence + 1
            launch { for (commit in commits) write(commit) } // the single serialized writer
            state = loaded.history ?: newEpoch()
            // No encounter is resurrected: what was committed is what was heard.
            state.encounter?.takeIf { !it.ended }?.let { left ->
                observe(Observation.EncounterEnded(now(), left.encounterId, reason = "process_lost"))
            }
            refreshTracks()
            persist(
                listOf(
                    event(
                        "run_started",
                        CanonicalJson.obj(
                            "run_id" to CanonicalJson.str(identity.runId),
                            "listening_version" to CanonicalJson.str(Versions.LISTENING),
                            "algorithm_version" to CanonicalJson.str(Versions.ALGORITHM),
                            "numeric_policy" to CanonicalJson.str(Versions.NUMERIC_POLICY),
                            "draws_version" to CanonicalJson.str(Versions.DRAWS),
                            "method" to CanonicalJson.str(METHOD.wire),
                            "source_sha256" to CanonicalJson.str(identity.sourceSha256),
                            "implementation_id" to CanonicalJson.str(identity.implementationId),
                            "orphaned_attachments_removed" to CanonicalJson.num(orphaned),
                        ),
                    ),
                ),
            )
            active = loaded.queue
            active?.let { restore(it) }
            changed()
        }
        checkpointJob = scope.launch {
            while (isActive) {
                delay(CHECKPOINT_INTERVAL_MS)
                if (player.isPlaying) boundary(emptySet())
            }
        }
    }

    fun stop() {
        checkpointJob?.cancel()
        player.removeListener(this)
    }

    /** Read on the player thread. */
    fun mirror(): Mirror {
        val queue = active?.snapshot
        val index = player.currentMediaItemIndex
        val entry = queue?.entries?.getOrNull(index)
        val pool = state.pools[ALL_SONGS]
        val duration = player.duration
        return Mirror(
            unitId = queue?.unitId,
            method = queue?.method,
            queueSize = queue?.entries?.size ?: 0,
            position = index,
            title = entry?.let { tracks[it.trackId]?.title },
            artist = entry?.let { tracks[it.trackId]?.artist },
            positionSeconds = player.currentPosition / 1000.0,
            durationSeconds = if (duration > 0) duration / 1000.0 else 0.0,
            isPlaying = player.isPlaying,
            listeningSeconds = state.encounter?.countableSeconds ?: 0.0,
            meaningfulExposures = state.sourceFacts.count { it is SourceFact.Meaningful },
            qualifications = state.sourceOrdinal,
            openClaims = pool?.claims?.values?.count { it.status == ClaimStatus.OPEN } ?: 0,
            closedClaims = pool?.claims?.values?.count { it.status == ClaimStatus.CLOSED } ?: 0,
            recordingHealthy = recordingHealthy,
            message = message,
            catalogSize = tracks.size,
            poolSize = pool?.members?.size ?: 0,
            unavailable = pool?.members?.filter { it !in tracks }?.map { it.value }?.sorted() ?: emptyList(),
        )
    }

    /** Scans read-only, then makes the All Songs pool match what is available. */
    fun scan() {
        scope.launch {
            catalog.scan().collect { batch ->
                if (batch.state == ScanState.COMPLETE) {
                    refreshTracks()
                    syncMembership()
                } else {
                    message = "scan ${batch.state.wire}: ${batch.failure ?: "no detail"}"
                }
                persist(
                    listOf(
                        event(
                            "catalog_scanned",
                            CanonicalJson.obj(
                                "scan_id" to CanonicalJson.str(batch.scanId),
                                "state" to CanonicalJson.str(batch.state.wire),
                                "track_count" to CanonicalJson.num(batch.tracks.size),
                                "failure" to batch.failure?.let { CanonicalJson.str(it) },
                            ),
                        ),
                    ),
                )
                changed()
            }
        }
    }

    /** An explicit Shuffle: generate away from the player thread, commit, and only then hand the order to the player. */
    fun shuffle(play: Boolean = true) {
        if (generating) return
        generating = true
        scope.launch {
            try {
                val unit = UUID.randomUUID().toString()
                val unitId = GenerationUnitId(unit)
                val method = AlgorithmRegistry.PROVISIONAL_DEFAULT
                val at = now()
                val snapshot = state.snapshotFor(ALL_SONGS, at)
                if (snapshot.tracks.isEmpty()) {
                    message = "nothing to shuffle: the pool is empty"
                    return
                }
                val generation = withContext(Dispatchers.Default) {
                    generateWithRuntimeDraws(snapshot, method, unitId, DrawAllocation(identity.installationId, identity.epochId, unitId, method))
                }
                // The playing encounter is finalized before the queue it belongs to is replaced.
                finishOpen(null, "replaced")
                val reference = store.attachments.materialize(
                    unit, QUEUE_BUNDLE, CanonicalJson.write(queueBundle(unit, generation, snapshot)).encodeToByteArray(),
                )
                val entries = generation.result.order.mapIndexed { i, t -> QueueEntry(QueueEntryId("$unit:${i + 1}"), t, explicit = false) }
                // The revision the queue was generated from, not the one its commit will produce.
                val published = QueueSnapshot("q${state.seq}", ALL_SONGS, method.wire, unit, generation.result.digest, entries, 0, 0L, revision, GeneratorConfig().identity)
                val activated = event(
                    "queue_activated",
                    CanonicalJson.obj(
                        "queue_id" to CanonicalJson.str(published.queueId), "unit_id" to CanonicalJson.str(unit),
                        "position" to CanonicalJson.num(0), "revision" to CanonicalJson.num(revision), "size" to CanonicalJson.num(entries.size),
                    ),
                )
                val committed = CompletableDeferred<Boolean>()
                val applied = observe(
                    Observation.Shuffle(at, ALL_SONGS, GeneratedOrder(unit, method.wire, generation.result.order, generation.result.digest)),
                    extra = listOf(activated), queue = published, attachments = listOf(reference), await = committed,
                )
                // Store success is required before the player gets the order. On failure the prior queue is kept.
                if (!applied || !committed.await()) {
                    message = "the new queue could not be recorded; the previous queue is kept"
                    return
                }
                active = JournalStore.ActiveQueue(published, 0L)
                attempted.clear()
                player.setMediaItems(entries.map { mediaItem(it) }, 0, 0L)
                player.prepare()
                player.playWhenReady = play
                message = "queue $unit: ${entries.size} tracks"
            } finally {
                generating = false
                changed()
            }
        }
    }

    // --- player callbacks -------------------------------------------------------

    override fun onIsPlayingChanged(isPlaying: Boolean) {
        if (isPlaying) {
            ensureOpen()
            delivery.reanchor(player.currentPosition)
        } else {
            boundary(emptySet()) // a pause or a stall: bank what was delivered up to here
        }
        changed()
    }

    override fun onPlaybackStateChanged(playbackState: Int) {
        when (playbackState) {
            Player.STATE_BUFFERING -> boundary(setOf(CountableFlag.BUFFERING))
            Player.STATE_READY -> boundary(setOf(CountableFlag.BUFFERING))
            Player.STATE_ENDED -> finishOpen(player.duration.takeIf { it > 0 }, "natural_completion", naturalEnd = true)
            else -> Unit
        }
        changed()
    }

    override fun onPositionDiscontinuity(oldPosition: Player.PositionInfo, newPosition: Player.PositionInfo, reason: Int) {
        when (reason) {
            Player.DISCONTINUITY_REASON_SEEK ->
                if (oldPosition.mediaItemIndex != newPosition.mediaItemIndex) {
                    finishOpen(oldPosition.positionMs, "jump") // the listener chose another entry
                } else {
                    // The interval before the seek is delivered; the jump itself contributes zero.
                    boundary(emptySet(), oldPosition.positionMs)
                    boundary(setOf(CountableFlag.SEEKED), newPosition.positionMs)
                }
            Player.DISCONTINUITY_REASON_AUTO_TRANSITION -> finishOpen(oldPosition.positionMs, "natural_completion", naturalEnd = true)
            else -> boundary(setOf(CountableFlag.SEEKED), player.currentPosition)
        }
        persistPosition()
        changed()
    }

    override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
        finishOpen(null, "replaced")
        // Playback that continues across the transition must open the new entry's encounter here:
        // isPlaying does not change, so onIsPlayingChanged will not say it.
        if (player.isPlaying) ensureOpen()
        persistPosition()
        changed()
    }

    override fun onVolumeChanged(volume: Float) {
        val nowMuted = volume == 0f
        if (nowMuted != muted) {
            muted = nowMuted
            boundary(setOf(CountableFlag.MUTED))
        }
    }

    override fun onPlayerError(error: PlaybackException) {
        // A failed file logs its failure and advances. It never earns listening credit.
        val entry = currentEntry()
        finishOpen(null, "playback_error")
        if (entry != null) attempted += entry.entryId
        val next = nextEntry()
        if (next != null && next !in attempted) {
            player.seekToNextMediaItem() // each remaining entry is tried at most once
        } else {
            player.pause()
            message = "playback stopped: nothing left to try"
        }
        persist(
            listOf(
                event(
                    "playback_failure",
                    CanonicalJson.obj(
                        "entry_id" to CanonicalJson.str(entry?.entryId?.value ?: ""),
                        "track_id" to CanonicalJson.str(entry?.trackId?.value ?: ""),
                        "error" to CanonicalJson.str(error.javaClass.simpleName),
                    ),
                ),
            ),
        )
        changed()
    }

    // --- listening records ------------------------------------------------------

    private fun now(): Long = historyClock.observe()

    /** Starts the encounter for the entry that is actually playing, anchored where playback begins. */
    private fun ensureOpen() {
        if (open != null) return
        val entry = currentEntry() ?: return
        val id = EncounterId(UUID.randomUUID().toString())
        val at = now()
        val from = player.currentPosition / 1000.0
        // The anchor contributes zero: whatever is before it (a restored position) was not heard now.
        if (!observe(Observation.EncounterStarted(at, id, entry.trackId, ALL_SONGS, Provenance.QUEUE, entry.entryId))) return
        if (!observe(Observation.Checkpoint(at, id, from, flags = setOf(CountableFlag.SEEKED)))) return
        open = OpenEncounter(id, entry.entryId, entry.trackId, from)
        delivery.reanchor(player.currentPosition)
    }

    /** Banks the delivered audio up to [atPositionMs], then marks a boundary there. */
    private fun boundary(flags: Set<CountableFlag>, atPositionMs: Long = player.currentPosition) {
        val encounter = open ?: return
        val at = now()
        if (flags.isEmpty()) {
            val delivered = delivery.deliveredSeconds(atPositionMs, player.playbackParameters.speed)
            if (delivered > 0) {
                val reached = encounter.reported + delivered
                if (!observe(Observation.Checkpoint(at, encounter.id, reached))) return
                encounter.reported = reached
            }
        }
        val raw = atPositionMs / 1000.0
        observe(Observation.Checkpoint(at, encounter.id, raw, playing = player.isPlaying, flags = flags))
        encounter.reported = raw
        delivery.reanchor(atPositionMs)
    }

    private fun finishOpen(finalPositionMs: Long?, reason: String, naturalEnd: Boolean = false) {
        val encounter = open ?: return
        val at = now()
        val stop = finalPositionMs ?: player.currentPosition
        var last = encounter.reported
        val delivered = delivery.deliveredSeconds(stop, player.playbackParameters.speed)
        if (delivered > 0) {
            val reached = encounter.reported + delivered
            if (observe(Observation.Checkpoint(at, encounter.id, reached))) last = reached
        }
        // The stop position equals what was banked: EncounterEnded adds nothing beyond it.
        observe(Observation.EncounterEnded(at, encounter.id, finalPositionSeconds = last, reason = reason, naturalEnd = naturalEnd))
        open = null
    }

    // --- journal ----------------------------------------------------------------

    /**
     * Applies an observation to the in-memory state and queues its journal
     * write behind every earlier one. With [await], the deferred completes when
     * that write has succeeded or failed. A refused observation marks the
     * evidence degraded and is never retried.
     */
    private fun observe(
        observation: Observation,
        extra: List<EventEnvelope> = emptyList(),
        queue: QueueSnapshot? = null,
        attachments: List<AttachmentReference> = emptyList(),
        await: CompletableDeferred<Boolean>? = null,
    ): Boolean {
        val outcome = reducer.apply(state, observation)
        return when (outcome) {
            is TransitionResult.Refused -> {
                recordingHealthy = false
                message = "recording degraded: the contract refused a ${observation::class.simpleName}: ${outcome.reason}"
                await?.complete(false)
                changed()
                false
            }
            is TransitionResult.Applied -> {
                state = outcome.state
                val event = event(EventEnvelope.OBSERVATION, ObservationJson.toJson(observation))
                persist(extra + event, queue, attachments, await)
                true
            }
        }
    }

    private fun persist(
        events: List<EventEnvelope>,
        queue: QueueSnapshot? = null,
        attachments: List<AttachmentReference> = emptyList(),
        done: CompletableDeferred<Boolean>? = null,
    ) {
        if (events.isEmpty() && queue == null) return
        commits.trySend(Commit(state, events, queue, attachments, done))
    }

    /** The single serialized writer. */
    private suspend fun write(commit: Commit) {
        val result = store.commit(revision, CommitBatch(commit.events, commit.state.toJson(), commit.queue, commit.attachments))
        when (result) {
            is CommitResult.Committed -> {
                revision = result.revision
                commit.done?.complete(true)
            }
            is CommitResult.Stale -> degrade(commit, "the stored revision moved on (${result.expectedRevision} to ${result.actualRevision})")
            is CommitResult.Failed -> degrade(commit, result.reason)
        }
    }

    private suspend fun degrade(commit: Commit, reason: String) {
        recordingHealthy = false
        commit.events.minOfOrNull { it.sequence }?.let { first ->
            commit.events.maxOfOrNull { it.sequence }?.let { last -> unwritten += first to last }
        }
        val recorded = store.recordGap("write_failed", reason, clock.utcMillis())
        message = "recording degraded: $reason" + if (recorded) "" else " (the gap itself could not be written)"
        commit.done?.complete(false)
        changed()
    }

    private fun event(type: String, payload: JsonObject): EventEnvelope = EventEnvelope(
        eventId = UUID.randomUUID().toString(),
        sequence = nextSequence++,
        type = type,
        typeVersion = Versions.EVENT,
        observedUtcMs = clock.utcMillis(),
        monotonicMs = clock.monotonicMillis(),
        logicalMs = state.clockMs,
        runId = identity.runId,
        epochId = identity.epochId,
        installationId = identity.installationId,
        payload = payload,
        queueId = active?.snapshot?.queueId,
        queueRevision = revision,
        encounterId = open?.id?.value,
        trackId = open?.trackId?.value,
        entryId = open?.entryId?.value,
        cause = null,
    )

    // --- queue and catalog --------------------------------------------------------

    private suspend fun refreshTracks() {
        tracks = catalog.availableTracks().associateBy { it.trackId }
    }

    /** Makes All Songs match what the catalog can play now. History is kept; a removed song is finalized first. */
    private suspend fun syncMembership() {
        val available = tracks.values.map { it.trackId }.toSet()
        val members = state.pools[ALL_SONGS]?.members?.toSet() ?: emptySet()
        val add = (available - members).sorted()
        val remove = (members - available).sorted()
        val fresh = add.filter { it !in state.tracks }.mapNotNull { tracks[it] }
        if (fresh.isNotEmpty()) {
            observe(Observation.TracksUpserted(now(), fresh.map { Track(it.trackId, it.artist, it.album, it.durationSeconds) }))
        }
        if (add.isEmpty() && remove.isEmpty()) return
        open?.takeIf { it.trackId in remove }?.let { finishOpen(null, "unavailable") } // finalize before removing its song
        observe(Observation.MembershipChanged(now(), ALL_SONGS, add, remove))
    }

    private suspend fun newEpoch(): HistoryState {
        val initial = HistoryState.create(emptyList(), listOf(PoolDeclaration(ALL_SONGS, PoolKind.ALL_SONGS, emptyList())), RoutingPolicy.ISOLATED)
        state = initial
        val begun = event(
            "epoch_started",
            CanonicalJson.obj(
                "pools" to CanonicalJson.arr(
                    listOf(
                        CanonicalJson.obj(
                            "pool_id" to ALL_SONGS.json,
                            "kind" to CanonicalJson.str(PoolKind.ALL_SONGS.wire),
                            "members" to CanonicalJson.arr(emptyList()),
                        ),
                    ),
                ),
                "policy" to RoutingPolicy.ISOLATED.toJson(),
                "claim_policy" to CanonicalJson.str(ClaimPolicy.FULL_AUTHORIZED_ONLY.wire),
            ),
        )
        if (store.initializeEpoch(identity.installationId, identity.epochId)) {
            persist(listOf(begun))
        } else {
            // The epoch row exists without its first commit (a process lost in between):
            // keep that identity, write the state, and never invent a second epoch.
            commits.trySend(Commit(initial, emptyList(), null, emptyList(), null))
        }
        return initial
    }

    private fun restore(saved: JournalStore.ActiveQueue) {
        val snapshot = saved.snapshot
        if (snapshot.entries.isEmpty()) return
        val start = snapshot.position.coerceIn(0, snapshot.entries.size - 1)
        player.setMediaItems(snapshot.entries.map { mediaItem(it) }, start, saved.positionMs)
        player.prepare()
        player.playWhenReady = false // restored paused: only an explicit action resumes
    }

    private fun persistPosition() {
        val queue = active ?: return
        val index = player.currentMediaItemIndex.coerceIn(0, max(0, queue.snapshot.entries.size - 1))
        val updated = queue.copy(snapshot = queue.snapshot.copy(position = index, positionMs = player.currentPosition))
        active = updated
        persist(emptyList(), updated.snapshot)
    }

    private fun currentEntry(): QueueEntry? = active?.snapshot?.entries?.getOrNull(player.currentMediaItemIndex)

    private fun nextEntry(): QueueEntryId? = active?.snapshot?.entries?.getOrNull(player.currentMediaItemIndex + 1)?.entryId

    /** Plays through the locator, never through a path; an unavailable entry fails and advances. */
    private fun mediaItem(entry: QueueEntry): MediaItem {
        val track = tracks[entry.trackId]
        val builder = MediaItem.Builder().setMediaId(entry.trackId.value)
        if (track != null) builder.setUri(track.locator) else builder.setUri("freshshuffle://unavailable/${entry.trackId.value}")
        builder.setMediaMetadata(MediaMetadata.Builder().setTitle(track?.title ?: entry.trackId.value).setArtist(track?.artist ?: "").build())
        return builder.build()
    }

    /** Everything a later replay needs to rebuild this queue: frozen input, the draws it consumed, and what came out. */
    private fun queueBundle(unit: String, generation: RuntimeGeneration, snapshot: PoolSnapshot): JsonObject = CanonicalJson.obj(
        "unit_id" to CanonicalJson.str(unit),
        "pool_id" to snapshot.poolId.json,
        "method" to CanonicalJson.str(generation.result.method.wire),
        "config" to GeneratorConfig().identity,
        "input" to snapshotJson(snapshot),
        "tape" to generation.tape.toJson(),
        "result" to generation.result.toJson(),
    )

    private fun snapshotJson(snapshot: PoolSnapshot): JsonObject = CanonicalJson.obj(
        "pool_id" to snapshot.poolId.json,
        "now_ms" to CanonicalJson.num(snapshot.nowMs),
        "cycle" to CanonicalJson.num(snapshot.cycle),
        "tracks" to CanonicalJson.obj(snapshot.tracks.keys.sorted().map { t ->
            val v = snapshot.tracks.getValue(t)
            t.value to CanonicalJson.obj(
                "artist" to CanonicalJson.str(v.artist),
                "album" to CanonicalJson.str(v.album),
                "preference" to CanonicalJson.str(v.preference.wire),
                "last_listen_ms" to v.lastListenMs?.let { CanonicalJson.num(it) },
                "listens_ago" to v.listensAgo?.let { CanonicalJson.num(it) },
                "exposure_ms" to v.exposureMs?.let { CanonicalJson.num(it) },
                "exposure_listens_ago" to v.exposureListensAgo?.let { CanonicalJson.num(it) },
                "claim_open" to CanonicalJson.num(v.claimOpen),
            )
        }),
    )

    companion object {
        val ALL_SONGS: PoolId = PoolId("all")
        val METHOD: Method = Method.CANDIDATE_B
        const val QUEUE_BUNDLE = "queue-bundle"
        const val CHECKPOINT_INTERVAL_MS = 15_000L
    }
}
