package org.kirill.freshshuffle.playback

import kotlin.math.max
import kotlin.math.min

/**
 * Bounds a delivered interval by both the player's position and steady time.
 *
 * Position alone is not delivered time: a decoder may skip, a seek may jump,
 * a stall may leave the position still. Each interval is measured between two
 * boundaries and then reanchored, so nothing is counted twice. Steady time
 * comes from an injected clock; nothing here reads the wall clock.
 */
class DeliveryClock(private val monotonicMillis: () -> Long) {
    private var anchorPositionMs = 0L
    private var anchorMonotonicMs = 0L
    private var anchored = false

    /** Marks a boundary. Nothing before it can be counted later. */
    fun reanchor(positionMs: Long) {
        anchorPositionMs = positionMs
        anchorMonotonicMs = monotonicMillis()
        anchored = true
    }

    /**
     * Seconds delivered between the last boundary and [positionMs], never more
     * than steady time allows at [speed]. Across a discontinuity
     * ([continuous] false) a jump contributes zero.
     */
    fun deliveredSeconds(positionMs: Long, speed: Float, continuous: Boolean = true): Double {
        val fromPosition = anchorPositionMs
        val fromMonotonic = anchorMonotonicMs
        val wasAnchored = anchored
        reanchor(positionMs)
        if (!wasAnchored || !continuous || speed <= 0f) return 0.0
        val byPosition = (positionMs - fromPosition) / 1000.0
        // Callback latency: the earlier position was read a little before its steady reading.
        val byTime = (monotonicMillis() - fromMonotonic) / 1000.0 * speed + LATENCY_TOLERANCE_SECONDS
        return max(0.0, min(byPosition, max(0.0, byTime)))
    }

    private companion object {
        const val LATENCY_TOLERANCE_SECONDS = 0.050
    }
}
