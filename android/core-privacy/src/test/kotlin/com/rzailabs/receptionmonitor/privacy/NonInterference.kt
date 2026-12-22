package com.rzailabs.receptionmonitor.privacy

import java.util.Random

/**
 * NI-1 to NI-4 of SPEC.md section 5. Each builds a variant of the recording and checks
 * that the result does not change: the rides for NI-1, the whole result for NI-2 and
 * NI-3, and for NI-4 each ride is among the rides of the recording cut to its span. Ride IDs and secrets are made outside the filter, so the rides are the upload.
 */
object NonInterference {

    /**
     * A random point that F2 classes "off" for [accM]: 1 to 20 km east or west of a random
     * vertex. A far point whose nearest track lies deep in a tunnel is "no fix", not
     * "off" (F2 step 1 comes first), so every candidate is checked.
     */
    private fun offPoint(bundle: GeometryBundle, rng: Random, accM: Double): Pair<Double, Double>? {
        val classifier = TickClassifier(bundle, CaseFiles.params)
        repeat(50) {
            val l = bundle.lines[rng.nextInt(bundle.lines.size)]
            val k = rng.nextInt(l.ms.size)
            val dLon = (0.01 + rng.nextDouble() * 0.2) * (if (rng.nextBoolean()) 1 else -1)
            val lat = l.lat[k] + (rng.nextDouble() - 0.5) * 0.01
            val lon = l.lon[k] + dLon
            if (classifier.corridorClass(bundle.nearestTrack(lat, lon), accM) == TickClass.OFF) return lat to lon
        }
        return null
    }

    /** A random point anywhere over Israel. */
    private fun anyPoint(rng: Random) = (29.6 + rng.nextDouble() * 3.6) to (34.3 + rng.nextDouble() * 1.6)

    /**
     * A point on the centerline inside the bundle's longest tunnel, at least 200 m from
     * its ends, that F2 classes "no fix" for [accM].
     */
    private fun tunnelPoint(bundle: GeometryBundle, rng: Random, accM: Double): Pair<Double, Double>? {
        val (line, range) = bundle.lines.withIndex()
            .flatMap { (li, l) -> l.tunnels.map { li to it } }
            .maxByOrNull { it.second[1] - it.second[0] } ?: return null
        val classifier = TickClassifier(bundle, CaseFiles.params)
        repeat(20) {
            val m = range[0] + 200 + rng.nextDouble() * (range[1] - range[0] - 400)
            val p = bundle.pointAt(TrackPos(line, m))
            if (classifier.corridorClass(bundle.nearestTrack(p[0], p[1]), accM) == TickClass.NO_FIX) return p[0] to p[1]
        }
        return null
    }

    private fun FilterFix.at(p: Pair<Double, Double>) = copy(lat = p.first, lon = p.second)

    fun check(case: PrivacyCase, filter: PrivacyFilter, seed: Long): List<String> {
        val (res, trace) = filter.filterTraced(case.recording)
        if (!res.ok) return emptyList()
        trace!!
        val bad = mutableListOf<String>()
        val ticks = case.recording.ticks!!
        val bundle = CaseFiles.bundle(case.geometry)
        val rng = Random(seed)

        // NI-1: outside the protected window, usable fixes go off track, rejected ones anywhere.
        val window = BooleanArray(ticks.size)
        for (r in trace.runsWithKeptRide) {
            var a = r.first
            var b = r.last
            while (a > 0 && trace.classes[a - 1] == TickClass.NO_FIX) a--
            while (b < ticks.size - 1 && trace.classes[b + 1] == TickClass.NO_FIX) b++
            for (i in a..b) window[i] = true
        }
        val ni1 = ticks.mapIndexed { i, t ->
            val fx = t.fix
            if (window[i] || fx == null) t
            else if (!trace.usable[i]) t.copy(fix = fx.at(anyPoint(rng)))
            else t.copy(fix = fx.at(offPoint(bundle, rng, fx.accM!!) ?: error("no off point")))
        }
        val r1 = filter.filter(case.recording.copy(ticks = ni1))
        if (r1.rides.toString() != res.rides.toString()) bad += "NI-1 changed the rides"

        // NI-2: every off fix moved to another off position.
        val ni2 = ticks.mapIndexed { i, t ->
            if (trace.classes[i] != TickClass.OFF) t
            else t.copy(fix = t.fix!!.at(offPoint(bundle, rng, t.fix.accM!!) ?: error("no off point")))
        }
        if (filter.filter(case.recording.copy(ticks = ni2)).toString() != res.toString()) bad += "NI-2 changed the result"

        // NI-3: rejected fixes replaced by other rejected content or dropped; F2 "no fix"
        // fixes moved above a deep tunnel.
        val ni3 = ticks.mapIndexed { i, t ->
            val fx = t.fix
            when {
                fx == null -> t
                !trace.usable[i] -> when (rng.nextInt(3)) {
                    0 -> t.copy(fix = null)
                    1 -> t.copy(fix = fx.at(anyPoint(rng)))
                    else -> t.copy(fix = fx.at(anyPoint(rng)).copy(accM = 51.0 + rng.nextDouble() * 500))
                }
                trace.classes[i] == TickClass.NO_FIX -> tunnelPoint(bundle, rng, fx.accM!!)?.let { t.copy(fix = fx.at(it)) } ?: t
                else -> t
            }
        }
        if (filter.filter(case.recording.copy(ticks = ni3)).toString() != res.toString()) bad += "NI-3 changed the result"

        // NI-4: the recording cut to a ride's span gives that ride, ticks lowered, as one
        // of its rides (the cut can also hold a ride of a neighbouring group).
        if (trace.rideSpans.size != res.rides.size) bad += "NI-4: ${trace.rideSpans.size} spans for ${res.rides.size} rides"
        for ((ride, span) in res.rides.zip(trace.rideSpans)) {
            val cut = filter.filter(case.recording.copy(ticks = ticks.subList(span.first, span.last + 1)))
            val want = ride.copy(samples = ride.samples.map { it.copy(tick = it.tick - span.first) })
            if (want.toString() !in cut.rides.map { it.toString() }) {
                bad += "NI-4 ride ${ride.fromStation}-${ride.toStation} span ${span.first}-${span.last}"
            }
        }
        return bad
    }
}
