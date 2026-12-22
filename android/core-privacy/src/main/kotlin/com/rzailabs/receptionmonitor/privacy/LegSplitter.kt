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

/** F4 (moving groups) and F5 (legs, cut into train stretches). */
internal class LegSplitter(
    private val zones: StationZones,
    private val p: FilterParams,
    infos: List<TickInfo>,
) {
    /** offBefore[i] = number of off ticks with index below i. */
    private val offBefore = IntArray(infos.size + 1).also { a ->
        for (i in infos.indices) a[i + 1] = a[i] + if (infos[i].cls == TickClass.OFF) 1 else 0
    }
    private val tickTimes = LongArray(infos.size) { infos[it].tMs }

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

    fun legs(run: Run, groups: List<MovingGroup>): List<Leg> {
        val fx = run.fixes
        val splits = mutableListOf<Int>()
        for (k in 0 until groups.size - 1) {
            val g = groups[k]
            val h = groups[k + 1]
            val split = if (g.direction != h.direction) {
                var best = g.fixes.first()
                for (i in g.fixes.first()..h.fixes.last()) {
                    if (fx[i].p * g.direction > fx[best].p * g.direction) best = i
                }
                fx[best].tick
            } else {
                stationStopSplit(fx, g.fixes.last(), h.fixes.first())
            }
            if (split != null) splits += split
        }
        val legs = mutableListOf<Leg>()
        var start = run.firstTick
        for (s in splits + run.lastTick) {
            if (s < start) continue
            legs += trainStretches(run, groups, start, s)
            start = s + 1
        }
        return legs
    }

    private fun stationStopSplit(fx: List<OnFix>, gLast: Int, hFirst: Int): Int? {
        val t0 = fx[gLast].tMs
        val t1 = fx[hFirst].tMs
        if (t1 - t0 <= p.f5StationStopSplitS * 1000) return null
        val station = zones.stationAt(fx[gLast].pos) ?: return null
        for (i in gLast..hFirst) if (zones.stationAt(fx[i].pos) != station) return null
        val mean = (t0 + t1) / 2.0
        var best = fx[gLast].tick
        for (t in fx[gLast].tick..fx[hFirst].tick) {
            if (abs(tickTimes[t] - mean) < abs(tickTimes[best] - mean)) best = t
        }
        return best
    }

    /**
     * F5 step 3: cut the split range [first, last] (ticks) into train stretches. Two
     * consecutive moving fixes that share no moving group stay in one leg only when every
     * step between consecutive on fixes from one to the other is a train step. A split
     * range without moving fixes stays one leg over the whole range.
     */
    private fun trainStretches(run: Run, groups: List<MovingGroup>, first: Int, last: Int): List<Leg> {
        val fx = run.fixes
        val inRange = { i: Int -> fx[i].tick in first..last }
        val fixes = fx.indices.filter(inRange)
        val moving = groups.flatMap { it.fixes }.filter(inRange).distinct().sorted()
        if (moving.isEmpty()) {
            return listOf(makeLeg(run, groups, first, last, fixes, moving, first, last, outerFirst = true, outerLast = true))
        }
        val member = HashMap<Int, MutableSet<Int>>()
        for ((gi, g) in groups.withIndex()) for (k in g.fixes) member.getOrPut(k) { mutableSetOf() } += gi
        val pieces = mutableListOf<List<Int>>()
        var cur = mutableListOf(moving[0])
        for (j in 1 until moving.size) {
            val a = moving[j - 1]
            val b = moving[j]
            if (member.getValue(a).none { it in member.getValue(b) }) {
                val joined = (a until b).all { trainStep(fx[it], fx[it + 1]) }
                if (!joined) {
                    pieces += cur
                    cur = mutableListOf()
                }
            }
            cur += b
        }
        pieces += cur
        return pieces.mapIndexed { i, mv ->
            val lo = fx[mv.first()].tick
            val hi = fx[mv.last()].tick
            makeLeg(
                run, groups, lo, hi, fixes.filter { fx[it].tick in lo..hi }, mv, first, last,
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
