package com.rzailabs.receptionmonitor.privacy

import kotlin.math.abs
import kotlin.math.max

/** Invariants 7 and 8 of SPEC.md section 5: how a published ride moves along the track. */
object RideMotion {
    /** Room for the rounding of `m` in invariant 8. */
    private const val SPARE_M = 0.05

    private fun RideSample.pos(bundle: GeometryBundle) = TrackPos(bundle.lineIndex(line), m)

    /**
     * The longest slow stretch of [ride], in seconds: consecutive steps slower by position
     * than the F4 speed, with both samples outside every station zone. It also ends at a gps
     * sample whose own speed is the F4 speed or more, because the filter goes by that speed;
     * without this the measure is the server's C7, which a correct filter can fail.
     */
    fun longestSlowStretchS(ride: FilteredRide, bundle: GeometryBundle, graph: TrackGraph, zones: StationZones): Long {
        val minSpeed = CaseFiles.params.f4MinSpeedMps
        var longest = 0L
        var start: Long? = null
        for ((a, b) in ride.samples.zipWithNext()) {
            val from = a.pos(bundle)
            val to = b.pos(bundle)
            val slow = graph.step(from, to)!!.length < minSpeed * (b.tOffsetS - a.tOffsetS)
            if (slow && zones.stationAt(from) == null && zones.stationAt(to) == null) {
                val since = start ?: a.tOffsetS
                start = since
                longest = max(longest, b.tOffsetS - since)
            } else {
                start = null
            }
            if (b.locSource == LocSource.GPS && (b.speedMps ?: 0.0) >= minSpeed) start = null
        }
        return longest
    }

    /** Invariant 7. */
    fun slowStretch(ride: FilteredRide, bundle: GeometryBundle, graph: TrackGraph, zones: StationZones): List<String> {
        val seconds = longestSlowStretchS(ride, bundle, graph, zones)
        return if (seconds > CaseFiles.c7MaxSlowStretchS) listOf("slow stretch of $seconds s") else emptyList()
    }

    /**
     * Invariant 8: along an F7 run (the extrapolated samples at an end of the ride and the
     * gps sample F beside them) no step is faster than the fit limit, or than the fastest
     * fix of the recording when that is more, and the distance from F never shrinks.
     */
    fun f7Steps(rec: FilterRecording, ride: FilteredRide, bundle: GeometryBundle, graph: TrackGraph): List<String> {
        val ticks = rec.ticks!!
        val fastest = ticks.maxOf { it.fix?.speedMps ?: 0.0 }
        val top = max(CaseFiles.params.f7MaxFitSpeedMps, fastest)
        val samples = ride.samples
        val ofStart = samples.takeWhile { it.locSource == LocSource.EXTRAPOLATED }.size
        val ofEnd = samples.takeLastWhile { it.locSource == LocSource.EXTRAPOLATED }.size
        val bad = mutableListOf<String>()
        for (run in listOf(samples.take(ofStart + 1).reversed(), samples.takeLast(ofEnd + 1))) { // from F outward
            var far = 0.0
            for ((x, y) in run.zipWithNext()) {
                val seconds = abs(ticks[y.tick].tMs!! - ticks[x.tick].tMs!!) / 1000.0
                val step = graph.step(x.pos(bundle), y.pos(bundle))!!.length
                if (step > top * seconds + SPARE_M) bad += "F7 step ${x.tick} to ${y.tick} at ${step / seconds} m/s"
                val s = graph.step(run.first().pos(bundle), y.pos(bundle))!!.length
                if (s < far - SPARE_M) bad += "F7 goes back ${far - s} m at ${y.tick}"
                far = max(far, s)
            }
        }
        return bad
    }
}
