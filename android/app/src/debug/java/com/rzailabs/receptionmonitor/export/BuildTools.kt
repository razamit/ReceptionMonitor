package com.rzailabs.receptionmonitor.export

import android.content.Context
import com.rzailabs.receptionmonitor.privacy.PhonePrivacy
import com.rzailabs.receptionmonitor.recorder.store.RideStore

/** Debug builds export a finished recording for the owner's field tests. */
object BuildTools {
    fun exporter(context: Context, store: RideStore, privacy: () -> PhonePrivacy?): RideExporter? =
        DebugRideExporter(context.applicationContext, store, privacy)
}
