package org.kirill.freshshuffle.ports

import org.kirill.freshshuffle.history.QueueEntry
import org.kirill.freshshuffle.model.PoolId
import kotlinx.serialization.json.JsonObject

/*
 * The player port. The service owns the real player; the core only hands it
 * committed queues. The player never applies a shuffle of its own.
 */

/** The active queue as persisted: its immutable order, the position and the revision it was published under. */
data class QueueSnapshot(
    val queueId: String,
    val poolId: PoolId,
    val method: String,
    val unitId: String,
    val generationDigest: String,
    val entries: List<QueueEntry>,
    val position: Int,
    /** Position inside the entry at [position], so a restart resumes paused where it stopped. */
    val positionMs: Long = 0L,
    val revision: Long,
    val algorithmConfig: JsonObject,
)

interface Player {
    /**
     * Hands a committed order to the player. Store success is required before
     * this is called. [startPaused] is true after a restart: audio resumes only
     * on an explicit user or system action.
     */
    suspend fun activateCommittedQueue(queue: QueueSnapshot, startPaused: Boolean)
}
