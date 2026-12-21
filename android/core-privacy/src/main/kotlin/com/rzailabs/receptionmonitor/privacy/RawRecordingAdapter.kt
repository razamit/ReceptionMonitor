package com.rzailabs.receptionmonitor.privacy

import com.rzailabs.receptionmonitor.model.RawTick

/**
 * Turns the recorder's raw ticks into the filter's input. Time 0 is the recording's
 * start on the monotonic clock, so `t_ms` and `fix_t_ms` are counted from it.
 *
 * A fix without an accuracy cannot pass F1, so it becomes a tick without a fix rather
 * than a malformed fix that would fail the whole recording (F11). Every other value is
 * passed on as it is, so a broken one still fails closed.
 */
object RawRecordingAdapter {
    fun toRecording(
        ticks: List<RawTick>,
        startElapsedMs: Long,
        startWallMs: Long,
        filterVersion: Int,
        geomVersion: String,
    ) = FilterRecording(
        filterVersion = filterVersion,
        geomVersion = geomVersion,
        wallMsAtT0 = startWallMs,
        ticks = ticks.map { t ->
            val fx = t.fix?.takeIf { it.accuracyM != null }
            FilterTick(
                tMs = t.elapsedMs - startElapsedMs,
                fix = fx?.let {
                    FilterFix(
                        lat = it.lat,
                        lon = it.lon,
                        accM = it.accuracyM!!.toDouble(),
                        fixTMs = it.elapsedMs - startElapsedMs,
                        speedMps = it.speedMps?.toDouble(),
                        speedPresent = it.speedMps != null,
                        mock = it.isMock,
                    )
                },
            )
        },
    )
}
