package org.kirill.freshshuffle.storage

import org.kirill.freshshuffle.evidence.Sha256
import org.kirill.freshshuffle.ports.AttachmentContent
import org.kirill.freshshuffle.ports.AttachmentReference
import java.io.File
import java.io.FileOutputStream
import java.io.IOException

/**
 * Immutable, checksum-addressed attachments: a queue's frozen input, its draw
 * tape and its result. Bytes are materialized in a temporary file, verified,
 * renamed into place and only then referenced by a committed row. A crash
 * between rename and commit leaves an orphan, which [sweepOrphans] removes.
 *
 * Attachments live in the app's private files directory, never in a media or
 * shared location, and hold no audio and no ordinary path.
 */
class SnapshotStore(private val root: File, private val temporary: File) {

    init {
        root.mkdirs()
        temporary.mkdirs()
    }

    fun directory(): File = root

    /** Writes [bytes] to a temporary file and verifies it; returns the reference to commit. */
    @Throws(IOException::class)
    fun materialize(attachmentId: String, kind: String, bytes: ByteArray): AttachmentReference {
        val digest = Sha256.hex(bytes)
        val staging = File(temporary, "$attachmentId.part")
        FileOutputStream(staging).use { out ->
            out.write(bytes)
            out.fd.sync()
        }
        if (Sha256.hex(staging.readBytes()) != digest) {
            staging.delete()
            throw IOException("the staged attachment $attachmentId does not verify")
        }
        val final = fileFor(digest)
        if (!final.exists()) {
            if (!staging.renameTo(final)) {
                staging.delete()
                throw IOException("the attachment $attachmentId could not be moved into place")
            }
        } else {
            staging.delete() // identical content is already addressed by this digest
        }
        return AttachmentReference(attachmentId, kind, digest, bytes.size.toLong())
    }

    fun fileFor(digest: String): File = File(root, "$digest.json")

    fun read(reference: AttachmentReference): ByteArray? {
        val file = fileFor(reference.sha256)
        if (!file.isFile) return null
        val bytes = file.readBytes()
        return if (bytes.size.toLong() == reference.bytes && Sha256.hex(bytes) == reference.sha256) bytes else null
    }

    /** Reads every reference, or returns null when one is missing or fails its checksum. */
    fun readAll(references: List<AttachmentReference>): List<AttachmentContent>? =
        references.map { reference -> read(reference)?.let { AttachmentContent(reference, it) } ?: return null }

    /** Removes temporary leftovers and files no committed row references. Returns what was removed. */
    fun sweepOrphans(referenced: Set<String>): List<String> {
        val removed = ArrayList<String>()
        temporary.listFiles()?.forEach { if (it.isFile && it.delete()) removed += it.name }
        root.listFiles()?.forEach { file ->
            val digest = file.name.removeSuffix(".json")
            if (file.isFile && file.name.endsWith(".json") && digest !in referenced && file.delete()) removed += file.name
        }
        return removed
    }
}
