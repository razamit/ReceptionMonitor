package com.rzailabs.receptionmonitor.privacy

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * F6 step 2 with F7: a tick of the leg lies in F7's station, but no extension tick does
 * (the phone missed the ticks before the stop). F7 touches the station all the same, so it is
 * S1 or Sn, and the ride is cut at the leg's own tick in it. Rides on line a1 between Tel Aviv
 * HaHagana (its start) and Ben Gurion Airport (10,554 to 11,413 m), 25 m/s, a fix every 5 s.
 */
class F7StationTest {
    private val geometry = "2026-12-20.3"
    private val bundle = CaseFiles.bundle(geometry)
    private val a1 = bundle.lines.indexOfFirst { it.id == "a1" }

    /** A tick at [tMs] with a fix at [m] on a1, or without one. */
    private class At(val tMs: Long, val m: Double?)

    /** Into the airport zone, one last fix back before it, one tick and then a long gap. */
    private val backOut = ride(0, 100.0, 10725.0).let { it + At(it.end() + 5000, 10400.0) }.missedStop()

    /** Through the airport to Tel Aviv, no tick for 10 minutes, then towards the airport again. */
    private val loop = ride(0, 16000.0, 100.0).let { it + ride(it.end() + 600_000, 13500.0, 11600.0) }.missedStop()

    @Test
    fun aRideThatSawTheStationIsCutThere() {
        val got = filter(backOut)
        assertEquals(listOf("tel-aviv-hahagana", "ben-gurion-airport", 4, 83), got.rides.single().summary())
        assertEquals("ben-gurion-airport", got.legs.single().f7End?.station)
    }

    @Test
    fun theSameForADeparture() {
        val got = filter(backwards(backOut))
        assertEquals(listOf("ben-gurion-airport", "tel-aviv-hahagana", 5, 84), got.rides.single().summary())
        assertEquals("ben-gurion-airport", got.legs.single().f7Start?.station)
    }

    @Test
    fun aLegFromAndToTheSameStationIsNotPublished() {
        for (ticks in listOf(loop, backwards(loop))) {
            val got = filter(ticks)
            assertEquals(listOf(LegOutcome.ONE_STATION), got.legs.map { it.outcome })
            assertEquals(0, got.rides.size)
        }
    }

    private fun ride(from: Long, m0: Double, m1: Double): List<At> {
        val step = if (m1 > m0) 125.0 else -125.0
        return (0..((m1 - m0) / step).toInt()).map { At(from + it * 5000L, m0 + it * step) }
    }

    private fun List<At>.end() = last().tMs

    private fun List<At>.missedStop() = this + At(end() + 5000, null) + At(end() + 125_000, null)

    private fun backwards(ticks: List<At>) = ticks.reversed().map { At(ticks.end() - it.tMs, it.m) }

    private fun FilteredRide.summary() = listOf(fromStation, toStation, samples.first().tick, samples.last().tick)

    private fun filter(ticks: List<At>): FilterResult = CaseFiles.filter(geometry).filter(
        FilterRecording(
            filterVersion = 1,
            geomVersion = geometry,
            wallMsAtT0 = 1797919200000,
            ticks = ticks.map { t ->
                FilterTick(t.tMs, t.m?.let { m ->
                    val at = bundle.pointAt(TrackPos(a1, m))
                    FilterFix(at[0], at[1], accM = 8.0, fixTMs = t.tMs, speedMps = 25.0, speedPresent = true, mock = false)
                })
            },
        ),
    )
}
