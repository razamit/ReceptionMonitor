package com.rzailabs.receptionmonitor

import android.app.Application
import android.app.PendingIntent
import android.content.Intent
import com.rzailabs.receptionmonitor.recorder.service.RecorderHost
import com.rzailabs.receptionmonitor.recorder.session.RecordingManager
import com.rzailabs.receptionmonitor.ui.MainActivity
import kotlinx.coroutines.launch

class ReceptionMonitorApp : Application(), RecorderHost {

    lateinit var container: AppContainer
        private set

    override val recordingManager: RecordingManager get() = container.recordingManager

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
        // Close recordings a dead process left open, purge raw ticks past 7 days.
        container.scope.launch { container.recordingManager.housekeeping() }
    }

    override fun recordingAllowed(): Boolean = container.consent.isGranted()

    override fun openAppIntent(): PendingIntent = PendingIntent.getActivity(
        this,
        0,
        Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )
}
