package com.rzailabs.receptionmonitor.privacy

/**
 * An on fix inside a run: its F8a position, its F2 distance [d] (to the nearest track),
 * its progress [p] and the step from the previous on fix of the run (null for the first).
 */
class OnFix(
    val tick: Int,
    val tMs: Long,
    val pos: TrackPos,
    val d: Double,
    val speed: Double,
    val p: Double,
    val stepFromPrev: Step?,
)

/** A run of on fixes with the orientation each line got inside it (F3, progress P). */
class Run(val fixes: List<OnFix>, val orientation: Map<Int, Int>) {
    val firstTick: Int get() = fixes.first().tick
    val lastTick: Int get() = fixes.last().tick
}

/** F8a (line choice of an on fix), F3 (runs) and progress P. */
internal class RunBuilder(
    private val bundle: GeometryBundle,
    private val graph: TrackGraph,
    private val p: FilterParams,
) {
    private class Building(first: OnFix) {
        val fixes = mutableListOf(first)
        val orientation = mutableMapOf<Int, Int>()
        var lastSign = 1
        fun toRun() = Run(fixes.toList(), orientation.toMap())
    }

    fun build(infos: List<TickInfo>): List<Run> {
        val runs = mutableListOf<Run>()
        var cur: Building? = null
        var offSince = 0
        val maxGapMs = p.f3MaxOnGapS * 1000
        for (info in infos) {
            when (info.cls) {
                TickClass.OFF -> offSince++
                TickClass.NO_FIX -> Unit
                TickClass.ON -> {
                    var joined = false
                    val c = cur
                    if (c != null && offSince < p.f3OffFixesToEndRun && info.tMs - c.fixes.last().tMs <= maxGapMs) {
                        val last = c.fixes.last()
                        val pos = place(info, last.pos.line)
                        val step = graph.step(last.pos, pos)
                        if (step != null) {
                            c.fixes += OnFix(info.index, info.tMs, pos, info.nearest!!.d, info.speed, advance(c, last.p, step), step)
                            joined = true
                        }
                    }
                    if (!joined) {
                        c?.let { runs += it.toRun() }
                        val hit = info.nearest!!
                        cur = Building(OnFix(info.index, info.tMs, TrackPos(hit.line, hit.m), hit.d, info.speed, 0.0, null))
                    }
                    offSince = 0
                }
            }
        }
        cur?.let { runs += it.toRun() }
        return runs
    }

    /** F8a: stay on the previous fix's line unless the nearest track is [f8LineSwitchM] closer. */
    private fun place(info: TickInfo, prevLine: Int): TrackPos {
        val hit = info.nearest!!
        if (prevLine != hit.line) {
            val fx = info.fix!!
            val onPrev = bundle.lineDistance(prevLine, fx.lat!!, fx.lon!!)
            if (onPrev.d < hit.d + p.f8LineSwitchM) return TrackPos(prevLine, onPrev.m)
        }
        return TrackPos(hit.line, hit.m)
    }

    /** Progress after a step, with the per-line orientation of the run. */
    private fun advance(run: Building, from: Double, step: Step): Double {
        var pv = from
        for (st in step.stretches) {
            val o = run.orientation.getOrPut(st.line) { st.dir * run.lastSign }
            pv += o * st.dir * st.length
            run.lastSign = o * st.dir
        }
        return pv
    }
}
