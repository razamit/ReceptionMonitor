package com.rzailabs.receptionmonitor.privacy

/**
 * An on fix inside a run: its F8a position, its F2 distance [d] (to the nearest track, also
 * when F8a keeps it on another line), its [progress] and the step from the previous on fix
 * of the run (null for the first).
 */
class OnFix(
    val tick: Int,
    val tMs: Long,
    val pos: TrackPos,
    val d: Double,
    val speed: Double,
    val progress: Progress,
    val stepFromPrev: Step?,
) {
    val p: Double get() = progress.p

    /** +1 when rising chainage counts as forward at this fix, -1 when it counts as back. */
    val orientation: Int get() = progress.orientation
}

/** A run of on fixes (F3). */
class Run(val fixes: List<OnFix>) {
    val firstTick: Int get() = fixes.first().tick
    val lastTick: Int get() = fixes.last().tick
}

/** F8a (line choice of an on fix) and F3 (runs). */
internal class RunBuilder(
    private val bundle: GeometryBundle,
    private val graph: TrackGraph,
    private val progress: ProgressCounter,
    private val p: FilterParams,
) {
    fun build(infos: List<TickInfo>): List<Run> {
        val runs = mutableListOf<MutableList<OnFix>>()
        var offSince = 0
        for (info in infos) {
            when (info.cls) {
                TickClass.OFF -> offSince++
                TickClass.NO_FIX -> Unit
                TickClass.ON -> {
                    val last = runs.lastOrNull()?.last()
                    val next = if (last != null && offSince < p.f3OffFixesToEndRun) follow(last, info) else null
                    if (next != null) runs.last() += next else runs += mutableListOf(first(info))
                    offSince = 0
                }
            }
        }
        return runs.map { Run(it) }
    }

    /** The first on fix of a run: on its nearest track, P = 0, rising chainage is forward. */
    private fun first(info: TickInfo): OnFix {
        val hit = info.nearest!!
        return OnFix(info.index, info.tMs, TrackPos(hit.line, hit.m), hit.d, info.speed, Progress(0.0, 1), null)
    }

    /** The on fix after [last] in its run; null when the gap is too long or no step exists. */
    private fun follow(last: OnFix, info: TickInfo): OnFix? {
        if (info.tMs - last.tMs > p.f3MaxOnGapS * 1000) return null
        val pos = place(info, last.pos.line)
        val step = graph.step(last.pos, pos) ?: return null
        val now = progress.after(last.progress, step, (info.tMs - last.tMs) / 1000.0)
        return OnFix(info.index, info.tMs, pos, info.nearest!!.d, info.speed, now, step)
    }

    /** F8a: stay on the previous fix's line unless the nearest track is [FilterParams.f8LineSwitchM] closer. */
    private fun place(info: TickInfo, prevLine: Int): TrackPos {
        val hit = info.nearest!!
        if (prevLine != hit.line) {
            val fx = info.fix!!
            val onPrev = bundle.lineDistance(prevLine, fx.lat!!, fx.lon!!)
            if (onPrev.d < hit.d + p.f8LineSwitchM) return TrackPos(prevLine, onPrev.m)
        }
        return TrackPos(hit.line, hit.m)
    }
}
