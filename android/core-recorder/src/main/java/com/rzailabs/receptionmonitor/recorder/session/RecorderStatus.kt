package com.rzailabs.receptionmonitor.recorder.session

import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.TickReadings

/** What the recorder is doing, for the UI and the notification. */
sealed interface RecorderStatus {

    data class Idle(val lastEnd: EndReason? = null) : RecorderStatus

    data object Starting : RecorderStatus

    data class Recording(
        val recordingId: String,
        val startedWallMs: Long,
        val runningS: Long,
        val tickCount: Int,
        /** Ticks that carried a fix at most 5 s old (F1 age). */
        val freshFixTicks: Int,
        /** Newest fix at the last tick, shown to the rider only. */
        val lastFix: RawFix?,
        /** Age of [lastFix] at the last tick, in seconds. */
        val lastFixAgeS: Long?,
        val gps: GpsState,
        /** Radio, network, test and device values of the last tick, shown to the rider only. */
        val readings: TickReadings? = null,
    ) : RecorderStatus

    data object Stopping : RecorderStatus
}

enum class GpsState {
    /** No fix yet in this recording. */
    WAITING,
    /** A usable fix at the last tick. */
    FIX,
    /** Had fixes, but none usable at the last tick (tunnel, inside a carriage). */
    LOST,
}
