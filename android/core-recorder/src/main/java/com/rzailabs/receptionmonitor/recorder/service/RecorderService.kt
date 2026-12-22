package com.rzailabs.receptionmonitor.recorder.service

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleService
import androidx.lifecycle.lifecycleScope
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.session.RecorderStatus
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch

/**
 * Foreground service of type location that runs a recording (decision 2, plan
 * section 3). It is not exported and is started only by [RecorderLauncher.start] from
 * a visible activity after the rider pressed Start. It returns START_NOT_STICKY, so
 * the system never restarts it in the background; a recording cut short that way is
 * closed as interrupted at the next start.
 */
class RecorderService : LifecycleService() {

    private val host: RecorderHost get() = application as RecorderHost
    private lateinit var notifications: RecordingNotifications
    private lateinit var wakeLock: RideWakeLock
    private var foreground = false
    private var sawRecording = false

    override fun onCreate() {
        super.onCreate()
        notifications = RecordingNotifications(this)
        wakeLock = RideWakeLock(this)
        lifecycleScope.launch {
            host.recordingManager.status.collectLatest { onStatus(it) }
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        super.onStartCommand(intent, flags, startId)
        when (intent?.action) {
            ACTION_START -> handleStart()
            ACTION_STOP -> handleStop()
            else -> if (!foreground) stopSelf()
        }
        return START_NOT_STICKY
    }

    private fun handleStart() {
        if (!host.recordingAllowed()) {
            // No consent to the current text: record nothing, never go foreground.
            host.recordingManager.startRefused()
            stopSelf()
            return
        }
        if (!hasFineLocation(this)) {
            // Without the permission a location FGS may not start, so startForeground is
            // not called and nothing records. RecorderLauncher.start checks the permission
            // before startForegroundService, so this path is not reached in practice; if
            // it ever is, the platform may report the missing startForeground.
            host.recordingManager.startRefused()
            stopSelf()
            return
        }
        // A new ride replaces the notice that the last one ended by itself.
        NotificationManagerCompat.from(this).cancel(RecordingNotifications.ENDED_NOTIFICATION_ID)
        if (!foreground) {
            try {
                ServiceCompat.startForeground(
                    this,
                    RecordingNotifications.NOTIFICATION_ID,
                    notifications.build(RecorderStatus.Starting, host.openAppIntent()),
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION,
                )
            } catch (e: RuntimeException) {
                // SecurityException, or ForegroundServiceStartNotAllowedException when the
                // start arrived after the app left the screen. Record nothing.
                host.recordingManager.startRefused()
                stopSelf()
                return
            }
            foreground = true
            wakeLock.acquire()
        }
        lifecycleScope.launch {
            try {
                host.recordingManager.start()
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                stopRecordingService()
                return@launch
            }
            // The recording may already have ended (low battery at tick 0) before the
            // status collector saw it as Recording; leave the foreground in that case.
            sawRecording = true
            val now = host.recordingManager.status.value
            if (now is RecorderStatus.Idle) {
                notifyIfEndedByItself(now)
                stopRecordingService()
            }
        }
    }

    private fun handleStop() {
        lifecycleScope.launch {
            host.recordingManager.stop(EndReason.USER)
            // A Start that came in meanwhile owns the service now.
            if (host.recordingManager.status.value is RecorderStatus.Idle) stopRecordingService()
        }
    }

    private fun onStatus(status: RecorderStatus) {
        when (status) {
            is RecorderStatus.Recording -> {
                sawRecording = true
                if (foreground) notifications.update(status, host.openAppIntent())
            }
            // The recording ended by itself (stop rule, error): leave the foreground.
            is RecorderStatus.Idle -> if (sawRecording) {
                notifyIfEndedByItself(status)
                stopRecordingService()
            }
            else -> Unit
        }
    }

    /** A stop rule or an error ended the recording: tell the rider, who may still be on the train. */
    private fun notifyIfEndedByItself(status: RecorderStatus.Idle) {
        val reason = status.lastEnd ?: return
        if (reason != EndReason.USER) notifications.showEnded(reason, host.openAppIntent())
    }

    private fun stopRecordingService() {
        wakeLock.release()
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        foreground = false
        stopSelf()
    }

    override fun onDestroy() {
        wakeLock.release()
        // Destroyed while starting or recording (such as by the system): close the
        // recording; a start still running finishes first (stop waits for it). The
        // manager outlives the service, so this runs after the service is gone.
        val manager = host.recordingManager
        val status = manager.status.value
        if (status is RecorderStatus.Recording || status is RecorderStatus.Starting) {
            orphanScope.launch { manager.stop(EndReason.SERVICE_DESTROYED) }
        }
        super.onDestroy()
    }

    companion object {
        const val ACTION_START = "com.rzailabs.receptionmonitor.recorder.START"
        const val ACTION_STOP = "com.rzailabs.receptionmonitor.recorder.STOP"

        private val orphanScope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

        fun hasFineLocation(context: Context): Boolean =
            ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION) ==
                PackageManager.PERMISSION_GRANTED
    }
}
