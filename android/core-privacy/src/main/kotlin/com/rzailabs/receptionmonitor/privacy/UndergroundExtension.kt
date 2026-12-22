package com.rzailabs.receptionmonitor.privacy

import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * An applied F7 extension: the station, the mode, the extension ticks in tick order, and
 * the whole no-fix stretch it came from as a tick range (NI-4's span).
 */
class Extension(
    val station: Int,
    val mode: String,
    val ticks: List<Pair<Int, TrackPos>>,
    val stretch: IntRange,
)

/** F7: extend a kept leg to an underground station across the no-fix stretch at its end. */
internal class UndergroundExtension(
    private val bundle: GeometryBundle,
    private val graph: TrackGraph,
    private val p: FilterParams,
    private val infos: List<TickInfo>,
) {
    /** The arrival extension of [leg], or null when F7 does not apply. */
    fun arrival(leg: Leg): Extension? {
        val g = leg.movingFixes.lastOrNull() ?: return null
        val chain = listOf(g) + leg.onFixes.filter { it > g }
        if (!stillMoving(leg.run, chain)) return null
        val f = leg.run.fixes[chain.last()]
        val stretch = mutableListOf<Int>()
        var t = f.tick + 1
        while (t < infos.size && infos[t].cls == TickClass.NO_FIX) stretch += t++
        val speeds = leg.movingFixes.takeLast(p.f7MeanSpeedFixes).map { leg.run.fixes[it].speed }
        return extend(leg, f, leg.lastGroupDir, +1, stretch, speeds)
    }

    /**
     * The departure extension of [leg]. [takenUntil] is the last tick taken by the
     * previous kept leg's arrival extension (-1 when none); the stretch stops after it.
     */
    fun departure(leg: Leg, takenUntil: Int): Extension? {
        val g = leg.movingFixes.firstOrNull() ?: return null
        val chain = listOf(g) + leg.onFixes.filter { it < g }.reversed()
        if (!stillMoving(leg.run, chain)) return null
        val f = leg.run.fixes[chain.last()]
        val stretch = mutableListOf<Int>()
        var t = f.tick - 1
        while (t >= 0 && t > takenUntil && infos[t].cls == TickClass.NO_FIX) stretch += t--
        val speeds = leg.movingFixes.take(p.f7MeanSpeedFixes).map { leg.run.fixes[it].speed }
        return extend(leg, f, leg.firstGroupDir, -1, stretch, speeds)?.let { e ->
            Extension(e.station, e.mode, e.ticks.reversed(), e.stretch)
        }
    }

    /**
     * F7 step 1: every on fix after G ([chain] holds G, then the leg's on fixes going
     * outward) moves at the F4 speed or more. A missing speed (absent or negative) is
     * derived from the progress change to the fix before it in the chain.
     */
    private fun stillMoving(run: Run, chain: List<Int>): Boolean {
        for (i in 1 until chain.size) {
            val prev = run.fixes[chain[i - 1]]
            val k = run.fixes[chain[i]]
            val fx = infos[k.tick].fix
            val reported = fx?.takeIf { it.speedPresent && it.speedMps!! >= 0 }?.speedMps
            val speed = reported ?: (abs(k.p - prev.p) / (abs(k.tMs - prev.tMs) / 1000.0))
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
     * it). [stretch] holds the no-fix ticks moving away from F, nearest first. [speeds]
     * are the speeds of the moving fixes that give v (all at least the F4 speed).
     */
    private fun extend(leg: Leg, f: OnFix, groupDir: Int, side: Int, stretch: List<Int>, speeds: List<Double>): Extension? {
        val orient = leg.run.orientation[f.pos.line] ?: return null
        if (groupDir == 0 || orient == 0) return null
        val leaveDir = orient * groupDir * side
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
            val s = min(speed * tau, dist - a / 2 * ((bigD - tau) * (bigD - tau))).coerceIn(0.0, dist)
            ticks += t to path.positionAt(s)
        }
        if (ticks.isEmpty()) return null
        val range = if (side > 0) stretch.first()..stretch.last() else stretch.last()..stretch.first()
        return Extension(bestStation, mode, ticks, range)
    }
}
