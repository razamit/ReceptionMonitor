package com.rzailabs.receptionmonitor.recorder.clock

import android.os.SystemClock

/**
 * The two clocks of a recording. [elapsedMs] is monotonic and keeps counting in deep
 * sleep; offsets, fix ages and stop rules use it. [wallMs] is used only for the
 * started hour and for local display. Tests use a fake.
 */
interface RecorderClock {
    fun elapsedMs(): Long
    fun wallMs(): Long
}

object SystemRecorderClock : RecorderClock {
    override fun elapsedMs(): Long = SystemClock.elapsedRealtime()
    override fun wallMs(): Long = System.currentTimeMillis()
}
