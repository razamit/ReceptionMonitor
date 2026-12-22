package com.rzailabs.receptionmonitor

import android.app.Application
import android.app.PendingIntent
import android.content.Intent
import com.rzailabs.receptionmonitor.recorder.service.RecorderHost
import com.rzailabs.receptionmonitor.recorder.session.RecordingManager
import com.rzailabs.receptionmonitor.recorder.session.RecorderStatus
import com.rzailabs.receptionmonitor.ui.MainActivity
import com.rzailabs.receptionmonitor.upload.work.UploadCycle
import com.rzailabs.receptionmonitor.upload.work.UploadHost
import com.rzailabs.receptionmonitor.upload.work.UploadScheduler
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch

open class ReceptionMonitorApp : Application(), RecorderHost, UploadHost {

    lateinit var container: AppContainer
        private set

    override val recordingManager: RecordingManager get() = container.recordingManager

    override val uploadCycle: UploadCycle? get() = container.upload?.cycle

    override fun onCreate() {
        super.onCreate()
        container = createContainer()
        // Close recordings a dead process left open, purge raw ticks past 7 days.
        container.scope.launch { container.recordingManager.housekeeping() }
        // A recording that ends may have rides to send; uploads wait while one runs. The
        // first idle value also schedules a run at app start (a recording closed by
        // housekeeping after a process death).
        if (container.upload != null) {
            container.scope.launch {
                container.recordingManager.status
                    .map { it is RecorderStatus.Recording || it is RecorderStatus.Starting }
                    .distinctUntilChanged()
                    .collect { running -> if (!running) UploadScheduler.now(this@ReceptionMonitorApp) }
            }
        }
    }

    /** Tests put in a container with their own upload transport. */
    protected open fun createContainer() = AppContainer(this)

    override fun recordingAllowed(): Boolean = container.consent.isGranted()

    override fun openAppIntent(): PendingIntent = PendingIntent.getActivity(
        this,
        0,
        Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )
}
