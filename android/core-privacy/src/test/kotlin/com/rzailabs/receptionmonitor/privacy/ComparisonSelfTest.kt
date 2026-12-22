package com.rzailabs.receptionmonitor.privacy

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** The pass rule must notice real differences, or the fixture test proves nothing. */
class ComparisonSelfTest {

    private fun keptCase(): PrivacyCase = File(CaseFiles.fixtureDir, "cases").listFiles()!!.sorted()
        .map { CaseFiles.read(it) }
        .first { it.id.startsWith("g") && it.expected.toString().contains("\"kept\"") }

    @Test
    fun aMovedSampleIsADifference() {
        val case = keptCase()
        val got = CaseFiles.filter(case.geometry).filter(case.recording)
        assertEquals(emptyList<String>(), CaseComparison.compare(got, case.expected))
        val ride = got.rides.first()
        val moved = ride.samples.toMutableList().also { it[5] = it[5].copy(lat = it[5].lat + 0.00002) }
        val bad = got.copy(rides = listOf(ride.copy(samples = moved)) + got.rides.drop(1))
        assertTrue(CaseComparison.compare(bad, case.expected).isNotEmpty())
        val shifted = moved.toMutableList().also { it[5] = it[5].copy(lat = ride.samples[5].lat, tick = ride.samples[5].tick + 1) }
        assertTrue(CaseComparison.compare(got.copy(rides = listOf(ride.copy(samples = shifted))), case.expected).isNotEmpty())
    }

    @Test
    fun aNarrowerCorridorBreaksFixtures() {
        val p = CaseFiles.params.copy(f2CorridorM = 60.0)
        val dir = File(CaseFiles.fixtureDir, "cases")
        val differing = dir.listFiles()!!.sorted().filter { it.name.startsWith("g") }.take(60).count { f ->
            val case = CaseFiles.read(f)
            val got = PrivacyFilter(CaseFiles.bundle(case.geometry), p).filter(case.recording)
            CaseComparison.compare(got, case.expected).isNotEmpty()
        }
        assertTrue("only $differing of 60 differ", differing >= 10)
    }
}
