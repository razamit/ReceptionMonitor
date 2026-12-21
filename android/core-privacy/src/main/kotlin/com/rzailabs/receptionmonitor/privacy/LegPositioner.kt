package com.rzailabs.receptionmonitor.privacy

/** A tick of a leg with its track position (F8). [onFix] is set for gps ticks. */
class Placed(val tick: Int, val pos: TrackPos, val source: LocSource, val onFix: OnFix?)

/** F8: a track position for every tick of a leg that can have one, in tick order. */
internal object LegPositioner {

    fun place(leg: Leg, infos: List<TickInfo>, start: Extension?, end: Extension?): List<Placed> {
        val out = mutableListOf<Placed>()
        start?.ticks?.forEach { (t, pos) -> out += Placed(t, pos, LocSource.EXTRAPOLATED, null) }
        val fixes = leg.onFixes.map { leg.run.fixes[it] }
        for (k in fixes.indices) {
            val a = fixes[k]
            out += Placed(a.tick, a.pos, LocSource.GPS, a)
            if (k == fixes.lastIndex) break
            val b = fixes[k + 1]
            // b is the next on fix of the run, so its step starts at a.
            val step = b.stepFromPrev ?: throw FilterFailure(FilterError.INTERNAL)
            for (t in a.tick + 1 until b.tick) {
                val frac = (infos[t].tMs - a.tMs).toDouble() / (b.tMs - a.tMs)
                out += Placed(t, step.positionAt(frac * step.length), LocSource.INTERPOLATED, null)
            }
        }
        end?.ticks?.forEach { (t, pos) -> out += Placed(t, pos, LocSource.EXTRAPOLATED, null) }
        return out
    }
}
