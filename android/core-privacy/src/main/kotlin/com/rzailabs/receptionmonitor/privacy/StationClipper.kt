package com.rzailabs.receptionmonitor.privacy

/**
 * The kept stretch of a leg after F6: placed ticks strictly between the two station cuts.
 * [visitFirst] and [visitLast] are the ticks where the start station visit begins (the
 * placed ticks in S1 right up to a) and the end station visit ends (from b on), for NI-4.
 */
class Clip(
    val fromStation: Int,
    val toStation: Int,
    val kept: List<Placed>,
    val visitFirst: Int,
    val visitLast: Int,
)

/** F6: keep a leg only from leaving its first station zone to entering its last. */
internal class StationClipper(
    private val zones: StationZones,
    private val p: FilterParams,
) {
    /** Null when the leg touches fewer than two stations (`one_station`). */
    fun clip(placed: List<Placed>, start: Extension?, end: Extension?): Clip? {
        val station = placed.map { zones.stationAt(it.pos) }
        val n = placed.size

        // Start: a is the index of the last tick in S1. When F7 applied at the start and
        // no tick lies in its station, that station is S1, but only when the first
        // extension tick is at most the overshoot limit past its zone; otherwise the step
        // runs as if F7 had not set it.
        var s1: Int
        var a: Int
        val f7Start = start != null && station.none { it == start.station } &&
            zones.distanceToZone(start.ticks.first().second, start.station) <= p.f6MaxOvershootM
        if (f7Start) {
            s1 = start.station
            a = -1
        } else {
            s1 = station.firstOrNull { it != null } ?: return null
            a = station.lastIndexOf(s1)
        }
        while (!f7Start) {
            if (a + 1 >= n) return null
            if (zones.distanceToZone(placed[a + 1].pos, s1) <= p.f6MaxOvershootM) break
            val next = (a + 1 until n).firstOrNull { station[it] != null } ?: return null
            s1 = station[next]!!
            a = (0 until n).last { station[it] == s1 }
        }

        // End: b is the index of the first tick after a in Sn; the F7 case as for the
        // start, with the last extension tick.
        var sn: Int
        var b: Int
        val f7End = end != null && station.none { it == end.station } &&
            zones.distanceToZone(end.ticks.last().second, end.station) <= p.f6MaxOvershootM
        if (f7End) {
            sn = end.station
            b = n
        } else {
            val last = (n - 1 downTo a + 1).firstOrNull { station[it] != null } ?: return null
            sn = station[last]!!
            b = (a + 1 until n).first { station[it] == sn }
        }
        if (b - 1 <= a) return null
        while (!f7End) {
            if (b - 1 <= a) return null
            if (zones.distanceToZone(placed[b - 1].pos, sn) <= p.f6MaxOvershootM) break
            val prev = (b - 1 downTo a + 1).firstOrNull { station[it] != null } ?: return null
            sn = station[prev]!!
            b = (a + 1 until n).first { station[it] == sn }
        }
        if (s1 == sn) return null
        // Placed ticks of a leg are consecutive, so neighbours in the list are neighbouring ticks.
        var lo = a + 1
        while (lo - 1 >= 0 && station[lo - 1] == s1) lo--
        var hi = b - 1
        while (hi + 1 < n && station[hi + 1] == sn) hi++
        return Clip(s1, sn, placed.subList(a + 1, b), placed[lo].tick, placed[hi].tick)
    }
}
