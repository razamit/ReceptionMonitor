package com.rzailabs.receptionmonitor.privacy

import java.util.concurrent.ConcurrentHashMap

/**
 * F7 step 2, station before the target: the stations other than an underground target
 * with a zone end whose shortest graph path to the target is within F7's reach (at most
 * `f7_max_track_m` long with at most `f7_max_open_m` open). Computed once per target.
 */
internal class NearStations(
    private val bundle: GeometryBundle,
    private val graph: TrackGraph,
    private val p: FilterParams,
) {
    private val cache = ConcurrentHashMap<Int, Set<Int>>()

    fun of(target: Int): Set<Int> = cache.computeIfAbsent(target, ::compute)

    private fun compute(target: Int): Set<Int> {
        val goals = bundle.stations[target].on.map { TrackPos(it.line, it.m) }
        val out = mutableSetOf<Int>()
        for ((si, st) in bundle.stations.withIndex()) {
            if (si == target) continue
            val near = st.on.any { on ->
                doubleArrayOf(on.zoneFrom, on.zoneTo).any { end ->
                    goals.any { goal -> inReach(graph.shortestPath(TrackPos(on.line, end), goal, null)) }
                }
            }
            if (near) out += si
        }
        return out
    }

    private fun inReach(path: Step?): Boolean =
        path != null && path.length <= p.f7MaxTrackM && graph.openLength(path) <= p.f7MaxOpenM
}
