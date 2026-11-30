package org.kirill.freshshuffle

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.kirill.freshshuffle.evidence.CanonicalJson
import org.kirill.freshshuffle.evidence.Sha256
import org.kirill.freshshuffle.model.GenerationUnitId
import org.kirill.freshshuffle.model.Method
import org.kirill.freshshuffle.model.PoolId
import org.kirill.freshshuffle.model.Preference
import org.kirill.freshshuffle.model.Track
import org.kirill.freshshuffle.model.TrackId
import org.kirill.freshshuffle.shuffle.Binary64Hex
import org.kirill.freshshuffle.shuffle.DefaultShuffleEngine
import org.kirill.freshshuffle.shuffle.DrawAllocation
import org.kirill.freshshuffle.shuffle.DrawStream
import org.kirill.freshshuffle.shuffle.DrawTape
import org.kirill.freshshuffle.shuffle.GenerationInput
import org.kirill.freshshuffle.shuffle.generateWithRuntimeDraws
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

private fun id(index: Int): TrackId = TrackId("t" + index.toString().padStart(4, '0'))

/**
 * Portable action/input/tape conformance (android-execution/1 section 6,
 * R-SHUFFLE parity and R-HISTORY routing): the committed fixtures are the
 * contract, read as they are and compared exactly.
 */
class PortableFixtureTest {
    @Test
    fun everyCommittedFixtureReplaysExactly() {
        val reports = FixtureFiles.fixtureIds().map { FixtureReplay.run(it) }
        assertTrue(reports.isNotEmpty(), "no committed fixtures were found")
        val failed = reports.filter { !it.ok }
        assertTrue(failed.isEmpty(), failed.joinToString("\n") { it.summary() })
    }

    @Test
    fun theCommittedSetIsTheReviewedTwentyEightIncludingScopedHistory() {
        val ids = FixtureFiles.fixtureIds()
        assertEquals(Fixtures.EXPECTED_COUNT, ids.size, "ids: $ids")
        assertEquals(FixtureReplay.index().keys.sorted(), ids)
        // The scoped saved-history supplement is what this port must consume; the older all_routes reading is not ported.
        assertTrue("scoped-history-epochs" in ids && "scoped-history-credit" in ids)
    }

    @Test
    fun everyFixtureMatchesItsHashIndex() {
        val problems = FixtureFiles.fixtureIds().flatMap { FixtureReplay.hashIndexDifferences(it) }
        assertTrue(problems.isEmpty(), problems.joinToString("\n"))
    }

    @Test
    fun anEditedDrawNoLongerMatchesTheRecordedQueue() {
        // Without this, a replay that ignores its tape would still "pass".
        val report = FixtureReplay.run("methods-default") { name ->
            if (name != "tape.json") return@run null
            val tape = CanonicalJson.parseObject(Fixtures.text("methods-default", "tape.json")).toMutableMap()
            val units = (tape.getValue("units") as JsonObject).toMutableMap()
            val unit = (units.getValue("md-weights_only") as JsonObject).toMutableMap()
            val keys = (unit.getValue("race_keys") as JsonObject).toMutableMap()
            val first = (keys.getValue("t0000") as JsonObject).toMutableMap()
            first["flexible"] = JsonPrimitive("0x1.0000000000000p-40") // an implausibly early rank
            keys["t0000"] = JsonObject(first)
            unit["race_keys"] = JsonObject(keys)
            units["md-weights_only"] = JsonObject(unit)
            tape["units"] = JsonObject(units)
            CanonicalJson.write(JsonObject(tape))
        }
        assertFalse(report.ok, "an edited draw must change the replayed queue")
        assertTrue(report.differences.any { it.path.startsWith("md-weights_only.order") }, report.summary())
    }

    @Test
    fun anUnknownContractVersionIsUnsupportedNeverSkipped() {
        val edited = CanonicalJson.parseObject(Fixtures.text("routing-none", "input.json")).toMutableMap()
        edited["listening_version"] = JsonPrimitive("listening/999")
        val report = FixtureReplay.run("routing-none") { name ->
            if (name == "input.json") CanonicalJson.write(JsonObject(edited)) else null
        }
        assertFalse(report.ok)
        assertEquals(0, report.actions, "an unsupported fixture must not apply any action")
        assertTrue(report.differences.any { it.path == "input.listening_version" })
    }

    @Test
    fun sha256AgreesWithTheReferenceVectors() {
        assertEquals("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", Sha256.hexUtf8(""))
        assertEquals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", Sha256.hexUtf8("abc"))
        assertEquals("d5e285683cd4efc02d021a5c62014694958901005d6f71e89e0989fac77e4072", Sha256.hexUtf8("x".repeat(55)))
        assertEquals("04c26261370ee7541549d16dee320c723e3fd14671e66a099afe0a377c16888e", Sha256.hexUtf8("x".repeat(56)))
        assertEquals("7ce100971f64e7001e8fe5a51973ecdfe1ced42befe7ee8d5fd6219506b5393c", Sha256.hexUtf8("x".repeat(64)))
        assertEquals("41edece42d63e8d9bf515a9ba6932e1c20cbc9f5a5d134645adb5db1b9737ea3", Sha256.hexUtf8("a".repeat(1000)))
    }

    @Test
    fun theDrawStreamMatchesTheRecordedHashUniforms() {
        // validation/draws.py: a 53-bit uniform from SHA-256 over length-prefixed UTF-8 fields.
        assertEquals("d04b72a650ce0f8ce4963330a53ee2832733d2baeffff3c1d8e256cca096d120", Sha256.hex(DrawStream.digest("abc")))
        assertEquals(0.03786368623645153, DrawStream.uniform("av-snapshot-seeds/1", "av3-m1-fixtures", "m1-fixture", "race-ties", "candidate_b", "rt-b", "race", "flexible", "t0000"))
        assertEquals(0.026950483332792707, DrawStream.uniform("phone-runtime-sha256-53/1", "install-7f3a", "epoch-01", "unit-0001", "candidate_b", "race", "flexible", "t0000"))
    }

    @Test
    fun binary64HexRoundTripsPythonsFloatHex() {
        val vectors = listOf(
            0.5 to "0x1.0000000000000p-1", 1.0 to "0x1.0000000000000p+0", 1e-300 to "0x1.56e1fc2f8f359p-997",
            0.9999999999999999 to "0x1.fffffffffffffp-1", 0.1 to "0x1.999999999999ap-4",
            3.3333333333333335e-05 to "0x1.179ec9cbd821ep-15", 5e-324 to "0x0.0000000000001p-1022",
            2.2250738585072014e-308 to "0x1.0000000000000p-1022", 1460.0 to "0x1.6d00000000000p+10",
            0.0 to "0x0.0p+0", 1e22 to "0x1.0f0cf064dd592p+73", 123456789.12345679 to "0x1.d6f34547e6b75p+26",
        )
        for ((value, hex) in vectors) {
            assertEquals(hex, Binary64Hex.format(value), "format $value")
            val bits = value.toRawBits()
            assertEquals(bits, Binary64Hex.parse(hex).toRawBits(), "parse $hex")
        }
        assertEquals((-0.0).toRawBits(), Binary64Hex.parse("-0x0.0p+0").toRawBits())
    }

    @Test
    fun theCanonicalOrderDigestCoversOnlyIdentifiers() {
        val expected = "d58b6e8ddbd88a08a6e3409bf40f5e303ab2d09727e99f308aa9e32e7d9950e5"
        assertEquals(
            expected,
            CanonicalJson.digest(CanonicalJson.obj(
                "method" to CanonicalJson.str("candidate_a"), "algorithm_version" to CanonicalJson.str("shuffle/2"),
                "unit_id" to CanonicalJson.str("rn-a"), "order" to CanonicalJson.arr(listOf(CanonicalJson.str("t0000"), CanonicalJson.str("t0001"))),
            )),
        )
    }

    @Test
    fun aRetainedRuntimeTapeReplaysItsQueueExactly() {
        // The phone runtime draws its own keys; once retained as hex, the same queue must come back bit for bit.
        val tracks = (0 until 40).map { Track(id(it), "artist${it % 5}", "album${it / 4}", 200.0 + it, Preference.entries[it % 4]) }
        val ids = tracks.map { it.trackId }
        val state = org.kirill.freshshuffle.history.HistoryState.create(
            tracks, listOf(org.kirill.freshshuffle.model.PoolDeclaration(PoolId("all"), org.kirill.freshshuffle.model.PoolKind.ALL_SONGS, ids)),
            org.kirill.freshshuffle.model.RoutingPolicy.ISOLATED,
        )
        val snapshot = state.snapshotFor(PoolId("all"), 1_700_000_000_000L)
        val allocation = DrawAllocation("install", "epoch", GenerationUnitId("unit-1"), Method.CANDIDATE_B)
        val first = generateWithRuntimeDraws(snapshot, Method.CANDIDATE_B, GenerationUnitId("unit-1"), allocation)
        val again = generateWithRuntimeDraws(snapshot, Method.CANDIDATE_B, GenerationUnitId("unit-1"), allocation)
        assertEquals(first.result.order, again.result.order)
        assertEquals(first.result.digest, again.result.digest)

        val restored = DrawTape.fromJson(JsonObject(first.tape.toJson()))
        val replayed = DefaultShuffleEngine.generate(GenerationInput(snapshot, Method.CANDIDATE_B, GenerationUnitId("unit-1")), restored)
        assertEquals(first.result.order, replayed.order)
        assertEquals(first.result.digest, replayed.digest)
        // 40 tracks: the first reservation block is positions 1..30, the second 31..40.
        assertTrue(first.tape.fisherYates.size == 39 && first.tape.reservedFirst.size == 30 && first.tape.reservedSecond.size == 10)
        // A different allocation is a different unit: it must not reuse the first unit's draws.
        val other = generateWithRuntimeDraws(snapshot, Method.CANDIDATE_B, GenerationUnitId("unit-2"), allocation.copy(unitId = GenerationUnitId("unit-2")))
        assertTrue(first.tape.raceKeys.getValue(ids[0]) != other.tape.raceKeys.getValue(ids[0]))
    }
}
