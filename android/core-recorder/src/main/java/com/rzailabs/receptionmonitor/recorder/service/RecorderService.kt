package com.rzailabs.receptionmonitor.recorder.service

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleService
import androidx.lifecycle.lifecycleScope
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.session.RecorderStatus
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
        if (!hasFineLocation(this)) {
            // Without the permission a location FGS may not start; never record.
            stopSelf()
            return
        }
        ServiceCompat.startForeground(
            this,
            RecordingNotifications.NOTIFICATION_ID,
            notifications.build(RecorderStatus.Starting, host.openAppIntent()),
            ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION,
        )
        foreground = true
        wakeLock.acquire()
        lifecycleScope.launch {
            try {
                host.recordingManager.start()
            } catch (e: Exception) {
                stopRecordingService()
            }
        }
    }

    private fun handleStop() {
        lifecycleScope.launch {
            host.recordingManager.stop(EndReason.USER)
            stopRecordingService()
        }
    }

    private fun onStatus(status: RecorderStatus) {
        when (status) {
            is RecorderStatus.Recording -> {
                sawRecording = true
                if (foreground) notifications.update(status, host.openAppIntent())
            }
            // The recording ended by itself (stop rule, error): leave the foreground.
            is RecorderStatus.Idle -> if (sawRecording) stopRecordingService()
            else -> Unit
        }
    }

    private fun stopRecordingService() {
        wakeLock.release()
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        foreground = false
        stopSelf()
    }

    override fun onDestroy() {
        wakeLock.release()
        // Destroyed while recording (such as by the system): close the recording. The
        // manager outlives the service, so this runs after the service is gone.
        val manager = host.recordingManager
        if (manager.status.value is RecorderStatus.Recording) {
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
