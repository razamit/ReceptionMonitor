package com.rzailabs.receptionmonitor.export

import android.app.Activity

/**
 * Debug-only export of one finished recording: raw local data plus the privacy filter
 * output, zipped and handed to the share sheet. Only the debug build type provides an
 * implementation (src/debug); [BuildTools.exporter] is null in release builds.
 */
interface RideExporter {
    /** Writes the zip and opens the share sheet. Returns false when nothing could be exported. */
    suspend fun exportAndShare(activity: Activity, recordingId: String): Boolean
}
