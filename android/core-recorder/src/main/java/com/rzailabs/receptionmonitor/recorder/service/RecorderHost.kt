package com.rzailabs.receptionmonitor.recorder.service

import android.app.PendingIntent
import com.rzailabs.receptionmonitor.recorder.session.RecordingManager

/**
 * Implemented by the app's Application class, so the service reaches the one
 * process-wide [RecordingManager] without a DI framework.
 */
interface RecorderHost {
    val recordingManager: RecordingManager

    /** Opens the app's recording screen from the notification. */
    fun openAppIntent(): PendingIntent
}
