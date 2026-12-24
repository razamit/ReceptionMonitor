package com.rzailabs.receptionmonitor.privacy

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * Progress P over a junction where both lines end, so their chainages rise against each other
 * and neither goes on past it: the sign needs the 50 m before the junction too. Every such
 * junction of the stored bundles has the sign +1, so no stored case shows it.
 */
class JunctionSignTest {
    private fun line(id: String, lonFrom: Double, lonTo: Double) =
        TrackLine(id, 1000.0, doubleArrayOf(lonFrom, lonTo), doubleArrayOf(0.0, 0.0), doubleArrayOf(0.0, 1000.0), emptyList())

    @Test
    fun twoLinesThatEndAtOnePlaceRiseAgainstEachOther() {
        val km = 1000 / GeometryBundle.scaleAt(0.0).kx
        val bundle = GeometryBundle(
            "x", listOf(line("p", 35.0, 35.0 + km), line("q", 35.0 + 2 * km, 35.0 + km)), emptyList(),
            listOf(Junction(0, 1000.0, 1, 1000.0)),
        )
        val step = TrackGraph(bundle).step(TrackPos(0, 900.0), TrackPos(1, 900.0))!!

        val after = ProgressCounter(bundle, CaseFiles.params).after(Progress(0.0, 1), step, 10.0)

        assertEquals(200.0, after.p, 1e-9)
        assertEquals(-1, after.orientation)
    }
}
