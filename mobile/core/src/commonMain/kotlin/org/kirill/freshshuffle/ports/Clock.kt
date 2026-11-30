package org.kirill.freshshuffle.ports

/*
 * Injected time. Nothing in the core reads a system clock.
 */

/** Wall time and steady time come from the host; tests and replay supply their own. */
interface Clock {
    /** Wall-clock UTC milliseconds. It can jump; the history clock never follows it backwards. */
    fun utcMillis(): Long

    /** Milliseconds since an arbitrary origin, steady within one run. Reanchor after a restart. */
    fun monotonicMillis(): Long
}

/** One observed wall-clock rollback. The observed time is kept as it was seen. */
data class ClockAnomaly(val observedUtcMs: Long, val logicalMs: Long, val monotonicMs: Long)

/**
 * The logical history clock: UTC clamped so it never runs backwards. A
 * rollback cannot create negative elapsed playback or rejuvenate history; it
 * is recorded instead, and the observed wall time is not falsified.
 */
class HistoryClock(private val clock: Clock, initialLogicalMs: Long = 0L) {
    /** The time the next observation is stamped with. */
    var logicalMs: Long = initialLogicalMs
        private set

    private val anomalyLog = ArrayList<ClockAnomaly>()

    val anomalies: List<ClockAnomaly> get() = anomalyLog

    /** Reads the wall clock and returns the logical time to stamp now. */
    fun observe(): Long {
        val utc = clock.utcMillis()
        if (utc < logicalMs) {
            anomalyLog += ClockAnomaly(utc, logicalMs, clock.monotonicMillis())
            return logicalMs
        }
        logicalMs = utc
        return utc
    }
}
