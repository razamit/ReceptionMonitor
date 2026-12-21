package com.rzailabs.receptionmonitor.privacy

import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** S1: the filter gives the expected result on every case of the shared fixture set. */
class FixtureTest {

    @Test
    fun everyFixtureMatches() {
        val manifest = Json.parseToJsonElement(File(CaseFiles.fixtureDir, "manifest.json").readText()).jsonObject
        val ids = manifest.getValue("cases").jsonArray.map { it.jsonPrimitive.content }
        assertEquals(362, ids.size)
        val failures = mutableListOf<String>()
        for (id in ids) {
            val case = CaseFiles.read(File(CaseFiles.fixtureDir, "cases/$id.json"))
            val got = CaseFiles.filter(case.geometry).filter(case.recording)
            val diff = CaseComparison.compare(got, case.expected)
            if (diff.isNotEmpty()) failures += "$id: " + diff.take(4).joinToString("; ")
        }
        println("privacy fixtures: ${ids.size - failures.size} of ${ids.size} match")
        File("build/fixture-failures.txt").writeText(failures.joinToString("\n"))
        assertTrue("${failures.size} fixtures differ:\n" + failures.take(15).joinToString("\n"), failures.isEmpty())
    }
}
