package com.rzailabs.receptionmonitor.privacy

/**
 * The invariants of SPEC.md section 5, checked on one recording and its result.
 * Returns the broken ones, empty when all hold.
 */
object Invariants {
    private const val CENTERLINE_M = 1.0
    private const val STATION_REACH_M = 300.0

    fun check(case: PrivacyCase, filter: PrivacyFilter): List<String> {
        val bad = mutableListOf<String>()
        val (res, trace) = filter.filterTraced(case.recording)
        if (!res.ok) return bad
        trace!!
        // The stations as the filter sees them: ids of one place merged (F6).
        val bundle = CaseFiles.bundle(case.geometry).samePlace(CaseFiles.params.f6SamePlace)
        val graph = TrackGraph(bundle)
        val zones = StationZones(bundle, graph)
        val n = case.recording.ticks!!.size

        // 1. Ticks of the recording, rising within a ride, none in two rides.
        val seen = mutableSetOf<Int>()
        for ((ri, ride) in res.rides.withIndex()) {
            val ticks = ride.samples.map { it.tick }
            if (ticks.any { it !in 0 until n }) bad += "1: ride $ri tick outside the recording"
            if (ticks.zipWithNext().any { (a, b) -> b <= a }) bad += "1: ride $ri ticks do not rise"
            if (ticks.any { !seen.add(it) }) bad += "1: ride $ri shares a tick"
            if (ride.sampleCount != ride.samples.size) bad += "1: ride $ri sample_count"
        }

        // 2. Every sample point within 1 m of the centerline.
        for ((ri, ride) in res.rides.withIndex()) {
            val far = ride.samples.firstOrNull { bundle.nearestTrack(it.lat, it.lon).d > CENTERLINE_M }
            if (far != null) bad += "2: ride $ri tick ${far.tick} is ${bundle.nearestTrack(far.lat, far.lon).d} m off"
        }

        // 3. First sample at most 300 m past a station zone, last at most 300 m short of another.
        for ((ri, ride) in res.rides.withIndex()) {
            val from = bundle.stations.indexOfFirst { it.id == ride.fromStation }
            val to = bundle.stations.indexOfFirst { it.id == ride.toStation }
            if (from < 0 || to < 0 || from == to) bad += "3: ride $ri stations ${ride.fromStation} ${ride.toStation}"
            else {
                val first = ride.samples.first().let { TrackPos(bundle.lineIndex(it.line), it.m) }
                val last = ride.samples.last().let { TrackPos(bundle.lineIndex(it.line), it.m) }
                if (zones.distanceToZone(first, from) > STATION_REACH_M) bad += "3: ride $ri starts far from ${ride.fromStation}"
                if (zones.distanceToZone(last, to) > STATION_REACH_M) bad += "3: ride $ri ends far from ${ride.toStation}"
            }
        }

        // 4. gps and interpolated samples lie in the leg's range (F5 step 3, widened by F7); an extrapolated
        // sample only in a leg that reports f7_start or f7_end (a departure extension after
        // a reversal split lies inside the leg's range, before its first on fix).
        val kept = res.legs.filter { it.outcome == LegOutcome.KEPT }
        if (kept.size != res.rides.size) bad += "4: ${kept.size} kept legs, ${res.rides.size} rides"
        for ((ri, pair) in kept.zip(res.rides).withIndex()) {
            val (leg, ride) = pair
            val f7 = leg.f7Start != null || leg.f7End != null
            for (s in ride.samples) {
                val ok = if (s.locSource == LocSource.EXTRAPOLATED) f7 else s.tick in leg.firstTick..leg.lastTick
                if (!ok) bad += "4: ride $ri tick ${s.tick} ${s.locSource} outside leg ${leg.firstTick}-${leg.lastTick}"
            }
        }

        // 5. No moving group, no ride. Also with every speed below the moving threshold.
        if (trace.movingGroupCount == 0 && res.rides.isNotEmpty()) bad += "5: rides without a moving group"
        val slow = case.recording.copy(ticks = case.recording.ticks.map { t ->
            t.copy(fix = t.fix?.copy(speedMps = 3.0, speedPresent = true))
        })
        if (filter.filter(slow).rides.isNotEmpty()) bad += "5: rides from a recording at 3 m/s"

        // 6. Determinism: same input, same result, also from a fresh filter.
        val again = filter.filter(case.recording)
        val fresh = PrivacyFilter(bundle, CaseFiles.params).filter(case.recording)
        if (again.toString() != res.toString() || fresh.toString() != res.toString()) bad += "6: not deterministic"

        // 7 and 8. Slow stretches between the stations, and the speed along F7 runs.
        for ((ri, ride) in res.rides.withIndex()) {
            bad += RideMotion.slowStretch(ride, bundle, graph, zones).map { "7: ride $ri $it" }
            bad += RideMotion.f7Steps(case.recording, ride, bundle, graph).map { "8: ride $ri $it" }
        }

        // 9. No sample in a zone of the ride's own end stations.
        for ((ri, ride) in res.rides.withIndex()) {
            val inside = ride.samples.filter { s ->
                val station = zones.stationAt(TrackPos(bundle.lineIndex(s.line), s.m))
                station != null && bundle.stations[station].id.let { it == ride.fromStation || it == ride.toStation }
            }
            if (inside.isNotEmpty()) bad += "9: ride $ri has ${inside.size} samples in its end stations, first tick ${inside[0].tick}"
        }
        return bad
    }
}
