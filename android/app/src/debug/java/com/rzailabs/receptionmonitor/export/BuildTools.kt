package com.rzailabs.receptionmonitor.export

import android.content.Context
import com.rzailabs.receptionmonitor.privacy.PhonePrivacy
import com.rzailabs.receptionmonitor.rides.RideFilterRunner

/** Debug builds export a finished recording for the owner's field tests. */
object BuildTools {
    fun exporter(context: Context, runner: RideFilterRunner, privacy: PhonePrivacy?): RideExporter? =
        DebugRideExporter(context.applicationContext, runner, privacy)
}
