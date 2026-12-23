package com.rzailabs.receptionmonitor.privacy

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

/**
 * S2: invariants and non-interference on the shared fixtures, and the CI-generated
 * cases (expected results from the reference model) when PRIVACY_CASES_DIR is set.
 */
class PropertyTest {

    private fun fixtureCases(): List<PrivacyCase> = File(CaseFiles.fixtureDir, "cases").listFiles()!!.sorted()
        .map { CaseFiles.read(it) }

    private fun runProperties(cases: List<PrivacyCase>, label: String): Int {
        val failures = mutableListOf<String>()
        var withRides = 0
        for ((i, case) in cases.withIndex()) {
            val filter = CaseFiles.filter(case.geometry)
            val bad = Invariants.check(case, filter) + NonInterference.check(case, filter, 1000L + i)
            if (filter.filter(case.recording).rides.isNotEmpty()) withRides++
            if (bad.isNotEmpty()) failures += "${case.id}: ${bad.take(3)}"
        }
        println("$label: ${cases.size} cases, $withRides with rides, ${failures.size} property failures")
        assertTrue("${failures.size} cases break a property:\n" + failures.take(15).joinToString("\n"), failures.isEmpty())
        return withRides
    }

    @Test
    fun fixturesKeepInvariantsAndNonInterference() {
        val cases = fixtureCases()
        assertEquals(826, cases.size)
        assertTrue(runProperties(cases, "fixtures") >= 100)
    }

    @Test
    fun generatedCasesMatchTheModelAndKeepTheProperties() {
        val dir = System.getProperty("privacyCasesDir")?.let(::File)
        assumeTrue("PRIVACY_CASES_DIR not set; generated cases skipped", dir != null && dir.isDirectory)
        val cases = dir!!.listFiles { f -> f.name.endsWith(".json") }!!.sorted().map { CaseFiles.read(it) }
        assertTrue("no generated cases in $dir", cases.isNotEmpty())
        val mismatches = cases.mapNotNull { case ->
            val diff = CaseComparison.compare(CaseFiles.filter(case.geometry).filter(case.recording), case.expected)
            if (diff.isEmpty()) null else "${case.id}: " + diff.take(4).joinToString("; ")
        }
        println("generated: ${cases.size - mismatches.size} of ${cases.size} match the model")
        File("build/generated-failures.txt").writeText(mismatches.joinToString("\n"))
        assertTrue("${mismatches.size} generated cases differ:\n" + mismatches.take(15).joinToString("\n"), mismatches.isEmpty())
        runProperties(cases, "generated")
    }
}
