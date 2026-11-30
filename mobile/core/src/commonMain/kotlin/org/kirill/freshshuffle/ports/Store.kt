package org.kirill.freshshuffle.ports

import kotlinx.serialization.json.JsonObject
import org.kirill.freshshuffle.evidence.EventEnvelope

/*
 * The store port: one ordered journal plus derived state, published in
 * transactions. Derived rows are rebuildable; source facts are immutable.
 */

/** An immutable attachment (queue inputs, a draw tape) referenced by a commit after it was materialized and verified. */
class AttachmentReference(
    val attachmentId: String,
    val kind: String,
    val sha256: String,
    val bytes: Long,
)

/** Journal events, derived state, queue changes and attachment references, published together or not at all. */
class CommitBatch(
    val events: List<EventEnvelope>,
    /** The complete derived history state, when this commit changed it. */
    val historyJson: JsonObject? = null,
    /** The active queue and position, when this commit changed them. */
    val queue: QueueSnapshot? = null,
    val attachments: List<AttachmentReference> = emptyList(),
)

sealed interface CommitResult {
    data class Committed(val revision: Long) : CommitResult

    /** The stored revision moved on; stale work is refused without partial publication. */
    data class Stale(val expectedRevision: Long, val actualRevision: Long) : CommitResult

    data class Failed(val reason: String) : CommitResult
}

class AttachmentContent(val reference: AttachmentReference, val bytes: ByteArray)

/** One consistent view of the journal, the state and the attachments, taken in a single transaction. */
class ConsistentSnapshot(
    val revision: Long,
    val events: List<EventEnvelope>,
    val historyJson: JsonObject,
    val queue: QueueSnapshot?,
    val attachments: List<AttachmentContent>,
)

interface Store {
    /** Publishes a batch only when the stored revision still equals [expectedRevision]. */
    suspend fun commit(expectedRevision: Long, batch: CommitBatch): CommitResult

    suspend fun snapshotForExport(): ConsistentSnapshot
}
