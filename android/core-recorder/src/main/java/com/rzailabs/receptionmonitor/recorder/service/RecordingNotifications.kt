package com.rzailabs.receptionmonitor.recorder.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import com.rzailabs.receptionmonitor.recorder.R
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.session.GpsState
import com.rzailabs.receptionmonitor.recorder.session.RecorderStatus

/**
 * The ongoing notification of a recording, with a Stop action. Updated only when
 * the text changes, not at every tick. A recording that ends by itself (a stop rule or
 * an error) also posts a separate, alerting notification, so a ride is never cut
 * without the rider noticing.
 */
class RecordingNotifications(private val context: Context) {

    private var lastText: String? = null

    init {
        val channel = NotificationChannel(
            CHANNEL_ID,
            context.getString(R.string.recorder_channel_name),
            NotificationManager.IMPORTANCE_LOW,
        ).apply { setShowBadge(false) }
        val ended = NotificationChannel(
            ENDED_CHANNEL_ID,
            context.getString(R.string.recorder_ended_channel_name),
            NotificationManager.IMPORTANCE_HIGH,
        )
        context.getSystemService(NotificationManager::class.java).apply {
            createNotificationChannel(channel)
            createNotificationChannel(ended)
        }
    }

    /** Tells the rider the recording stopped by itself and how to go on. */
    fun showEnded(reason: EndReason, openApp: PendingIntent) {
        val text = context.getString(R.string.recorder_ended_text, context.getString(endReasonText(reason)))
        val notification = NotificationCompat.Builder(context, ENDED_CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_recorder_notification)
            .setContentTitle(context.getString(R.string.recorder_ended_title))
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setCategory(NotificationCompat.CATEGORY_STATUS)
            .setAutoCancel(true)
            .setContentIntent(openApp)
            .build()
        val manager = NotificationManagerCompat.from(context)
        if (!manager.areNotificationsEnabled()) return
        try {
            manager.notify(ENDED_NOTIFICATION_ID, notification)
        } catch (e: SecurityException) {
            // POST_NOTIFICATIONS denied: the Ride tab still shows how the recording ended.
        }
    }

    private fun endReasonText(reason: EndReason): Int = when (reason) {
        EndReason.NO_FIX_AFTER_FIX -> R.string.recorder_end_no_fix_after_fix
        EndReason.NO_FIX_FROM_START -> R.string.recorder_end_no_fix_from_start
        EndReason.MAX_DURATION -> R.string.recorder_end_max_duration
        EndReason.LOW_BATTERY -> R.string.recorder_end_low_battery
        else -> R.string.recorder_end_other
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
        const val ENDED_CHANNEL_ID = "recording_ended"
        const val ENDED_NOTIFICATION_ID = 1002
    }
}
