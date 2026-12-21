package com.rzailabs.receptionmonitor.model

import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Ticket 0004: HeaderText gives exactly the results of the shared list in
 * schema/fixtures/names/clean-names.json, which iOS will check too, and every cleaned
 * name passes the ride schema.
 */
class CleanNamesFixtureTest {

    private val cases: JsonObject = Json.parseToJsonElement(
        File(ContractSchemas.schemaDir, "fixtures/names/clean-names.json").readText(),
    ).jsonObject

    private val base: RideHeader = ModelJson.decodeFromString(
        File(ContractSchemas.fixtureDir, "ride/valid/android-minimal.json").readText(),
    )

    private fun pairs(kind: String) = cases[kind]!!.jsonArray.map { it.jsonObject }.map { case ->
        val cleaned = case["cleaned"]!!
        case["raw"]!!.jsonPrimitive.content to (if (cleaned is JsonNull) null else cleaned.jsonPrimitive.content)
    }

    @Test
    fun deviceNamesMatchTheSharedList() {
        val list = pairs("device")
        assertTrue(list.size >= 10)
        for ((raw, cleaned) in list) {
            assertEquals("raw <$raw>", cleaned, HeaderText.device(raw))
            val header = base.copy(deviceMaker = cleaned!!, deviceModel = cleaned)
            assertEquals("raw <$raw>", emptyList<String>(), ContractSchemas.errors("ride", ModelJson.encodeToString(header)))
        }
    }

    @Test
    fun operatorNamesMatchTheSharedList() {
        val list = pairs("operator")
        assertTrue(list.size >= 10)
        for ((raw, cleaned) in list) {
            assertEquals("raw <$raw>", cleaned, HeaderText.operator(raw))
            val header = base.copy(operatorName = cleaned)
            assertEquals("raw <$raw>", emptyList<String>(), ContractSchemas.errors("ride", ModelJson.encodeToString(header)))
        }
    }
}
