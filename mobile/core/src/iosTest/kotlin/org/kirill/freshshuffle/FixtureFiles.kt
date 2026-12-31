package org.kirill.freshshuffle

/**
 * iOS reads the same committed files through Foundation. It has not been
 * compiled or run: Windows cannot prove Apple compilation, so this stays
 * unverified until a Mac host runs it.
 */
actual object FixtureFiles {
    private const val UNVERIFIED = "fixture file access for iOS is unverified until it runs on a Mac host"

    actual fun fixtureIds(): List<String> = throw NotImplementedError(UNVERIFIED)

    actual fun readIndex(): ByteArray = throw NotImplementedError(UNVERIFIED)

    actual fun read(fixtureId: String, fileName: String): ByteArray = throw NotImplementedError(UNVERIFIED)
}
