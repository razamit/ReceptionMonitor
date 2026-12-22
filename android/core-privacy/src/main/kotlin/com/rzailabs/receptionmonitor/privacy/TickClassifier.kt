package com.rzailabs.receptionmonitor.privacy

import kotlin.math.abs

enum class TickClass { ON, OFF, NO_FIX }

/**
 * One tick after F1 and F2. [nearest] is the nearest track of a usable fix (null for a
 * tick without a usable fix). [speed] counts a missing or negative speed as 0.
 */
class TickInfo(
    val index: Int,
    val tMs: Long,
    val cls: TickClass,
    val fix: FilterFix?,
    val nearest: LineHit?,
    val speed: Double,
)

/** F11 input checks, then F1 (usable fix) and F2 (corridor) for every tick. */
internal class TickClassifier(
    private val bundle: GeometryBundle,
    private val p: FilterParams,
) {
    /** Throws [FilterFailure] with the F11 code when the recording cannot be filtered. */
    fun validate(rec: FilterRecording) {
        if (rec.geomVersion != bundle.geomVersion) throw FilterFailure(FilterError.GEOM_VERSION)
        if (rec.filterVersion != p.filterVersion) throw FilterFailure(FilterError.FILTER_VERSION)
        if (rec.wallMsAtT0 == null) throw FilterFailure(FilterError.BAD_WALL_CLOCK)
        val ticks = rec.ticks ?: throw FilterFailure(FilterError.BAD_TICKS)
        var last: Long? = null
        for (t in ticks) {
            val tMs = t.tMs ?: throw FilterFailure(FilterError.BAD_TICK)
            if (last != null && tMs <= last) throw FilterFailure(FilterError.TICK_ORDER)
            last = tMs
            val fx = t.fix ?: continue
            val ok = finite(fx.lat) && finite(fx.lon) && finite(fx.accM) && fx.fixTMs != null &&
                fx.mock != null && (!fx.speedPresent || finite(fx.speedMps))
            if (!ok) throw FilterFailure(FilterError.BAD_FIX)
        }
        if (ticks.isNotEmpty() && ticks.last().tMs!! - ticks.first().tMs!! > p.maxRecordingS * 1000) {
            throw FilterFailure(FilterError.TOO_LONG_RECORDING)
        }
    }

    fun classify(ticks: List<FilterTick>): List<TickInfo> {
        var lastUsableFixT: Long? = null
        return ticks.mapIndexed { i, t ->
            val tMs = t.tMs!!
            val fx = t.fix
            if (fx == null || !usable(fx, tMs, lastUsableFixT)) {
                TickInfo(i, tMs, TickClass.NO_FIX, fx, null, 0.0)
            } else {
                lastUsableFixT = fx.fixTMs!!
                val hit = bundle.nearestTrack(fx.lat!!, fx.lon!!)
                val speed = if (fx.speedPresent && fx.speedMps!! >= 0) fx.speedMps else 0.0
                TickInfo(i, tMs, corridorClass(hit, fx.accM!!), fx, hit, speed)
            }
        }
    }

    /** F1. The duplicate check compares with the last fix that F1 accepted. */
    private fun usable(fx: FilterFix, tMs: Long, lastUsableFixT: Long?): Boolean {
        if (fx.accM!! > p.f1MaxAccuracyM) return false
        val age = tMs - fx.fixTMs!!
        if (age < 0 || age > p.f1MaxFixAgeS * 1000) return false
        if (p.f1RejectMock && fx.mock!!) return false
        if (lastUsableFixT != null && fx.fixTMs <= lastUsableFixT) return false
        return true
    }

    /**
     * F2 for a usable fix. A fix more than corridor plus accuracy from every track is off
     * first, even above a deep tunnel; the tunnel rule only covers the band near it.
     */
    fun corridorClass(hit: LineHit, accM: Double): TickClass {
        if (hit.d > p.f2CorridorM + accM) return TickClass.OFF
        if (inDeepTunnel(hit)) return TickClass.NO_FIX
        if (hit.d <= p.f2CorridorM) return TickClass.ON
        return TickClass.NO_FIX
    }

    /** Inside a tunnel range and more than the portal distance from each of its portals. */
    private fun inDeepTunnel(hit: LineHit): Boolean {
        val line = bundle.lines[hit.line]
        val start = line.ms[0]
        for (r in line.tunnels) {
            if (hit.m < r[0] || hit.m > r[1]) continue
            val deep = r.all { end ->
                val portal = abs(end - start) > 1.0 && abs(end - line.lengthM) > 1.0
                !portal || abs(hit.m - end) > p.f2TunnelPortalM
            }
            if (deep) return true
        }
        return false
    }

    private fun finite(x: Double?) = x != null && x.isFinite()
}
