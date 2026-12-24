package com.rzailabs.receptionmonitor.privacy

/** The kept stretch of a leg after F6: placed ticks strictly between the two station cuts. */
class Clip(
    val fromStation: Int,
    val toStation: Int,
    val kept: List<Placed>,
)

/** F6: keep a leg only from leaving its first station zone to entering its last. */
internal class StationClipper(
    private val zones: StationZones,
    private val p: FilterParams,
) {
    /** Null when the leg touches fewer than two stations (`one_station`). */
    fun clip(placed: List<Placed>, start: Extension?, end: Extension?): Clip? {
        val station = placed.map { zones.stationAt(it.pos) }
        // Only a gps or an extrapolated tick touches a station and so names S1 or Sn; an
        // interpolated tick never does. a and b are still found over all placed ticks.
        val touch = placed.indices.map { if (placed[it].source == LocSource.INTERPOLATED) null else station[it] }
        val n = placed.size

        // Start: a is the index of the last tick in S1, -1 when none lies in it. An applied F7
        // touches its station at its outermost tick (F7, last paragraph), so it names S1
        // wherever else the leg was; a tick of the leg in that station still sets the cut.
        var s1 = touchedByF7(start, start?.ticks?.first()) ?: touch.firstOrNull { it != null } ?: return null
        var a = station.lastIndexOf(s1)
        while (true) {
            if (a + 1 >= n) return null
            if (zones.distanceToZone(placed[a + 1].pos, s1) <= p.f6MaxOvershootM) break
            val next = (a + 1 until n).firstOrNull { touch[it] != null } ?: return null
            s1 = touch[next]!!
            a = station.lastIndexOf(s1)
        }

        // End: b is the index of the first tick after a in Sn, n when none lies in it; F7 as
        // for the start, with the last extension tick.
        var sn = touchedByF7(end, end?.ticks?.last())
            ?: (n - 1 downTo a + 1).firstNotNullOfOrNull { touch[it] } ?: return null
        var b = firstIn(sn, station, a)
        while (true) {
            if (b - 1 <= a) return null
            if (zones.distanceToZone(placed[b - 1].pos, sn) <= p.f6MaxOvershootM) break
            sn = (b - 1 downTo a + 1).firstNotNullOfOrNull { touch[it] } ?: return null
            b = firstIn(sn, station, a)
        }
        if (s1 == sn) return null
        return Clip(s1, sn, placed.subList(a + 1, b))
    }

    /** The first index after [a] with [wanted] in [station], the size of the list when none. */
    private fun firstIn(wanted: Int, station: List<Int?>, a: Int): Int =
        (a + 1 until station.size).firstOrNull { station[it] == wanted } ?: station.size

    /**
     * The station of an applied F7 extension when no extension tick lies in its zone but the
     * [outermost] one is at most the overshoot limit from it. Null otherwise: a tick in the
     * zone touches the station by itself, and one too far away does not touch it.
     */
    private fun touchedByF7(ext: Extension?, outermost: Pair<Int, TrackPos>?): Int? {
        if (ext == null || outermost == null) return null
        if (ext.ticks.any { zones.stationAt(it.second) == ext.station }) return null
        return ext.station.takeIf { zones.distanceToZone(outermost.second, it) <= p.f6MaxOvershootM }
    }
}
