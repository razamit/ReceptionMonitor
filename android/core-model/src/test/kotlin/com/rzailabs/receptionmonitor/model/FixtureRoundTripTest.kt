package com.rzailabs.receptionmonitor.model

import java.io.File
import kotlinx.serialization.KSerializer
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.serializer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Every valid fixture of schema/fixtures/v1 decodes into the Kotlin model and encodes
 * back to the same JSON, and that output passes the schema. Together with
 * [InvalidFixtureTest] this shows the model writes what the contract accepts.
 */
class FixtureRoundTripTest {

    private fun <T> roundTrip(kind: String, serializer: KSerializer<T>) {
        val files = ContractSchemas.fixtures(kind, valid = true)
        assertTrue("no valid $kind fixtures", files.isNotEmpty())
        for (file in files) {
            val text = file.readText()
            val value = ModelJson.decodeFromString(serializer, text)
            val encoded = ModelJson.encodeToString(serializer, value)
            val diff = ContractSchemas.difference(
                ModelJson.parseToJsonElement(text),
                ModelJson.parseToJsonElement(encoded),
            )
            assertNull("$kind/${file.name} round trip differs: $diff", diff)
            assertEquals(
                "$kind/${file.name} output fails the schema",
                emptyList<String>(),
                ContractSchemas.errors(kind, encoded),
            )
        }
    }

    @Test fun rideFixturesRoundTrip() = roundTrip("ride", serializer<RideHeader>())
    @Test fun sampleFixturesRoundTrip() = roundTrip("sample", serializer<Sample>())
    @Test fun chunkFixturesRoundTrip() = roundTrip("chunk", serializer<ChunkRequest>())
    @Test fun finishFixturesRoundTrip() = roundTrip("finish", serializer<FinishRequest>())
    @Test fun deleteFixturesRoundTrip() = roundTrip("delete", serializer<DeleteRequest>())
    @Test fun responseFixturesRoundTrip() = roundTrip("response", serializer<IngestResponse>())

    /** A schema field without a model field (or the reverse) fails here, by name. */
    @Test
    fun modelFieldsEqualSchemaProperties() {
        val pairs = mapOf(
            "ride" to serializer<RideHeader>(),
            "sample" to serializer<Sample>(),
            "chunk" to serializer<ChunkRequest>(),
            "finish" to serializer<FinishRequest>(),
            "delete" to serializer<DeleteRequest>(),
        )
        for ((kind, ser) in pairs) {
            val schema = ModelJson.parseToJsonElement(
                File(ContractSchemas.schemaDir, "v1/$kind.schema.json").readText(),
            ) as JsonObject
            val props = (schema["properties"] as JsonObject).keys
            val fields = (0 until ser.descriptor.elementsCount).map { ser.descriptor.getElementName(it) }.toSet()
            assertEquals("$kind fields", props, fields)
        }
    }
}
