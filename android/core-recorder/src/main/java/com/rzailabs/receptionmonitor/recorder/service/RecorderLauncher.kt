package com.rzailabs.receptionmonitor.recorder.service

import android.app.Activity
import android.content.Context
import android.content.Intent
import androidx.core.content.ContextCompat

/**
 * The only way to start a recording: from a visible activity, after the rider pressed
 * Start and granted fine location. Play treats a location service started this way as
 * foreground access (decision 2).
 */
object RecorderLauncher {

    /** Returns false, and starts nothing, without consent or without fine location. */
    fun start(activity: Activity): Boolean {
        if ((activity.application as? RecorderHost)?.recordingAllowed() == false) return false
        if (!RecorderService.hasFineLocation(activity)) return false
        ContextCompat.startForegroundService(activity, intent(activity, RecorderService.ACTION_START))
        return true
    }

    fun stop(context: Context) {
        context.startService(intent(context, RecorderService.ACTION_STOP))
    }

    internal fun intent(context: Context, action: String): Intent =
        Intent(context, RecorderService::class.java).setAction(action)
}
