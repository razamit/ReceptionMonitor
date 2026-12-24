package com.rzailabs.receptionmonitor.privacy

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * F5 rule 2: the split tick is the one nearest to the middle of the stay in time, not the
 * middle of its ticks. A stop in the zone of Ben Gurion Airport (line a1, 10,554 to 11,413 m)
 * with ticks every 5 s at first, and then none for 5 minutes.
 */
class StationStopTest {

    @Test
    fun theMiddleOfAStayIsTakenInTime() {
        val bundle = CaseFiles.bundle("2026-12-20.3")
        val params = CaseFiles.params
        val a1 = bundle.lines.indexOfFirst { it.id == "a1" }
        val ticks = mutableListOf<FilterTick>()
        fun fix(tMs: Long, m: Double, speed: Double) {
            val at = bundle.pointAt(TrackPos(a1, m))
            ticks += FilterTick(tMs, FilterFix(at[0], at[1], 8.0, tMs, speed, speedPresent = true, mock = false))
        }
        for (i in 0..12) fix(i * 5000L, 9125.0 + i * 125, 25.0) // the last one, tick 12, at 10,625 m
        for (i in 13..20) fix(i * 5000L, 10700.0, 0.0) // ticks 13 to 20, up to 100 s
        fix(400_000, 10700.0, 0.0) // tick 21: the stay lasts from 60 s to 405 s
        for (i in 0..12) fix(405_000 + i * 5000L, 10825.0 + i * 125, 25.0)

        val infos = TickClassifier(bundle, params).classify(ticks)
        val graph = TrackGraph(bundle)
        val run = RunBuilder(bundle, graph, ProgressCounter(bundle, params), params).build(infos).single()
        val splitter = LegSplitter(bundle, StationZones(bundle, graph), params, infos)
        val legs = splitter.legs(run, splitter.movingGroups(run))

        // The middle is at 232.5 s: tick 20 (100 s) is nearer than tick 21 (400 s).
        assertEquals(listOf(20, 34), legs.map { it.splitLast })
    }
}
