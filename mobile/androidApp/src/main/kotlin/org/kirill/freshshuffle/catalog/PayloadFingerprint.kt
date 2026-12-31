@file:OptIn(UnstableApi::class)

package org.kirill.freshshuffle.catalog

import androidx.annotation.OptIn
import android.net.Uri
import androidx.media3.common.C
import androidx.media3.common.Format
import androidx.media3.common.util.ParsableByteArray
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DataSource
import androidx.media3.datasource.DataSpec
import androidx.media3.extractor.DefaultExtractorInput
import androidx.media3.extractor.Extractor
import androidx.media3.extractor.ExtractorOutput
import androidx.media3.extractor.Mp3Extractor
import androidx.media3.extractor.SeekMap
import androidx.media3.extractor.TrackOutput
import org.kirill.freshshuffle.evidence.Sha256
import org.kirill.freshshuffle.model.Versions
import java.io.ByteArrayOutputStream

/**
 * audio-payload/1: the fingerprint of what a decoder needs, without mutable
 * tags, artwork, paths or container offsets.
 *
 * Ticket 19 proves one path, MP3: MPEG audio frames exactly as Media3's
 * extractor reads them, each sample length-delimited in order, under a recipe
 * name that carries the extractor and its version. An incompatible recipe
 * never compares equal. Other formats arrive with ticket 20.
 */
object PayloadFingerprint {
    const val VERSION: String = Versions.AUDIO_PAYLOAD_FINGERPRINT

    /** The MP3 recipe identity. Change any part of it and the fingerprints change with it. */
    const val MP3_RECIPE = "mp3/mpeg-frames/extractor=androidx.media3.extractor.Mp3Extractor/1.11.1/$VERSION"

    /**
     * Whole-file SHA-256: the unchanged-byte fast path. It is never the
     * strategy for a tag edit, which changes the bytes but not the audio.
     */
    fun fileSha256(source: DataSource, uri: Uri): String {
        val dataSpec = DataSpec.Builder().setUri(uri).build()
        val digest = java.security.MessageDigest.getInstance("SHA-256")
        read(source, dataSpec) { buffer, length -> digest.update(buffer, 0, length) }
        return Sha256.formatHex(digest.digest())
    }

    /**
     * The audio payload of an MP3, or null when the container is not readable
     * as MPEG audio frames. Failure is reported, never replaced by a guess
     * from metadata.
     */
    fun mp3(source: DataSource, uri: Uri): String? {
        val dataSpec = DataSpec.Builder().setUri(uri).build()
        val digest = java.security.MessageDigest.getInstance("SHA-256")
        digest.update((MP3_RECIPE + "\n").encodeToByteArray())
        var opened = false
        try {
            val length = source.open(dataSpec)
            opened = true
            val input = DefaultExtractorInput(source, dataSpec, length)
            val output = HashingOutput(digest)
            val extractor = Mp3Extractor(0)
            extractor.init(output)
            if (extractor.extract(input, output) != Extractor.RESULT_END_OF_INPUT) return null
            return Sha256.formatHex(digest.digest())
        } catch (e: Exception) {
            return null
        } finally {
            if (opened) try { source.close() } catch (e: Exception) { /* the stream was already failing */ }
        }
    }

    private fun read(source: DataSource, dataSpec: DataSpec, consume: (ByteArray, Int) -> Unit) {
        source.open(dataSpec)
        try {
            val buffer = ByteArray(64 * 1024)
            while (true) {
                val length = source.read(buffer, 0, buffer.size)
                if (length == C.RESULT_END_OF_INPUT) break
                if (length > 0) consume(buffer, length)
            }
        } finally {
            source.close()
        }
    }

    /**
     * Collects the audio track's format initialization and samples into a
     * digest: [u32 length][bytes] per sample, in decoder order.
     */
    private class HashingOutput(private val digest: java.security.MessageDigest) : ExtractorOutput {
        private val pending = ByteArrayOutputStream()
        private val track = HashTrack()

        override fun track(id: Int, type: Int): TrackOutput = track

        override fun endTracks() = Unit

        override fun seekMap(seekMap: SeekMap?) = Unit

        private fun lengthPrefixed(bytes: ByteArray, offset: Int, length: Int) {
            digest.update(byteArrayOf((length ushr 24).toByte(), (length ushr 16).toByte(), (length ushr 8).toByte(), length.toByte()))
            digest.update(bytes, offset, length)
        }

        private inner class HashTrack : TrackOutput {
            override fun durationUs(durationUs: Long) = Unit

            override fun format(format: Format) {
                // Decoder-essential initialization. MP3 needs none: its frame headers are samples.
                format.sampleMimeType?.let { mime ->
                    val bytes = mime.encodeToByteArray()
                    lengthPrefixed(bytes, 0, bytes.size)
                }
                for (data in format.initializationData) lengthPrefixed(data, 0, data.size)
            }

            override fun sampleData(data: ParsableByteArray, length: Int, part: Int) {
                val bytes = ByteArray(length)
                data.readBytes(bytes, 0, length)
                pending.write(bytes)
            }

            override fun sampleData(input: androidx.media3.extractor.ExtractorInput, length: Int, allowEndOfInput: Boolean, part: Int): Int {
                val bytes = ByteArray(length)
                val read = input.read(bytes, 0, length)
                if (read > 0) pending.write(bytes, 0, read)
                return if (read == C.RESULT_END_OF_INPUT) C.RESULT_END_OF_INPUT else read
            }

            override fun sampleMetadata(timeUs: Long, flags: Int, size: Int, offset: Int, cryptoData: androidx.media3.extractor.TrackOutput.CryptoData?) {
                // For MPEG audio the extractor reports one sample per frame, so the
                // bytes gathered since the previous sample are exactly this one.
                val gathered = pending.toByteArray()
                if (gathered.size < size) return
                lengthPrefixed(gathered, gathered.size - size, size)
                pending.reset()
            }
        }
    }
}
