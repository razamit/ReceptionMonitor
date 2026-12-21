package com.rzailabs.receptionmonitor.model

import com.networknt.schema.InputFormat
import com.networknt.schema.Schema
import com.networknt.schema.SchemaLocation
import com.networknt.schema.SchemaRegistry
import com.networknt.schema.SpecificationVersion
import java.io.File
import java.math.BigDecimal
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/** Loads the shared v1 schemas and fixtures from the repo's schema/ folder. */
object ContractSchemas {

    val schemaDir: File = File(
        System.getProperty("schemaDir") ?: error("schemaDir system property not set"),
    )

    val fixtureDir: File = File(schemaDir, "fixtures/v1")

    private val registry: SchemaRegistry by lazy {
        val docs = File(schemaDir, "v1").listFiles { f -> f.name.endsWith(".schema.json") }!!
            .associate { file -> "urn:receptionmonitor:v1:${file.name.removeSuffix(".schema.json")}" to file.readText() }
        SchemaRegistry.withDefaultDialect(SpecificationVersion.DRAFT_2020_12) { it.schemas(docs) }
    }

    private val cache = HashMap<String, Schema>()

    @Synchronized
    fun schema(kind: String): Schema = cache.getOrPut(kind) {
        registry.getSchema(SchemaLocation.of("urn:receptionmonitor:v1:$kind"))
    }

    /** Errors as "keyword at path: message" strings; empty when the JSON is valid. */
    fun errors(kind: String, json: String): List<String> =
        schema(kind).validate(json, InputFormat.JSON).map { "${it.keyword} at ${it.instanceLocation}: ${it.message}" }

    fun fixtures(kind: String, valid: Boolean): List<File> =
        File(fixtureDir, "$kind/${if (valid) "valid" else "invalid"}")
            .listFiles { f -> f.name.endsWith(".json") && !f.name.startsWith("_") }!!
            .sortedBy { it.name }

    /**
     * Structural equality where numbers compare by value, so 12 and 12.0 are equal.
     * Returns a description of the first difference, or null.
     */
    fun difference(expected: JsonElement, actual: JsonElement, path: String = ""): String? = when {
        expected is JsonObject && actual is JsonObject ->
            if (expected.keys != actual.keys) "$path: keys ${expected.keys} vs ${actual.keys}"
            else expected.keys.firstNotNullOfOrNull { difference(expected[it]!!, actual[it]!!, "$path/$it") }
        expected is JsonArray && actual is JsonArray ->
            if (expected.size != actual.size) "$path: size ${expected.size} vs ${actual.size}"
            else expected.indices.firstNotNullOfOrNull { difference(expected[it], actual[it], "$path/$it") }
        expected is JsonNull || actual is JsonNull ->
            if (expected == actual) null else "$path: $expected vs $actual"
        expected is JsonPrimitive && actual is JsonPrimitive -> when {
            expected.isString || actual.isString ->
                if (expected == actual) null else "$path: $expected vs $actual"
            expected.content.toBigDecimalOrNull() != null && actual.content.toBigDecimalOrNull() != null ->
                if (BigDecimal(expected.content).compareTo(BigDecimal(actual.content)) == 0) null
                else "$path: ${expected.content} vs ${actual.content}"
            else -> if (expected.content == actual.content) null else "$path: $expected vs $actual"
        }
        else -> "$path: type differs"
    }
}
