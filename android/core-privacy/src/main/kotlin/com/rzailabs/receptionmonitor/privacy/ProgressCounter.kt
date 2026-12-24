package com.rzailabs.receptionmonitor.privacy

import kotlin.math.sign

/** What a fix knows of the way so far: the progress [p] and the [orientation] at it. */
class Progress(val p: Double, val orientation: Int)

/**
 * Progress P of SPEC.md section 3: the distance travelled along the track inside a run,
 * counted negative on the way back. The orientation (+1 when rising chainage counts as
 * forward) belongs to a fix and is carried over every junction by the way the two lines run
 * there, so it never depends on what the recording holds before.
 */
internal class ProgressCounter(private val bundle: GeometryBundle, private val p: FilterParams) {

    /** The sign of each junction entry, under both ways over it. */
    private val signs = HashMap<Pair<TrackPos, TrackPos>, Int>().also { table ->
        for (j in bundle.junctions) {
            val s = junctionSign(j)
            table[TrackPos(j.a, j.aM) to TrackPos(j.b, j.bM)] = s
            table[TrackPos(j.b, j.bM) to TrackPos(j.a, j.aM)] = s
        }
    }

    /** The value after [step] from a fix with [before], [seconds] between the two fixes. */
    fun after(before: Progress, step: Step, seconds: Double): Progress {
        var value = before.p
        var o = before.orientation
        var last: Stretch? = null
        for (visit in step.visits) {
            last?.let { o *= crossingSign(it, visit, seconds) }
            value += o * (visit.toM - visit.fromM)
            last = visit
        }
        return Progress(value, o)
    }

    /**
     * +1 when the chainages of the two lines rise the same way through the junction, -1 when
     * they rise opposite ways, from the bundle geometry [WAY_M] to each side.
     */
    private fun junctionSign(j: Junction): Int {
        val scale = GeometryBundle.scaleAt(bundle.pointAt(TrackPos(j.a, j.aM))[0])
        val (xa, ya) = way(j.a, j.aM, scale)
        val (xb, yb) = way(j.b, j.bM, scale)
        return if (xa * xb + ya * yb >= 0) 1 else -1
    }

    private fun way(line: Int, m: Double, scale: Scale): Pair<Double, Double> {
        val from = bundle.pointAt(TrackPos(line, m - WAY_M))
        val to = bundle.pointAt(TrackPos(line, m + WAY_M))
        return (to[1] - from[1]) * scale.kx to (to[0] - from[0]) * scale.ky
    }

    /**
     * What going over the junction from the end of visit [k] to the start of visit [l]
     * multiplies the orientation by: the junction's sign, or its opposite when the train
     * turned off there over a track the bundle lacks. For that both ends lie on the side
     * where the lines run together, each more than the corridor from the other line, and a
     * train can have made the way between them in [seconds]. The ends are positions on the
     * lines where the step enters [k] and leaves [l], never the fixes.
     */
    private fun crossingSign(k: Stretch, l: Stretch, seconds: Double): Int {
        val s = signs.getValue(TrackPos(k.line, k.toM) to TrackPos(l.line, l.fromM))
        if (sign(k.fromM - k.toM) * sign(l.toM - l.fromM) != s.toDouble()) return s
        val start = bundle.pointAt(TrackPos(k.line, k.fromM))
        val end = bundle.pointAt(TrackPos(l.line, l.toM))
        val turnOff = bundle.lineDistance(l.line, start[0], start[1]).d > p.f2CorridorM &&
            bundle.lineDistance(k.line, end[0], end[1]).d > p.f2CorridorM &&
            GeometryBundle.pointDistance(start, end) <= p.f7MaxFitSpeedMps * seconds
        return if (turnOff) -s else s
    }

    private companion object {
        /** How far to each side of a junction a line's direction is taken (SPEC.md). */
        const val WAY_M = 50.0
    }
}
