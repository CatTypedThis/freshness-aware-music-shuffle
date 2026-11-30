package org.kirill.freshshuffle

/*
 * The committed portable fixtures (validation/fixtures/portable-v3) are the
 * contract this port consumes. They are read as they are: never regenerated,
 * never rewritten from this implementation.
 */

/** Fixture access; every target supplies its own file access. */
expect object FixtureFiles {
    /** Ids of the committed fixtures, sorted. */
    fun fixtureIds(): List<String>

    /** The bytes of the committed hash index, index.json. */
    fun readIndex(): ByteArray

    /** The bytes of one committed fixture file. A name that is not a fixture file is rejected. */
    fun read(fixtureId: String, fileName: String): ByteArray
}

object Fixtures {
    const val VERSION: String = org.kirill.freshshuffle.model.Versions.FIXTURE
    const val EXPECTED_COUNT = 28

    fun text(fixtureId: String, fileName: String): String = FixtureFiles.read(fixtureId, fileName).decodeToString()
}
