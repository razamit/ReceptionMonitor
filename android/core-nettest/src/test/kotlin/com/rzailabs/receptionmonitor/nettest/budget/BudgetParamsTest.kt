package com.rzailabs.receptionmonitor.nettest.budget

import com.rzailabs.receptionmonitor.model.BudgetProfile
import com.rzailabs.receptionmonitor.nettest.http.ProbeHeaders
import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import org.junit.Assert.assertEquals
import org.junit.Test

/** Keeps the Kotlin copies of shared values equal to the files in schema/. */
class BudgetParamsTest {
    private val schemaDir = File(System.getProperty("schemaDir") ?: error("schemaDir system property not set"))

    private fun json(name: String) = Json.parseToJsonElement(File(schemaDir, name).readText()).jsonObject

    @Test
    fun profilesEqualParamsJson() {
        val budgets = json("params.json")["budgets"]!!.jsonObject
        assertProfile(budgets["light"]!!.jsonObject, BudgetParams.LIGHT)
        assertProfile(budgets["detailed"]!!.jsonObject, BudgetParams.DETAILED)
        assertEquals(budgets["throughput_when_roaming"]!!.jsonPrimitive.boolean, BudgetParams.THROUGHPUT_WHEN_ROAMING_DEFAULT)
        assertEquals(3, budgets.size)
        assertEquals(BudgetParams.LIGHT, BudgetParams.of(BudgetProfile.LIGHT))
        assertEquals(BudgetParams.DETAILED, BudgetParams.of(BudgetProfile.DETAILED))
    }

    @Test
    fun networkGroupsEqualTheSchema() {
        val groups = json("v1/common.schema.json")["\$defs"]!!.jsonObject["network_group"]!!.jsonObject["enum"]!!
            .jsonArray.map { it.jsonPrimitive.content }.toSet()
        assertEquals(groups, ProbeHeaders.NETWORK_GROUPS)
    }

    private fun assertProfile(o: JsonObject, p: BudgetParams) {
        assertEquals(o["probe_every_s"]!!.jsonPrimitive.int, p.probeEveryS)
        assertEquals(o["probe_timeout_s"]!!.jsonPrimitive.int, p.probeTimeoutS)
        assertEquals(o["down_bytes"]!!.jsonPrimitive.int, p.downBytes)
        assertEquals(o["down_cut_s"]!!.jsonPrimitive.int, p.downCutS)
        assertEquals(o["up_bytes"]!!.jsonPrimitive.int, p.upBytes)
        assertEquals(o["up_cut_s"]!!.jsonPrimitive.int, p.upCutS)
        assertEquals(o["throughput_every_s"]!!.jsonPrimitive.int, p.throughputEveryS)
        assertEquals(o["hard_cap_bytes_per_hour"]!!.jsonPrimitive.long, p.hardCapBytesPerHour)
        assertEquals(8, o.size)
    }
}
