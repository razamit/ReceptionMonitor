package com.rzailabs.receptionmonitor.upload.queue

import com.rzailabs.receptionmonitor.upload.TestRides
import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

/**
 * S2: the real queue against the reference model as the fake server (plan section 5,
 * "Client queue"). The committed cases in schema/fixtures/ingest/client always run; a
 * stream from `python -m ingest_gen.cli client --count N --seed S` runs when the
 * INGEST_CLIENT_CASES environment variable names the file.
 */
class ClientQueueModelTest {

    private fun run(cases: List<Pair<String, JsonObject>>) {
        val failures = cases.mapNotNull { (id, c) ->
            ClientScriptReplay(c, TestRides.params).replay().takeIf { it.isNotEmpty() }?.let { "$id: ${it.joinToString("; ")}" }
        }
        assertTrue("${failures.size} of ${cases.size} cases differ from the model:\n" + failures.take(10).joinToString("\n"), failures.isEmpty())
    }

    @Test
    fun committedClientCasesEqualTheModel() {
        val files = File(TestRides.schemaDir, "fixtures/ingest/client").listFiles { f -> f.name.endsWith(".json") }!!.sorted()
        assertTrue(files.size >= 40)
        run(files.map { it.name to Json.parseToJsonElement(it.readText()).jsonObject })
    }

    @Test
    fun generatedClientCasesEqualTheModel() {
        val path = System.getProperty("clientCases").orEmpty()
        assumeTrue("INGEST_CLIENT_CASES not set", path.isNotEmpty())
        val lines = File(path).readLines().filter { it.isNotBlank() }.map { Json.parseToJsonElement(it).jsonObject }
        val header = lines.first()
        assertEquals("client", header.getValue("kind").jsonPrimitive.content)
        val cases = lines.drop(1).map { it.getValue("case_id").jsonPrimitive.content to it }
        assertEquals(header.getValue("count").jsonPrimitive.content.toInt(), cases.size)
        run(cases)
        println("generated client cases passed: ${cases.size} (seed ${header.getValue("seed")})")
    }

    @Test
    fun theQueueParamsEqualTheModelConfig() {
        val cfg = Json.parseToJsonElement(File(TestRides.schemaDir, "fixtures/ingest/manifest.json").readText()).jsonObject
        val client = cfg["config"]?.jsonObject?.get("client")?.jsonObject
        assumeTrue("manifest has no client config", client != null)
        assertEquals(client!!.getValue("retry_backoff_s").toString().replace(" ", ""),
            TestRides.params.retryBackoffS.joinToString(",", "[", "]"))
    }
}
