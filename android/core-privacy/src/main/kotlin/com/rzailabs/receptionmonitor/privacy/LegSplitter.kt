package com.rzailabs.receptionmonitor.privacy

import kotlin.math.abs
import kotlin.math.sign

/** A moving group: indices into its run's fixes, in order, and its direction (+1 or -1). */
class MovingGroup(val fixes: List<Int>, val direction: Int)

/**
 * A leg of a run (one train stretch of F5 step 3): tick range [firstTick, lastTick] (its
 * range, first to last moving fix, widened to F when F7 applies), the indices of the
 * run's on fixes inside it, its moving fixes, and the directions of the moving groups
 * that hold its first and last moving fix (F7 headings, 0 when no group qualifies).
 * [splitFirst] and [splitLast] are the ticks of the F5 split range it was cut from;
 * [outerFirst] and [outerLast] say whether it is the first or last train stretch there
 * (F7 departure and arrival apply only at those ends). [groups] are all moving groups of
 * the run (NI-4's span).
 */
class Leg(
    val run: Run,
    var firstTick: Int,
    var lastTick: Int,
    var onFixes: List<Int>,
    val movingFixes: List<Int>,
    val firstGroupDir: Int,
    val lastGroupDir: Int,
    var outcome: LegOutcome,
    val splitFirst: Int,
    val splitLast: Int,
    val outerFirst: Boolean,
    val outerLast: Boolean,
    val groups: List<MovingGroup>,
)

/** F4 (moving groups) and F5 rules 1 and 2 (where a run is split); [TrainStretches] is step 3. */
internal class LegSplitter(
    bundle: GeometryBundle,
    private val zones: StationZones,
    private val p: FilterParams,
    private val infos: List<TickInfo>,
) {
    private val stretches = TrainStretches(bundle, zones, p, infos)

    /** offBefore[i] = number of off ticks with index below i. */
    private val offBefore = IntArray(infos.size + 1).also { a ->
        for (i in infos.indices) a[i + 1] = a[i] + if (infos[i].cls == TickClass.OFF) 1 else 0
    }

    private fun offBetween(t1: Int, t2: Int) = offBefore[t2] - offBefore[t1 + 1] > 0

    fun movingGroups(run: Run): List<MovingGroup> {
        val fx = run.fixes
        val groups = mutableListOf<MovingGroup>()
        var cand = mutableListOf<Int>()
        var dir = 0
        fun close() {
            if (cand.size >= p.f4MinFixes && abs(fx[cand.last()].p - fx[cand.first()].p) >= p.f4MinAdvanceM) {
                groups += MovingGroup(cand.toList(), dir)
            }
            cand = mutableListOf()
            dir = 0
        }
        val maxGapMs = p.f4MaxFixGapS * 1000
        for (i in fx.indices) {
            val f = fx[i]
            if (f.speed < p.f4MinSpeedMps) {
                close()
                continue
            }
            if (cand.isEmpty()) {
                cand += i
                continue
            }
            val last = fx[cand.last()]
            if (offBetween(last.tick, f.tick) || f.tMs - last.tMs > maxGapMs) {
                close()
                cand += i
                continue
            }
            val dp = f.p - last.p
            if (dp != 0.0 && dir != 0 && sign(dp).toInt() != dir) {
                val turn = cand.last()
                close()
                cand += turn
                cand += i
                dir = sign(dp).toInt()
                continue
            }
            cand += i
            if (dir == 0 && dp != 0.0) dir = sign(dp).toInt()
        }
        close()
        return groups
    }

    /** F5: the legs of [run] in tick order. */
    fun legs(run: Run, groups: List<MovingGroup>): List<Leg> {
        val legs = mutableListOf<Leg>()
        var start = run.firstTick
        val splits = groups.zipWithNext().mapNotNull { (g, h) ->
            if (g.direction != h.direction) reversalSplit(run.fixes, g, h) else stationStopSplit(run.fixes, g, h)
        }
        for (s in splits + run.lastTick) {
            legs += stretches.cut(run, groups, start, s)
            start = s + 1
        }
        return legs
    }

    /**
     * F5 rule 1: the tick of the on fix from G's first to H's last farthest along G's
     * direction, the earliest on a tie. When that fix is one of H's only, the turn had no
     * fix (a terminus in a tunnel) and the split is the tick before it. Never before G's
     * last fix: G's last fixes can have one progress (past a line's end, a repeated fix),
     * and the last of them would start the way back and could join it over a stay.
     */
    private fun reversalSplit(fx: List<OnFix>, g: MovingGroup, h: MovingGroup): Int {
        var turn = g.fixes.first()
        for (i in g.fixes.first()..h.fixes.last()) {
            if (fx[i].p * g.direction > fx[turn].p * g.direction) turn = i
        }
        val ofTheWayBack = turn in h.fixes && turn !in g.fixes
        return maxOf(if (ofTheWayBack) fx[turn].tick - 1 else fx[turn].tick, fx[g.fixes.last()].tick)
    }

    /**
     * F5 rule 2: the split tick when the on fixes from G's last to H's first (both included)
     * that are placed in one station span more than the limit, else null. Where those two
     * fixes lie, and what lies between the station's first and last fix, does not matter.
     * With more than one such station the one met first.
     */
    private fun stationStopSplit(fx: List<OnFix>, g: MovingGroup, h: MovingGroup): Int? {
        val seen = LinkedHashMap<Int, IntRange>() // station to its first and last fix, as met
        for (i in g.fixes.last()..h.fixes.first()) {
            val station = zones.stationAt(fx[i].pos) ?: continue
            seen[station] = (seen[station]?.first ?: i)..i
        }
        val stay = seen.values.firstOrNull { fx[it.last].tMs - fx[it.first].tMs > p.f5StationStopSplitS * 1000 } ?: return null
        // The tick nearest to the middle; twice the times, so nothing is rounded.
        val twiceMiddle = fx[stay.first].tMs + fx[stay.last].tMs
        return (fx[stay.first].tick..fx[stay.last].tick).minBy { abs(2 * infos[it].tMs - twiceMiddle) }
    }
}
