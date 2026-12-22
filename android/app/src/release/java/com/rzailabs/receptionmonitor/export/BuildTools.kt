package com.rzailabs.receptionmonitor.export

import android.content.Context
import com.rzailabs.receptionmonitor.privacy.PhonePrivacy
import com.rzailabs.receptionmonitor.rides.RideFilterRunner

/** Release builds carry no raw export: raw GPS never leaves the phone (plan section 4). */
object BuildTools {
    @Suppress("UNUSED_PARAMETER")
    fun exporter(context: Context, runner: RideFilterRunner, privacy: PhonePrivacy?): RideExporter? = null
}
