package org.kirill.freshshuffle

import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.Paths

/**
 * Reads the committed fixtures from the repository through their canonical
 * path. Only files below validation/fixtures/portable-v3 are reachable from
 * here, so no genuine store (prototype/data) can be opened by a fixture read.
 */
actual object FixtureFiles {
    private val ID = Regex("[a-z0-9][a-z0-9-]*")
    private val NAME = Regex("[a-z]+\\.json")
    private val fixtureRoot: Path = locateFixtureRoot()

    actual fun fixtureIds(): List<String> =
        Files.list(fixtureRoot).use { stream ->
            stream.filter { Files.isDirectory(it) }
                .map { it.fileName.toString() }
                .filter { ID.matches(it) }
                .sorted()
                .toList()
        }

    actual fun readIndex(): ByteArray = Files.readAllBytes(fixtureRoot.resolve("index.json").toRealPath())

    actual fun read(fixtureId: String, fileName: String): ByteArray {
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
