package com.rzailabs.receptionmonitor.recorder.service

import android.content.Context
import android.os.PowerManager
import com.rzailabs.receptionmonitor.model.RecordingParams

/**
 * Partial wake lock for the length of a ride (plan section 3), so the tick loop keeps
 * running with the screen off. It times out a little after the 5 hour limit, in case
 * a release is ever missed.
 */
class RideWakeLock(context: Context, params: RecordingParams = RecordingParams.DEFAULT) {

    private val lock: PowerManager.WakeLock =
        context.getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "ReceptionMonitor:ride")
            .apply { setReferenceCounted(false) }

    private val timeoutMs = (params.maxRecordingS + 10 * 60) * 1000L

    val isHeld: Boolean get() = lock.isHeld

    fun acquire() = lock.acquire(timeoutMs)

    fun release() {
        if (lock.isHeld) lock.release()
    }
}
