package com.rzailabs.receptionmonitor.recorder.session

import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.model.RecordingParams

/**
 * When a recording ends by itself (plan section 3). Pure; times are on the monotonic
 * clock in milliseconds. Stop by the rider is handled by the caller.
 */
class StopPolicy(private val params: RecordingParams = RecordingParams.DEFAULT) {

    /**
     * True once the next tick would fall at or past the 5 hour limit. The session asks
     * this before taking a tick, so a full recording stores at most
     * maxRecordingS / tickS ticks (3,600), the server's samples-per-ride limit.
     */
    fun reachedMaxDuration(startElapsedMs: Long, nowElapsedMs: Long): Boolean =
        nowElapsedMs - startElapsedMs >= params.maxRecordingS * 1000L

    fun check(
        startElapsedMs: Long,
        nowElapsedMs: Long,
        lastOnTrackFixElapsedMs: Long?,
        device: DeviceReading?,
    ): EndReason? {
        val running = nowElapsedMs - startElapsedMs
        if (reachedMaxDuration(startElapsedMs, nowElapsedMs)) return EndReason.MAX_DURATION
        val pct = device?.batteryPct
        if (pct != null && pct < params.batteryStopRidePct && device.charging != true) {
            return EndReason.LOW_BATTERY
        }
        if (lastOnTrackFixElapsedMs == null) {
            if (running >= params.endAfterNoFixFromStartS * 1000L) return EndReason.NO_FIX_FROM_START
        } else if (nowElapsedMs - lastOnTrackFixElapsedMs >= params.endAfterNoFixOnceFixedS * 1000L) {
            return EndReason.NO_FIX_AFTER_FIX
        }
        return null
    }
}
