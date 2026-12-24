package com.rzailabs.receptionmonitor.privacy

import kotlin.math.abs
import kotlin.math.min

/**
 * F5 step 3: cuts a split range of a run into legs that hold only what is plausibly the
 * train, and checks each leg's progress and peak speed.
 */
internal class TrainStretches(
    private val bundle: GeometryBundle,
    private val zones: StationZones,
    private val p: FilterParams,
    private val infos: List<TickInfo>,
) {
    /**
     * The legs of the split range [first, last] (ticks). Two consecutive moving fixes that
     * share no moving group stay in one leg only when every step between consecutive on
     * fixes from one to the other is a train step, or when the stretch between them is a
     * track stop and the leg's track stops since its last on fix in a station zone, this
     * one included, last at most the limit. A range without moving fixes is one leg.
     */
    fun cut(run: Run, groups: List<MovingGroup>, first: Int, last: Int): List<Leg> {
        val fx = run.fixes
        val inRange = { i: Int -> fx[i].tick in first..last }
        val fixes = fx.indices.filter(inRange)
        val moving = groups.flatMap { it.fixes }.filter(inRange).distinct().sorted()
        if (moving.isEmpty()) {
            return listOf(makeLeg(run, groups, first, last, fixes, moving, first, last, outerFirst = true, outerLast = true))
        }
        val groupsOf = HashMap<Int, MutableList<MovingGroup>>()
        for (g in groups) for (i in g.fixes) groupsOf.getOrPut(i) { mutableListOf() } += g

        val pieces = mutableListOf(mutableListOf(moving[0]))
        var stoppedMs = 0L
        for ((a, b) in moving.zipWithNext()) {
            // Also inside a group, and also a slow fix: any fix in a station starts the sum again.
            if ((a..b).any { zones.stationAt(fx[it].pos) != null }) stoppedMs = 0
            val ofA = groupsOf.getValue(a)
            val ofB = groupsOf.getValue(b)
            val together = ofA.any { it in ofB } || (a until b).all { trainStep(fx[it], fx[it + 1]) }
            if (!together) {
                val pairMs = fx[b].tMs - fx[a].tMs
                if (stoppedMs + pairMs <= p.f5TrackStopMaxS * 1000 &&
                    ofA.last().direction == ofB.first().direction && trackStop(fx.subList(a, b + 1))
                ) {
                    stoppedMs += pairMs
                } else {
                    pieces += mutableListOf<Int>()
                    stoppedMs = 0
                }
            }
            pieces.last() += b
        }
        return pieces.mapIndexed { i, mv ->
            val lo = fx[mv.first()].tick
            val hi = fx[mv.last()].tick
            makeLeg(
                run, groups, lo, hi, (mv.first()..mv.last()).toList(), mv, first, last,
                outerFirst = i == 0, outerLast = i == pieces.lastIndex,
            )
        }
    }

    /**
     * A train step between two consecutive on fixes: it advances at the F4 speed or more,
     * or both fixes are placed in one station and at most the F4 fix gap apart.
     */
    private fun trainStep(x: OnFix, y: OnFix): Boolean {
        val seconds = (y.tMs - x.tMs) / 1000.0
        if (abs(y.p - x.p) / seconds >= p.f4MinSpeedMps) return true
        if (seconds > p.f4MaxFixGapS) return false
        val st = zones.stationAt(x.pos) ?: return false
        return st == zones.stationAt(y.pos)
    }

    /**
     * Track stop: the train stops or crawls on open track between the first and the last of
     * [between], consecutive on fixes of a run (the caller checks time and direction). The
     * rider stays in sight, on one line and close to the track, away from every station: a
     * rider can leave a train only at a station, so one who was on it before still is.
     */
    private fun trackStop(between: List<OnFix>): Boolean {
        if (between.zipWithNext().any { (x, y) -> y.tMs - x.tMs > p.f4MaxFixGapS * 1000 }) return false
        val line = between.first().pos.line
        // Every fix that F1 accepts must be an on fix; all on fixes in here are in [between].
        for (t in between.first().tick..between.last().tick) {
            if (infos[t].nearest != null && infos[t].cls != TickClass.ON) return false
        }
        for (f in between) {
            val limit = min(p.f5TrackStopDM + infos[f.tick].fix!!.accM!!, p.f5TrackStopMaxDM)
            if (f.pos.line != line || f.d > limit) return false
        }
        val lo = between.minOf { it.pos.m }
        val hi = between.maxOf { it.pos.m }
        return bundle.stations.none { st -> st.on.any { it.line == line && it.zoneFrom <= hi && lo <= it.zoneTo } }
    }

    private fun makeLeg(
        run: Run, groups: List<MovingGroup>, first: Int, last: Int, onFixes: List<Int>, moving: List<Int>,
        splitFirst: Int, splitLast: Int, outerFirst: Boolean, outerLast: Boolean,
    ): Leg {
        val fx = run.fixes
        var outcome = LegOutcome.KEPT
        var firstDir = 0
        var lastDir = 0
        if (moving.isEmpty() || abs(fx[moving.last()].p - fx[moving.first()].p) < p.f5MinProgressM) {
            outcome = LegOutcome.NO_PROGRESS
        } else if (moving.maxOf { fx[it].speed } < p.f5MinPeakSpeedMps) {
            outcome = LegOutcome.NO_PEAK
        }
        if (moving.isNotEmpty()) {
            // F7 heading: the group that holds G and in which G is not the first fix
            // (departure: not the last). At a reversal's turning fix this picks the group
            // on the leg's own side. No such group: 0, and F7 does not apply.
            val g = moving.last()
            lastDir = groups.lastOrNull { g in it.fixes && it.fixes.first() != g }?.direction ?: 0
            val h = moving.first()
            firstDir = groups.firstOrNull { h in it.fixes && it.fixes.last() != h }?.direction ?: 0
        }
        return Leg(
            run, first, last, onFixes, moving, firstDir, lastDir, outcome,
            splitFirst, splitLast, outerFirst, outerLast, groups,
        )
    }
}
