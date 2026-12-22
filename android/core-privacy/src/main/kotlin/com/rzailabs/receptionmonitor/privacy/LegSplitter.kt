package com.rzailabs.receptionmonitor.privacy

import kotlin.math.abs
import kotlin.math.sign

/** A moving group: indices into its run's fixes, in order, and its direction (+1 or -1). */
class MovingGroup(val fixes: List<Int>, val direction: Int)

/**
 * A leg of a run: tick range [firstTick, lastTick] (its core range), the indices of the
 * run's on fixes inside it, its moving fixes, and the directions of the moving groups
 * that hold its first and last moving fix (F7 headings, 0 when no group qualifies).
 */
class Leg(
    val run: Run,
    val firstTick: Int,
    val lastTick: Int,
    val onFixes: List<Int>,
    val movingFixes: List<Int>,
    val firstGroupDir: Int,
    val lastGroupDir: Int,
    var outcome: LegOutcome,
)

/** F4 (moving groups) and F5 (legs). */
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
            legs += makeLeg(run, groups, start, s)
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

    private fun makeLeg(run: Run, groups: List<MovingGroup>, first: Int, last: Int): Leg {
        val fx = run.fixes
        val inLeg = { i: Int -> fx[i].tick in first..last }
        val onFixes = fx.indices.filter(inLeg)
        val moving = groups.flatMap { it.fixes }.filter(inLeg).distinct().sorted()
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
        return Leg(run, first, last, onFixes, moving, firstDir, lastDir, outcome)
    }
}
