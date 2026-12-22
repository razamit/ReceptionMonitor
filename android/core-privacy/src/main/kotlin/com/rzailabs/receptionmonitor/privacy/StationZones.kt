package com.rzailabs.receptionmonitor.privacy

import kotlin.math.abs
import kotlin.math.min

/** Station zones of F6: which station a position lies in, and track distance to a zone. */
class StationZones(private val bundle: GeometryBundle, private val graph: TrackGraph) {

    /**
     * The station whose zone holds [pos], ends included. In two zones (a clipped meeting
     * point) the station whose `m` is nearer wins, the earlier in bundle order on a tie.
     */
    fun stationAt(pos: TrackPos): Int? {
        var best: Int? = null
        var bestGap = Double.POSITIVE_INFINITY
        for ((si, st) in bundle.stations.withIndex()) {
            for (on in st.on) {
                if (on.line != pos.line || pos.m < on.zoneFrom || pos.m > on.zoneTo) continue
                val gap = abs(on.m - pos.m)
                if (gap < bestGap) {
                    best = si
                    bestGap = gap
                }
            }
        }
        return best
    }

    /** Shortest step length from [pos] to the nearer end of any zone of [station]; 0 inside. */
    fun distanceToZone(pos: TrackPos, station: Int): Double {
        var best = Double.POSITIVE_INFINITY
        for (on in bundle.stations[station].on) {
            if (on.line == pos.line && pos.m >= on.zoneFrom && pos.m <= on.zoneTo) return 0.0
            for (end in doubleArrayOf(on.zoneFrom, on.zoneTo)) {
                val step = graph.step(pos, TrackPos(on.line, end)) ?: continue
                best = min(best, step.length)
            }
        }
        return best
    }
}
