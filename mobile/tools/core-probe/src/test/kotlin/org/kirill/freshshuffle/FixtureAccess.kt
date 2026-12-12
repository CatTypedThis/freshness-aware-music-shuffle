package org.kirill.freshshuffle

import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.Paths

/*
 * Probe-only stand-in for the core's fixture access. The real project keeps this
 * in commonTest as a multiplatform expect/actual pair, which a plain Kotlin/JVM
 * project cannot compile, so this probe excludes that file and carries the JVM
 * implementation as plain objects. The code is the same as the core's
 * commonTest and jvmTest halves. The real :core:jvmTest remains the required
 * check.
 */
object Fixtures {
    const val VERSION: String = org.kirill.freshshuffle.model.Versions.FIXTURE
    const val EXPECTED_COUNT = 28

    fun text(fixtureId: String, fileName: String): String = FixtureFiles.read(fixtureId, fileName).decodeToString()
}

object FixtureFiles {
    private val ID = Regex("[a-z0-9][a-z0-9-]*")
    private val NAME = Regex("[a-z]+\\.json")
    private val fixtureRoot: Path = locateFixtureRoot()

    fun fixtureIds(): List<String> =
        Files.list(fixtureRoot).use { stream ->
            stream.filter { Files.isDirectory(it) }
                .map { it.fileName.toString() }
                .filter { ID.matches(it) }
                .sorted()
                .toList()
        }

    fun readIndex(): ByteArray = Files.readAllBytes(fixtureRoot.resolve("index.json").toRealPath())

    fun read(fixtureId: String, fileName: String): ByteArray {
        require(ID.matches(fixtureId)) { "not a fixture id: $fixtureId" }
        require(NAME.matches(fileName)) { "not a fixture file name: $fileName" }
        val path = fixtureRoot.resolve(fixtureId).resolve(fileName).toRealPath()
        require(path.startsWith(fixtureRoot)) { "fixture file escapes its root: $fileName" }
        return Files.readAllBytes(path)
    }

    private fun locateFixtureRoot(): Path {
        var dir: Path? = Paths.get("").toAbsolutePath()
        while (dir != null) {
            val candidate = dir.resolve("validation").resolve("fixtures").resolve("portable-v3")
            if (Files.isRegularFile(candidate.resolve("index.json"))) return candidate.toRealPath()
            dir = dir.parent
        }
        error("the committed fixture root validation/fixtures/portable-v3 was not found above the working directory")
    }
}
