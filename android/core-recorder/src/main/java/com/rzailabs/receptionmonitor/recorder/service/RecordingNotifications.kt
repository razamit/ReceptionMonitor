package com.rzailabs.receptionmonitor.recorder.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import com.rzailabs.receptionmonitor.recorder.R
import com.rzailabs.receptionmonitor.recorder.session.GpsState
import com.rzailabs.receptionmonitor.recorder.session.RecorderStatus

/**
 * The ongoing notification of a recording, with a Stop action. Updated only when
 * the text changes, not at every tick.
 */
class RecordingNotifications(private val context: Context) {

    private var lastText: String? = null

    init {
        val channel = NotificationChannel(
            CHANNEL_ID,
            context.getString(R.string.recorder_channel_name),
            NotificationManager.IMPORTANCE_LOW,
        ).apply { setShowBadge(false) }
        context.getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
    }

    fun build(status: RecorderStatus, openApp: PendingIntent): Notification {
        val text = text(status)
        lastText = text
        val stop = PendingIntent.getService(
            context, 1, RecorderLauncher.intent(context, RecorderService.ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val builder = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_recorder_notification)
            .setContentTitle(context.getString(R.string.recorder_notification_title))
            .setContentText(text)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .setContentIntent(openApp)
            .addAction(0, context.getString(R.string.recorder_action_stop), stop)
        if (status is RecorderStatus.Recording) {
            builder.setWhen(status.startedWallMs).setUsesChronometer(true).setShowWhen(true)
        }
        return builder.build()
    }

    fun update(status: RecorderStatus, openApp: PendingIntent) {
        if (text(status) == lastText) return
        val manager = NotificationManagerCompat.from(context)
        if (manager.areNotificationsEnabled()) {
            try {
                manager.notify(NOTIFICATION_ID, build(status, openApp))
            } catch (e: SecurityException) {
                // POST_NOTIFICATIONS denied: the service keeps its first notification.
            }
        }
    }

    private fun text(status: RecorderStatus): String = when (status) {
        is RecorderStatus.Recording -> when (status.gps) {
            GpsState.WAITING -> context.getString(R.string.recorder_gps_waiting)
            GpsState.FIX -> context.getString(R.string.recorder_gps_fix)
            GpsState.LOST -> context.getString(R.string.recorder_gps_lost)
        }
        else -> context.getString(R.string.recorder_starting)
    }

    companion object {
        const val CHANNEL_ID = "recording"
        const val NOTIFICATION_ID = 1001
    }
}
