package com.rzailabs.receptionmonitor.privacy

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * F6, same place: what no stored case shows, because the real group has two stations above
 * ground, both in the bundle and in the bundle's order.
 */
class SamePlaceTest {
    private val line = TrackLine("l", 1000.0, doubleArrayOf(34.0, 34.01), doubleArrayOf(32.0, 32.0), doubleArrayOf(0.0, 1000.0), emptyList())

    private fun station(id: String, m: Double, underground: Boolean = false) =
        Station(id, underground, listOf(StationOn(0, m, m - 50, m + 50)))

    private val bundle = GeometryBundle(
        "x", listOf(line),
        listOf(station("a", 100.0), station("b", 300.0, underground = true), station("c", 500.0), station("d", 700.0)),
        emptyList(),
    )

    @Test
    fun aGroupIsOneStationAtItsEarliestPlaceWithItsFirstKnownId() {
        val merged = bundle.samePlace(listOf(listOf("gone", "d", "b"))).stations
        assertEquals(listOf("a", "d", "c"), merged.map { it.id })
        assertEquals(listOf(300.0, 700.0), merged[1].on.map { it.m })
        assertTrue(merged[1].underground)
        assertFalse(merged[0].underground)
        // Also when the member under ground is not the earliest of the group.
        assertTrue(bundle.samePlace(listOf(listOf("a", "b"))).stations[0].underground)
    }

    @Test
    fun aGroupTheBundleKnowsUnderOneIdChangesNothing() {
        assertSame(bundle, bundle.samePlace(listOf(listOf("gone", "c"), listOf("gone", "lost"))))
    }

    /** F7 step 2: a path must leave F, so a station exactly at F is not reached by standing still. */
    @Test
    fun noPathLeavesAPositionToItself() {
        val here = TrackPos(0, 300.0)
        val graph = TrackGraph(bundle)
        assertNull(graph.shortestPath(here, here, +1))
        assertEquals(0.0, graph.shortestPath(here, here, null)!!.length, 0.0)
    }
}
