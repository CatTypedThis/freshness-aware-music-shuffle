package org.kirill.freshshuffle.ui

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

/** The screen's own decisions: when Shuffle is offered, and which package is labelled. */
class PlayerStateTest {
    @Test
    fun shuffleIsOfferedOnlyWithAccessAndAPlayableView() {
        assertFalse(PlayerState().canShuffle(), "nothing has been scanned")
        assertFalse(PlayerState(permission = PermissionState.DENIED, scan = ScanDisplay(availableCount = 5)).canShuffle(), "denied access cannot play")
        assertFalse(PlayerState(permission = PermissionState.GRANTED).canShuffle(), "granted access with nothing available")
        assertTrue(PlayerState(permission = PermissionState.GRANTED, scan = ScanDisplay(availableCount = 1)).canShuffle())
    }

    @Test
    fun onlyTheTestbedPackageCarriesTheTestLabel() {
        assertNull(PlayerState.personal().testLabel)
        assertEquals(PlayerState.TESTBED_LABEL, PlayerState.testbed().testLabel)
    }

    @Test
    fun aFreshStateClaimsNoRecording() {
        val state = PlayerState()
        assertEquals(0.0, state.evidence.listeningSeconds, 0.0)
        assertEquals(0, state.evidence.openClaims + state.evidence.closedClaims)
        assertEquals("not exported", state.export.status)
    }
}
