package org.kirill.freshshuffle

import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.evidence.ObservationJson
import org.kirill.freshshuffle.history.GeneratedOrder
import org.kirill.freshshuffle.history.HistoryScope
import org.kirill.freshshuffle.history.HistoryState
import org.kirill.freshshuffle.history.ListeningReducer
import org.kirill.freshshuffle.history.Observation
import org.kirill.freshshuffle.history.QueueEdit
import org.kirill.freshshuffle.history.SourceFact
import org.kirill.freshshuffle.history.Transition
import org.kirill.freshshuffle.history.TransitionResult
import org.kirill.freshshuffle.history.listenedThreshold
import org.kirill.freshshuffle.history.reachesThreshold
import org.kirill.freshshuffle.history.ClaimStatus
import org.kirill.freshshuffle.model.CountableFlag
import org.kirill.freshshuffle.model.EncounterId
import org.kirill.freshshuffle.model.GenerationUnitId
import org.kirill.freshshuffle.shuffle.Method
import org.kirill.freshshuffle.model.PoolDeclaration
import org.kirill.freshshuffle.model.PoolId
import org.kirill.freshshuffle.model.PoolKind
import org.kirill.freshshuffle.model.QueueEntryId
import org.kirill.freshshuffle.history.Route
import org.kirill.freshshuffle.model.RouteMode
import org.kirill.freshshuffle.model.RoutingPolicy
import org.kirill.freshshuffle.model.Track
import org.kirill.freshshuffle.model.TrackId
import org.kirill.freshshuffle.ports.Clock
import org.kirill.freshshuffle.ports.HistoryClock
import org.kirill.freshshuffle.shuffle.DefaultShuffleEngine
import org.kirill.freshshuffle.shuffle.DrawTape
import org.kirill.freshshuffle.shuffle.GenerationInput
import org.kirill.freshshuffle.shuffle.Lane
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertIs
import kotlin.test.assertNull
import kotlin.test.assertTrue

private fun id(index: Int): TrackId = TrackId("t" + index.toString().padStart(4, '0'))

/**
 * Native accounting adapter boundaries (android-execution/1 section 6,
 * R-HISTORY accounting): the reducer's answers to the observations a phone
 * adapter emits at playback boundaries. Every expectation here is derived by
 * hand from the contract; none is copied from a recording.
 */
class ListeningBoundaryTest {
    private val reducer = ListeningReducer()
    private val all = PoolId("all")
    private val t0 = 1_700_000_000_000L
    private val second = 1000L

    private fun world(vararg durations: Double, policy: RoutingPolicy = RoutingPolicy.ISOLATED, pools: List<PoolDeclaration>? = null): HistoryState {
        val tracks = durations.mapIndexed { i, d -> Track(id(i), "artist${i % 3}", "album${i / 3}", d) }
        return HistoryState.create(tracks, pools ?: listOf(PoolDeclaration(all, PoolKind.ALL_SONGS, tracks.map { it.trackId })), policy)
    }

    private fun applied(state: HistoryState, observation: Observation): TransitionResult.Applied {
        val outcome = reducer.apply(state, observation)
        if (outcome is TransitionResult.Refused) error("the observation was refused: ${outcome.reason}")
        return outcome as TransitionResult.Applied
    }

    private fun start(encounter: String, track: Int = 0, at: Long = t0, source: PoolId = all, entry: QueueEntryId? = null) =
        Observation.EncounterStarted(at, EncounterId(encounter), id(track), source, queueEntryId = entry)

    private fun checkpoint(encounter: String, position: Double, at: Long, flags: Set<CountableFlag> = emptySet(), playing: Boolean = true) =
        Observation.Checkpoint(at, EncounterId(encounter), position, playing, flags)

    private fun end(encounter: String, at: Long, final: Double? = null, reason: String? = "skipped", naturalEnd: Boolean = false, seekToEnd: Boolean = false) =
        Observation.EncounterEnded(at, EncounterId(encounter), final, reason, naturalEnd, seekToEnd)

    private fun credit(state: HistoryState, track: Int, pool: PoolId = all): Double = state.pools.getValue(pool).tracks.getValue(id(track)).credit

    @Test
    fun aSeekBanksOnlyDeliveredAudio() {
        // Ticket 15's regression: play 0-10 s, seek to 40 s, play to 45 s. Delivered total 15 s.
        var s = world(180.0)
        s = applied(s, start("e1")).state
        s = applied(s, checkpoint("e1", 10.0, t0 + 10 * second)).state
        s = applied(s, checkpoint("e1", 40.0, t0 + 10 * second + 1, flags = setOf(CountableFlag.SEEKED))).state
        s = applied(s, checkpoint("e1", 45.0, t0 + 15 * second)).state
        s = applied(s, end("e1", t0 + 15 * second + 1, final = 45.0)).state
        assertEquals(15.0, s.encounter!!.countableSeconds, 0.0)
        assertEquals(0.0, credit(s, 0), 0.0)
        assertTrue(s.sourceFacts.none { it is SourceFact.Meaningful }, "15 s is not a meaningful exposure")
    }

    @Test
    fun aShortSkipBanksItsFinalIntervalAndGivesNoCredit() {
        // 15 s checkpointed, the skip lands at 20 s: the end event banks the last 5 s. Still no exposure.
        var s = world(180.0)
        s = applied(s, start("e1")).state
        s = applied(s, checkpoint("e1", 15.0, t0 + 15 * second)).state
        val outcome = applied(s, end("e1", t0 + 20 * second, final = 20.0))
        assertEquals(20.0, outcome.state.encounter!!.countableSeconds, 0.0)
        assertEquals(0.0, credit(outcome.state, 0), 0.0)
        assertEquals(listOf("encounter_ended"), outcome.transitions.map { it.type })
        assertNull(outcome.state.pools.getValue(all).tracks.getValue(id(0)).exposureMs)
    }

    @Test
    fun anEndWithoutAFinalPositionStopsAtTheLastCheckpoint() {
        var s = world(180.0)
        s = applied(s, start("e1")).state
        s = applied(s, checkpoint("e1", 12.0, t0 + 12 * second)).state
        val outcome = applied(s, end("e1", t0 + 40 * second))
        assertEquals(12.0, outcome.state.encounter!!.countableSeconds, 0.0)
    }

    @Test
    fun twoTwentySecondEncountersNeverAccumulateCredit() {
        var s = world(180.0)
        for ((i, e) in listOf("e1", "e2").withIndex()) {
            s = applied(s, start(e, at = t0 + i * 60 * second)).state
            s = applied(s, end(e, t0 + (i * 60 + 20) * second, final = 20.0)).state
        }
        assertEquals(0.0, credit(s, 0), 0.0)
        assertEquals(ClaimStatus.OPEN, s.pools.getValue(all).claims.getValue(id(0)).status)
    }

    @Test
    fun fortyPlusFortyQualifiesAnEightySecondThreshold() {
        // Duration 160 s: the threshold is max(30, min(240, 80)) = 80 s of credit. The pool
        // holds one track, so closing its only claim rolls it to a new cycle at once.
        var s = world(160.0)
        s = applied(s, start("e1")).state
        val first = applied(s, end("e1", t0 + 40 * second, final = 40.0))
        s = first.state
        assertEquals(listOf("meaningful_exposure", "encounter_ended"), first.transitions.map { it.type })
        assertEquals(40.0, credit(s, 0), 0.0)
        assertEquals(ClaimStatus.OPEN, s.pools.getValue(all).claims.getValue(id(0)).status)
        s = applied(s, start("e2", at = t0 + 60 * second)).state
        val secondEncounter = applied(s, end("e2", t0 + 100 * second, final = 40.0))
        s = secondEncounter.state
        assertEquals(
            listOf("meaningful_exposure", "claim_closed", "cycle_rollover", "qualified", "encounter_ended"),
            secondEncounter.transitions.map { it.type },
        )
        assertEquals(2, s.pools.getValue(all).cycle)
        assertEquals(ClaimStatus.OPEN, s.pools.getValue(all).claims.getValue(id(0)).status)
        assertEquals(1, s.pools.getValue(all).counter)
        assertEquals(t0 + 100 * second, s.pools.getValue(all).tracks.getValue(id(0)).lastListenMs)
        assertEquals(0.0, credit(s, 0), 0.0) // closed: the claim no longer accumulates
        assertEquals(1, s.sourceOrdinal)
    }

    @Test
    fun aShortTrackQualifiesOnlyAtItsNaturalEnd() {
        // Reaching the end by seeking, or ending for any other reason, gives no qualification.
        var bySeek = world(20.0)
        bySeek = applied(bySeek, start("e1")).state
        bySeek = applied(bySeek, checkpoint("e1", 20.0, t0 + 1, flags = setOf(CountableFlag.SEEKED))).state
        bySeek = applied(bySeek, end("e1", t0 + 2, final = 20.0, reason = "natural_completion", naturalEnd = true, seekToEnd = true)).state
        assertFalse(bySeek.encounter!!.qualified)

        var interrupted = world(20.0)
        interrupted = applied(interrupted, start("e1")).state
        interrupted = applied(interrupted, end("e1", t0 + 20 * second, final = 20.0, reason = "interrupted")).state
        assertFalse(interrupted.encounter!!.qualified)

        var natural = world(20.0)
        natural = applied(natural, start("e1")).state
        val outcome = applied(natural, end("e1", t0 + 20 * second, final = 20.0, reason = "natural_completion", naturalEnd = true))
        assertTrue(outcome.state.encounter!!.qualified)
        assertEquals("natural_end", (outcome.transitions.first { it is Transition.Qualified } as Transition.Qualified).how.wire)
        // The qualification closed the claim; the pool's only track then rolled the cycle over.
        assertEquals(listOf("claim_closed", "cycle_rollover", "qualified", "encounter_ended"), outcome.transitions.map { it.type })
        assertEquals(2, outcome.state.pools.getValue(all).cycle)
        assertEquals(1, outcome.state.sourceOrdinal)
    }

    @Test
    fun pauseSeekBufferAndMuteBankNothing() {
        var s = world(180.0)
        s = applied(s, start("e1")).state
        s = applied(s, checkpoint("e1", 10.0, t0 + 10 * second)).state
        s = applied(s, checkpoint("e1", 25.0, t0 + 20 * second, flags = setOf(CountableFlag.PAUSED))).state
        s = applied(s, checkpoint("e1", 40.0, t0 + 30 * second, flags = setOf(CountableFlag.BUFFERING))).state
        s = applied(s, checkpoint("e1", 55.0, t0 + 40 * second, flags = setOf(CountableFlag.MUTED))).state
        s = applied(s, checkpoint("e1", 70.0, t0 + 50 * second, playing = false)).state
        s = applied(s, checkpoint("e1", 80.0, t0 + 60 * second)).state
        assertEquals(20.0, s.encounter!!.countableSeconds, 0.0)
        assertEquals(0.0, credit(s, 0), 0.0)
    }

    @Test
    fun aBriefEncounterIsStillRecorded() {
        // Delivered totals include brief encounters: raw facts stay, credit does not.
        var s = world(180.0)
        s = applied(s, start("e1")).state
        s = applied(s, end("e1", t0 + 4 * second, final = 4.0)).state
        assertEquals(4.0, s.encounter!!.countableSeconds, 0.0)
        assertTrue(s.sourceFacts.none { it is SourceFact.Credit })
    }

    @Test
    fun queuedOnlyTracksAreNotListened() {
        // Only the entry playback reaches gets listening state; appearing in a queue proves nothing.
        val tracks = (0 until 6).map { Track(id(it), "artist$it", "album$it", 180.0) }
        var s = HistoryState.create(tracks, listOf(PoolDeclaration(all, PoolKind.ALL_SONGS, tracks.map { it.trackId })), RoutingPolicy.ISOLATED)
        val order = listOf(3, 1, 5, 0, 4, 2).map { id(it) }
        s = applied(s, Observation.Shuffle(null, all, GeneratedOrder("u1", "fresh_uniform", order, "d"))).state
        val untouched = listOf(1, 5, 0, 4, 2)
        val before = untouched.associateWith { trackState(s, all, id(it)) }
        val queue = s.queues.getValue(all)
        s = applied(s, start("e1", track = 3, entry = queue.entries[0].entryId)).state
        s = applied(s, end("e1", t0 + 10 * second, final = 10.0)).state
        assertEquals(10.0, s.encounter!!.countableSeconds, 0.0)
        for (track in untouched) assertEquals(before.getValue(track), trackState(s, all, id(track)), "t$track was only queued")
        assertEquals(order, s.queues.getValue(all).entries.map { it.trackId }) // listening never reorders the queue
    }

    @Test
    fun theLogicalClockNeverMovesBackwards() {
        val s = world(180.0)
        val outcome = reducer.apply(s, Observation.EncounterStarted(t0, EncounterId("e1"), id(0), all))
        val later = (outcome as TransitionResult.Applied).state
        val backwards = reducer.apply(later, start("e2", at = t0 - 1))
        assertIs<TransitionResult.Refused>(backwards)
        // The refusal changed nothing: same clock, still the first encounter open, same ordinal.
        assertEquals(t0, later.clockMs)
        assertEquals(EncounterId("e1"), later.encounter?.encounterId)
        assertEquals(1, later.seq)
    }

    @Test
    fun aRefusalLeavesTheCallersStateUntouched() {
        // The internal precondition, not a UI policy: the coordinator finalizes first.
        var s = world(180.0)
        s = applied(s, start("e1")).state
        val before = s.view()
        val outcome = reducer.apply(s, Observation.MembershipChanged(t0 + second, all, emptyList(), listOf(id(0))))
        assertIs<TransitionResult.Refused>(outcome)
        assertEquals(before, s.view())
        assertEquals(1, s.seq)
    }

    @Test
    fun aMembershipActionMayLeaveOutEitherList() {
        // The reference reads an absent list as no change (listener.py: a.get("add", [])),
        // and the committed fixtures leave out the empty side. Read the actions as written.
        val removeOnly = """{"op":"membership","pool":"all","remove":["t0000"],"at_ms":$t0}"""
        val addOnly = """{"op":"membership","pool":"all","add":["t0000"],"at_ms":${t0 + second}}"""
        val neither = """{"op":"membership","pool":"all","at_ms":${t0 + 2 * second}}"""
        fun read(text: String): Observation = ObservationJson.fromJson(CanonicalJson.parseObject(text))

        val removed = applied(world(180.0, 180.0), read(removeOnly))
        // Cancelled with its claim still open; no rollover while t0001 is still open.
        assertEquals(listOf(Transition.ClaimCancelled(all, id(0), ClaimStatus.OPEN)), removed.transitions)
        assertEquals(listOf(id(1)), removed.state.pools.getValue(all).members)
        val restored = applied(removed.state, read(addOnly))
        // Back in the same cycle, so the open claim returns instead of a new one opening.
        assertEquals(listOf(Transition.ClaimRestored(all, id(0), ClaimStatus.OPEN)), restored.transitions)
        assertEquals(listOf(id(1), id(0)), restored.state.pools.getValue(all).members)
        // The journalled fact carries the absent side as empty, as the reference journals it.
        assertEquals(SourceFact.Membership(1, all, listOf(id(0)), emptyList()), restored.state.sourceFacts.last())
        val none = applied(restored.state, read(neither))
        assertEquals(emptyList<Transition>(), none.transitions)
        assertEquals(restored.state.pools.getValue(all).toJson(), none.state.pools.getValue(all).toJson())
        assertEquals(t0 + 2 * second, none.state.clockMs)

        // Spelling the empty side out changes nothing, step for step.
        val asWritten = listOf(removeOnly, addOnly, neither)
        val spelledOut = listOf(
            """{"op":"membership","pool":"all","add":[],"remove":["t0000"],"at_ms":$t0}""",
            """{"op":"membership","pool":"all","add":["t0000"],"remove":[],"at_ms":${t0 + second}}""",
            """{"op":"membership","pool":"all","add":[],"remove":[],"at_ms":${t0 + 2 * second}}""",
        )
        var left = world(180.0, 180.0)
        var right = world(180.0, 180.0)
        for ((absent, empty) in asWritten.zip(spelledOut)) {
            val fromAbsent = applied(left, read(absent))
            val fromEmpty = applied(right, read(empty))
            assertEquals(fromAbsent.transitions, fromEmpty.transitions)
            assertEquals(fromAbsent.state.view(), fromEmpty.state.view())
            assertEquals(fromAbsent.state.sourceFacts, fromEmpty.state.sourceFacts)
            left = fromAbsent.state
            right = fromEmpty.state
        }
    }

    @Test
    fun thePlayingEntryCannotBeRemovedUntilTheEncounterEnds() {
        var s = world(180.0, 180.0)
        s = applied(s, Observation.Shuffle(null, all, GeneratedOrder("u1", "fresh_uniform", listOf(id(0), id(1)), "d"))).state
        val entries = s.queues.getValue(all).entries.map { it.entryId }
        s = applied(s, start("e1", entry = entries[0])).state
        assertIs<TransitionResult.Refused>(reducer.apply(s, Observation.QueueEdited(t0 + second, all, QueueEdit.Remove(entries[0]))))
        // The coordinator sequence: finalize, then remove, which advances to the next entry.
        s = applied(s, end("e1", t0 + 5 * second, final = 5.0)).state
        val removed = applied(s, Observation.QueueEdited(t0 + 5 * second, all, QueueEdit.Remove(entries[0])))
        assertEquals(listOf(id(1)), removed.state.queues.getValue(all).entries.map { it.trackId })
        assertEquals(listOf("queue_edited"), removed.transitions.map { it.type })
    }

    @Test
    fun aReloadKeepsEveryDerivedValue() {
        var s = world(160.0)
        s = applied(s, start("e1")).state
        s = applied(s, end("e1", t0 + 40 * second, final = 40.0)).state
        s = applied(s, start("e2", at = t0 + 50 * second)).state
        s = applied(s, checkpoint("e2", 12.5, t0 + 62 * second)).state
        val before = s.view()
        val factsBefore = s.sourceFacts.map { CanonicalJson.write(it.toJson()) }
        val outcome = applied(s, Observation.StateReloaded(null))
        val reloaded = outcome.transitions.single() as Transition.StateReloaded
        assertTrue(reloaded.unchanged)
        assertEquals(before, outcome.state.view())
        assertEquals(factsBefore, outcome.state.sourceFacts.map { CanonicalJson.write(it.toJson()) })
        assertEquals(40.0, credit(outcome.state, 0), 0.0) // the second encounter is 12.5 s in: credit starts only at 30 s
        assertEquals(12.5, outcome.state.encounter!!.countableSeconds, 0.0)
    }

    @Test
    fun wallClockRollbackIsRecordedAndNeverRejuvenatesHistory() {
        val clock = MutableClock(1000L)
        val history = HistoryClock(clock)
        assertEquals(1000L, history.observe())
        clock.utc = 900L // the wall clock went backwards
        assertEquals(1000L, history.observe())
        assertEquals(1, history.anomalies.size)
        assertEquals(900L, history.anomalies.single().observedUtcMs) // the observed time is kept as seen
        clock.utc = 1000L
        assertEquals(1000L, history.observe())
        clock.utc = 2500L
        assertEquals(2500L, history.observe())
        assertEquals(1, history.anomalies.size)
    }

    @Test
    fun anUnrelatedRouteKeepsDirectCreditWhenHistoryIsApplied() {
        // Pools sleep and fav both hold t0000; gym does not. Listening in fav is direct.
        val sleep = PoolId("sleep")
        val fav = PoolId("fav")
        val gym = PoolId("gym")
        val pools = listOf(
            PoolDeclaration(sleep, PoolKind.PLAYLIST, listOf(id(0))),
            PoolDeclaration(fav, PoolKind.PLAYLIST, listOf(id(0))),
            PoolDeclaration(gym, PoolKind.PLAYLIST, emptyList()),
        )
        // fav has its own direct listening first; sleep listens later, so an imported
        // exposure would carry the later time and visibly replace fav's own.
        var s = world(180.0, pools = pools)
        s = applied(s, start("f1", source = fav, at = t0 + 100 * second)).state
        s = applied(s, end("f1", t0 + 145 * second, final = 45.0)).state
        s = applied(s, start("s1", source = sleep, at = t0 + 200 * second)).state
        s = applied(s, end("s1", t0 + 245 * second, final = 45.0)).state
        assertEquals(45.0, credit(s, 0, fav), 0.0)
        assertEquals(t0 + 145 * second, s.pools.getValue(fav).tracks.getValue(id(0)).exposureMs)
        assertEquals(45.0, credit(s, 0, sleep), 0.0)

        // The general default moves to partial, but saved history is reapplied only for an unrelated route.
        val policy = RoutingPolicy(RouteMode.NONE, RouteMode.PARTIAL, emptyList())
        val scope = HistoryScope(listOf(Route(sleep, gym)), 0, s.seq)
        val outcome = applied(s, Observation.PolicyChanged(t0 + 300 * second, policy, applyHistory = true, historyScope = scope))
        s = outcome.state
        assertEquals(listOf("policy_set", "history_applied"), outcome.transitions.map { it.type })
        assertEquals(45.0, credit(s, 0, fav), 0.0) // direct credit survives
        assertEquals(t0 + 145 * second, s.pools.getValue(fav).tracks.getValue(id(0)).exposureMs) // its own exposure, not an import
        assertEquals(ClaimStatus.OPEN, s.pools.getValue(fav).claims.getValue(id(0)).status)
        assertEquals(45.0, credit(s, 0, sleep), 0.0) // source facts never change
        assertEquals(0, s.sourceOrdinal) // two 45-second exposures on a 180-second track never qualify

        // Naming the route applies it: a partial import replaces the exposure time,
        // never adds credit and never closes the claim.
        s = applied(s, Observation.PolicyChanged(
            t0 + 400 * second, policy, applyHistory = true,
            historyScope = HistoryScope(listOf(Route(sleep, fav)), 0, s.seq),
        )).state
        assertEquals(t0 + 245 * second, s.pools.getValue(fav).tracks.getValue(id(0)).exposureMs)
        assertEquals(45.0, credit(s, 0, fav), 0.0)
        assertEquals(ClaimStatus.OPEN, s.pools.getValue(fav).claims.getValue(id(0)).status)

        // An omitted scope selects only routes whose effective mode changed: an unchanged policy moves nothing.
        s = applied(s, Observation.PolicyChanged(t0 + 500 * second, policy, applyHistory = true)).state
        assertEquals(t0 + 245 * second, s.pools.getValue(fav).tracks.getValue(id(0)).exposureMs)
        assertEquals(3, s.policyEpoch)
    }

    @Test
    fun historyCannotBeAppliedDuringAnOpenEncounterAndScopeNeedsTheBox() {
        var s = world(180.0)
        s = applied(s, start("e1")).state
        val policy = RoutingPolicy(RouteMode.NONE, RouteMode.FULL, emptyList())
        assertIs<TransitionResult.Refused>(reducer.apply(s, Observation.PolicyChanged(t0 + second, policy, applyHistory = true)))
        s = applied(s, end("e1", t0 + second)).state
        assertIs<TransitionResult.Refused>(
            reducer.apply(s, Observation.PolicyChanged(t0 + second, policy, historyScope = HistoryScope(emptyList(), 0, s.seq))),
        )
        val applied = applied(s, Observation.PolicyChanged(t0 + second, policy))
        assertEquals(1, applied.state.policyEpoch)
        assertNull(applied.state.pools.getValue(all).tracks.getValue(id(0)).lastListenMs) // future-only: nothing is reapplied
    }

    @Test
    fun thresholdsUseTheBinary64ExposureTolerance() {
        assertTrue(reachesThreshold(30.0 - 5e-10, 30.0))
        assertFalse(reachesThreshold(30.0 - 2e-9, 30.0))
        assertEquals(30.0, listenedThreshold(20.0), 0.0)
        assertEquals(80.0, listenedThreshold(160.0), 0.0)
        assertEquals(240.0, listenedThreshold(900.0), 0.0)
    }

    @Test
    fun aTapeMustCarryTheSupportedDrawVersionAndAKeyPerTrack() {
        val tape = DrawTape("recorded-integers-and-binary64-keys/1", mapOf(id(0) to mapOf(Lane.FLEXIBLE to 1.0)), listOf(), mapOf(id(0) to 0.5), emptyList(), emptyList())
        val snapshot = HistoryState.create(listOf(Track(id(0), "", "", 180.0)), listOf(PoolDeclaration(all, PoolKind.ALL_SONGS, listOf(id(0)))), RoutingPolicy.ISOLATED)
            .snapshotFor(all, t0)
        assertEquals(listOf(id(0)), DefaultShuffleEngine.generate(GenerationInput(snapshot, Method.CANDIDATE_B, GenerationUnitId("u")), tape).order)
        val missing = DrawTape(tape.drawsVersion, emptyMap(), listOf(), mapOf(id(0) to 0.5), emptyList(), emptyList())
        assertFails { DefaultShuffleEngine.generate(GenerationInput(snapshot, Method.CANDIDATE_B, GenerationUnitId("u")), missing) }
    }

    private fun assertFails(block: () -> Unit) {
        var failed = false
        try { block() } catch (e: Exception) { failed = true }
        assertTrue(failed, "the block was expected to fail")
    }

    private class MutableClock(var utc: Long) : Clock {
        override fun utcMillis(): Long = utc
        override fun monotonicMillis(): Long = utc
    }

    /** One track's listening state and claim inside a pool, as canonical text. */
    private fun trackState(state: HistoryState, pool: PoolId, track: TrackId): String =
        CanonicalJson.write(
            CanonicalJson.obj(
                "track" to state.pools.getValue(pool).tracks.getValue(track).toJson(),
                "claim" to state.pools.getValue(pool).claims[track]?.toJson(),
            ),
        )
}
