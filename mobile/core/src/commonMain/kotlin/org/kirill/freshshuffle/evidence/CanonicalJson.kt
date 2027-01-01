package org.kirill.freshshuffle.evidence

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * Canonical JSON and small typed readers over a JSON tree.
 *
 * Canonical form: sorted keys, no insignificant whitespace, UTF-8, never NaN or
 * Infinity. Integers keep their exact literal; every other number is a binary64.
 * Kotlin and Python need not print a binary64 identically, so checksums are
 * taken over archived bytes and semantic agreement is compared separately.
 */
object CanonicalJson {
    private val json = Json { allowSpecialFloatingPointValues = false; ignoreUnknownKeys = true }
    private val INTEGER = Regex("-?(0|[1-9][0-9]*)")

    fun parse(text: String): JsonElement = json.parseToJsonElement(text)

    /** Parses only if the text is a JSON object. */
    fun parseObject(text: String): JsonObject = parse(text) as? JsonObject
        ?: throw JsonValueException("expected a JSON object")

    fun write(element: JsonElement): String {
        val out = StringBuilder()
        write(element, out)
        return out.toString()
    }

    fun digest(element: JsonElement): String = Sha256.hexUtf8(write(element))

    fun obj(vararg pairs: Pair<String, JsonElement?>): JsonObject {
        val map = LinkedHashMap<String, JsonElement>()
        for ((key, value) in pairs) map[key] = value ?: JsonNull
        return JsonObject(map)
    }

    fun obj(pairs: Iterable<Pair<String, JsonElement?>>): JsonObject = obj(*pairs.toList().toTypedArray())

    fun arr(items: Iterable<JsonElement>): JsonArray = JsonArray(items.toList())

    fun str(value: String): JsonPrimitive = JsonPrimitive(value)
    fun num(value: Int): JsonPrimitive = JsonPrimitive(value)
    fun num(value: Long): JsonPrimitive = JsonPrimitive(value)
    fun num(value: Boolean): JsonPrimitive = JsonPrimitive(value)
    fun num(value: Double): JsonPrimitive {
        require(value.isFinite()) { "a canonical number cannot be NaN or infinite" }
        return JsonPrimitive(value)
    }

    /** True when the literal is an integer (no fraction, no exponent). */
    fun isIntegerLiteral(primitive: JsonPrimitive): Boolean =
        !primitive.isString && INTEGER.matches(primitive.content)

    private fun write(element: JsonElement, out: StringBuilder) {
        when (element) {
            is JsonNull -> out.append("null")
            is JsonPrimitive -> if (element.isString) writeString(element.content, out) else out.append(number(element.content))
            is JsonArray -> {
                out.append('[')
                element.forEachIndexed { i, item -> if (i > 0) out.append(','); write(item, out) }
                out.append(']')
            }
            is JsonObject -> {
                out.append('{')
                var first = true
                for (key in element.keys.sorted()) {
                    if (!first) out.append(',')
                    first = false
                    writeString(key, out)
                    out.append(':')
                    write(element.getValue(key), out)
                }
                out.append('}')
            }
        }
    }

    private fun number(literal: String): String {
        if (INTEGER.matches(literal) || literal == "true" || literal == "false") return literal
        val value = literal.toDouble()
        require(value.isFinite()) { "a canonical number cannot be NaN or infinite" }
        return value.toString()
    }

    private fun writeString(text: String, out: StringBuilder) {
        out.append('"')
        for (ch in text) {
            when (ch) {
                '"' -> out.append("\\\"")
                '\\' -> out.append("\\\\")
                '\n' -> out.append("\\n")
                '\r' -> out.append("\\r")
                '\t' -> out.append("\\t")
                '\b' -> out.append("\\b")
                '\u000C' -> out.append("\\f")
                else -> if (ch < ' ') out.append("\\u").append(ch.code.toString(16).padStart(4, '0')) else out.append(ch)
            }
        }
        out.append('"')
    }
}

class JsonValueException(message: String) : RuntimeException(message)

/** The text of a JSON string. */
fun asText(element: JsonElement): String =
    (element as? JsonPrimitive)?.takeIf { it.isString }?.content ?: throw JsonValueException("a JSON string was expected")

/** Every item of a JSON array as text. */
fun textList(array: JsonArray): List<String> = array.map { asText(it) }

/** Typed reads of one JSON object; every failure names the key. */
class JsonReader(private val value: JsonObject) {
    val keys: Set<String> get() = value.keys

    fun has(key: String): Boolean = value.containsKey(key) && value[key] !is JsonNull

    fun element(key: String): JsonElement = value[key] ?: throw JsonValueException("missing key $key")

    fun obj(key: String): JsonObject = element(key) as? JsonObject ?: throw JsonValueException("$key must be an object")

    fun arr(key: String): JsonArray = element(key) as? JsonArray ?: throw JsonValueException("$key must be an array")

    /**
     * The array at [key], or empty when the key is absent: the reference reads
     * an optional list as `a.get(key, [])`. A present null is still not an array.
     */
    fun arrOrEmpty(key: String): JsonArray = if (!value.containsKey(key)) JsonArray(emptyList()) else arr(key)

    fun str(key: String): String = strOrNull(key) ?: throw JsonValueException("$key must be a string")

    fun strOrNull(key: String): String? {
        val e = value[key] ?: return null
        if (e is JsonNull) return null
        return (e as? JsonPrimitive)?.takeIf { it.isString }?.content
    }

    fun int(key: String): Int = intOrNull(key) ?: throw JsonValueException("$key must be an integer")

    fun intOrNull(key: String): Int? {
        val e = value[key] ?: return null
        if (e is JsonNull) return null
        val p = e as? JsonPrimitive ?: throw JsonValueException("$key must be an integer")
        if (p.isString || !CanonicalJson.isIntegerLiteral(p)) throw JsonValueException("$key must be an integer")
        val asLong = p.content.toLongOrNull() ?: throw JsonValueException("$key is not an integer")
        if (asLong < Int.MIN_VALUE || asLong > Int.MAX_VALUE) throw JsonValueException("$key is out of integer range")
        return asLong.toInt()
    }

    fun long(key: String): Long = longOrNull(key) ?: throw JsonValueException("$key must be an integer")

    fun longOrNull(key: String): Long? {
        val e = value[key] ?: return null
        if (e is JsonNull) return null
        val p = e as? JsonPrimitive ?: throw JsonValueException("$key must be an integer")
        if (p.isString || !CanonicalJson.isIntegerLiteral(p)) throw JsonValueException("$key must be an integer")
        return p.content.toLongOrNull() ?: throw JsonValueException("$key is out of 64-bit integer range")
    }

    fun double(key: String): Double = doubleOrNull(key) ?: throw JsonValueException("$key must be a number")

    fun doubleOrNull(key: String): Double? {
        val e = value[key] ?: return null
        if (e is JsonNull) return null
        val p = e as? JsonPrimitive ?: throw JsonValueException("$key must be a number")
        if (p.isString) throw JsonValueException("$key must be a number")
        return p.content.toDoubleOrNull()?.takeIf { it.isFinite() } ?: throw JsonValueException("$key is not a finite number")
    }

    fun bool(key: String): Boolean = boolOrNull(key) ?: throw JsonValueException("$key must be a boolean")

    fun boolOrNull(key: String): Boolean? {
        val e = value[key] ?: return null
        if (e is JsonNull) return null
        val p = e as? JsonPrimitive ?: throw JsonValueException("$key must be a boolean")
        if (p.isString) throw JsonValueException("$key must be a boolean")
        return when (p.content) {
            "true" -> true
            "false" -> false
            else -> throw JsonValueException("$key must be a boolean")
        }
    }
}

/** A JSON tree compared structurally: numbers within a tolerance, everything else exact. */
object JsonCompare {
    data class Difference(val path: String, val expected: String?, val actual: String?)

    fun compare(
        expected: JsonElement?,
        actual: JsonElement?,
        tolerance: Double,
        path: String = "$",
        out: MutableList<Difference>,
    ) {
        when {
            isBooleanOrNull(expected) || isBooleanOrNull(actual) -> {
                if (expected != actual) out += Difference(path, render(expected), render(actual))
            }
            isString(expected) || isString(actual) -> {
                if (expected != actual) out += Difference(path, render(expected), render(actual))
            }
            expected is JsonPrimitive && actual is JsonPrimitive -> {
                val a = expected.content.toDouble()
                val b = actual.content.toDouble()
                if (kotlin.math.abs(a - b) > tolerance) out += Difference(path, render(expected), render(actual))
            }
            expected is JsonObject && actual is JsonObject -> {
                if (expected.keys != actual.keys) {
                    out += Difference(path, expected.keys.sorted().joinToString(","), actual.keys.sorted().joinToString(","))
                }
                for (key in expected.keys.intersect(actual.keys)) {
                    compare(expected.getValue(key), actual.getValue(key), tolerance, "$path.$key", out)
                }
            }
            expected is JsonArray && actual is JsonArray -> {
                if (expected.size != actual.size) out += Difference(path, "len ${expected.size}", "len ${actual.size}")
                for (i in 0 until minOf(expected.size, actual.size)) {
                    compare(expected[i], actual[i], tolerance, "$path[$i]", out)
                }
            }
            else -> if (expected != actual) out += Difference(path, render(expected), render(actual))
        }
    }

    private fun isString(e: JsonElement?): Boolean = e is JsonPrimitive && e.isString

    private fun isBooleanOrNull(e: JsonElement?): Boolean =
        e is JsonNull || (e is JsonPrimitive && !e.isString && (e.content == "true" || e.content == "false"))

    private fun render(e: JsonElement?): String? = e?.let { CanonicalJson.write(it) }
}
