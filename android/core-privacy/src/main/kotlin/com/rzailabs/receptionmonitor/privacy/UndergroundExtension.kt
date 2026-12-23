package com.rzailabs.receptionmonitor.privacy

import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * F7 step 6: metres from F along the path, [tau] seconds from F (always positive, also for a
 * departure): cruise at [v] while more than `v / a` seconds of the profile are left, then
 * brake at [a] to a stop at [dist]. On a run shorter than the braking distance the train
 * stands at F first (the 0). Not the lesser of the two parts: that is always the second one.
 */
internal fun profileDistance(tau: Double, dist: Double, v: Double, a: Double, bigD: Double): Double {
    val left = bigD - tau
    if (left > v / a) return v * tau
    return max(0.0, dist - a / 2 * (left * left))
}

/**
 * An applied F7 extension: the station, the mode, the extension ticks in tick order, and
 * the whole stretch without a usable fix it came from as a tick range (NI-4's span).
 */
class Extension(
    val station: Int,
    val mode: String,
    val ticks: List<Pair<Int, TrackPos>>,
    val stretch: IntRange,
)

/**
 * F7: extend a kept leg to an underground station across the stretch without a usable
 * fix at its end. When it applies, the leg's range grows to F and the chain fixes become
 * on fixes of the leg (F8 interpolates between them).
 */
internal class UndergroundExtension(
    private val bundle: GeometryBundle,
    private val graph: TrackGraph,
    private val p: FilterParams,
    private val infos: List<TickInfo>,
    private val zones: StationZones,
    private val near: NearStations,
) {
    /** offBefore[i] = number of off ticks with index below i. */
    private val offBefore = IntArray(infos.size + 1).also { a ->
        for (i in infos.indices) a[i + 1] = a[i] + if (infos[i].cls == TickClass.OFF) 1 else 0
    }

    /** The arrival extension of [leg], or null when F7 does not apply. */
    fun arrival(leg: Leg, takenUntil: Int): Extension? {
        if (!leg.outerLast) return null
        val g = leg.movingFixes.lastOrNull() ?: return null
        val fx = leg.run.fixes
        val chain = listOf(g) + (g + 1 until fx.size).filter { fx[it].tick <= leg.splitLast }
        if (!stillMoving(leg.run, chain)) return null
        val f = fx[chain.last()]
        val stretch = mutableListOf<Int>()
        var t = f.tick + 1
        while (t < infos.size && infos[t].nearest == null && t > takenUntil) stretch += t++
        val speeds = leg.movingFixes.takeLast(p.f7MeanSpeedFixes).map { fx[it].speed }
        val e = extend(leg, f, chain, leg.lastGroupDir, +1, stretch, speeds) ?: return null
        leg.lastTick = f.tick
        leg.onFixes = (leg.onFixes + chain).distinct().sorted()
        return e
    }

    /**
     * The departure extension of [leg]. [takenUntil] is the last tick taken by the
     * previous kept leg's arrival extension (-1 when none); the stretch stops after it.
     */
    fun departure(leg: Leg, takenUntil: Int): Extension? {
        if (!leg.outerFirst) return null
        val g = leg.movingFixes.firstOrNull() ?: return null
        val fx = leg.run.fixes
        val chain = listOf(g) + (g - 1 downTo 0).filter { fx[it].tick >= leg.splitFirst }
        if (!stillMoving(leg.run, chain)) return null
        val f = fx[chain.last()]
        val stretch = mutableListOf<Int>()
        var t = f.tick - 1
        while (t >= 0 && t > takenUntil && infos[t].nearest == null) stretch += t--
        val speeds = leg.movingFixes.take(p.f7MeanSpeedFixes).map { fx[it].speed }
        val e = extend(leg, f, chain, leg.firstGroupDir, -1, stretch, speeds) ?: return null
        leg.firstTick = f.tick
        leg.onFixes = (leg.onFixes + chain).distinct().sorted()
        return Extension(e.station, e.mode, e.ticks.reversed(), e.stretch)
    }

    /**
     * F7 step 1: every on fix of [chain] after G (G first, then the split range's on
     * fixes going outward) comes at most the F4 fix gap after the chain fix before it,
     * with no off fix between them, and moves at the F4 speed or more. A missing speed
     * (absent or negative) is the progress change to that chain fix over the seconds.
     */
    private fun stillMoving(run: Run, chain: List<Int>): Boolean {
        for (i in 1 until chain.size) {
            val prev = run.fixes[chain[i - 1]]
            val k = run.fixes[chain[i]]
            val seconds = abs(k.tMs - prev.tMs) / 1000.0
            if (seconds > p.f4MaxFixGapS) return false
            val lo = min(prev.tick, k.tick)
            val hi = max(prev.tick, k.tick)
            if (offBefore[hi] - offBefore[lo + 1] > 0) return false
            val fx = infos[k.tick].fix
            val reported = fx?.takeIf { it.speedPresent && it.speedMps!! >= 0 }?.speedMps
            val speed = reported ?: (abs(k.p - prev.p) / seconds)
            if (speed < p.f4MinSpeedMps) return false
        }
        return true
    }

    /**
     * F7 step 2's zone rule: F's position or a stretch of the path (ends included) lies
     * in a zone of a station other than [target]; the train would have stopped there.
     */
    private fun touchesOtherZone(from: TrackPos, path: Step, target: Int): Boolean {
        for ((si, st) in bundle.stations.withIndex()) {
            if (si == target) continue
            for (on in st.on) {
                if (on.line == from.line && from.m >= on.zoneFrom && from.m <= on.zoneTo) return true
                for (piece in path.stretches) {
                    if (piece.line != on.line) continue
                    if (min(piece.fromM, piece.toM) <= on.zoneTo && max(piece.fromM, piece.toM) >= on.zoneFrom) return true
                }
            }
        }
        return false
    }

    /**
     * [side] +1 for an arrival (leave F along the heading), -1 for a departure (against
     * it). [chain] holds G and the fixes out to F. [stretch] holds the ticks without a
     * usable fix moving away from F, nearest first. [speeds]
     * are the speeds of the moving fixes that give v (all at least the F4 speed).
     */
    private fun extend(
        leg: Leg, f: OnFix, chain: List<Int>, groupDir: Int, side: Int, stretch: List<Int>, speeds: List<Double>,
    ): Extension? {
        if (groupDir == 0) return null
        val leaveDir = f.orientation * groupDir * side // the orientation of F, not of G
        var bestStation = -1
        var bestPath: Step? = null
        for ((si, st) in bundle.stations.withIndex()) {
            if (!st.underground) continue
            for (on in st.on) {
                val path = graph.shortestPath(f.pos, TrackPos(on.line, on.m), leaveDir) ?: continue
                if (path.length > p.f7MaxTrackM || graph.openLength(path) > p.f7MaxOpenM) continue
                if (bestPath != null && path.length >= bestPath.length) continue
                if (touchesOtherZone(f.pos, path, si)) continue
                bestPath = path
                bestStation = si
            }
        }
        val path = bestPath ?: return null
        // Station before the target: a stop at or a pass through a station near it means a
        // bus or a car could have followed the track from there (no second target tried).
        val nearIds = near.of(bestStation)
        if ((leg.onFixes + chain).any { zones.stationAt(leg.run.fixes[it].pos) in nearIds }) return null
        val dist = path.length
        val a = p.f7BrakeMps2
        val bigT = if (stretch.isEmpty()) 0.0 else abs(infos[stretch.last()].tMs - f.tMs) / 1000.0
        val v = if (speeds.isEmpty()) 0.0 else speeds.sum() / speeds.size
        val profileD = if (v > 0.0) dist / v + v / (2 * a) else Double.POSITIVE_INFINITY
        val speed: Double
        val bigD: Double
        val mode: String
        if (profileD <= p.f7MaxExtensionS && bigT >= profileD) {
            speed = v
            bigD = profileD
            mode = "profile"
        } else if (bigT < profileD) {
            if (bigT * bigT < 2 * dist / a) return null
            val fit = a * (bigT - sqrt(bigT * bigT - 2 * dist / a))
            if (!(fit > 0 && fit <= p.f7MaxFitSpeedMps && bigT <= p.f7MaxExtensionS)) return null
            speed = fit
            bigD = bigT
            mode = "fit"
        } else {
            return null
        }
        val ticks = mutableListOf<Pair<Int, TrackPos>>()
        for (t in stretch) {
            val tau = abs(infos[t].tMs - f.tMs) / 1000.0
            if (tau > bigD) break
            ticks += t to path.positionAt(profileDistance(tau, dist, speed, a, bigD))
        }
        if (ticks.isEmpty()) return null
        val range = if (side > 0) stretch.first()..stretch.last() else stretch.last()..stretch.first()
        return Extension(bestStation, mode, ticks, range)
    }
}
