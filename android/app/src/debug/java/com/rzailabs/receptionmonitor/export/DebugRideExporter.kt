package com.rzailabs.receptionmonitor.export

import android.app.Activity
import android.content.ClipData
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.core.content.FileProvider
import com.rzailabs.receptionmonitor.BuildConfig
import com.rzailabs.receptionmonitor.ReceptionMonitorApp
import com.rzailabs.receptionmonitor.privacy.PhonePrivacy
import com.rzailabs.receptionmonitor.recorder.readings.DeviceIdentity
import com.rzailabs.receptionmonitor.recorder.store.RideStore
import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * Writes the export zip into the app's cache and opens the share sheet. The zip holds raw
 * GPS, so it exists only in debug builds; old exports are deleted before each new one.
 */
class DebugRideExporter(
    private val context: Context,
    private val store: RideStore,
    private val privacy: () -> PhonePrivacy?,
) : RideExporter {

    override suspend fun exportAndShare(activity: Activity, recordingId: String): Boolean {
        val file = withContext(Dispatchers.IO) { writeZip(recordingId) } ?: return false
        val uri = FileProvider.getUriForFile(activity, "${activity.packageName}.debugexport", file)
        val send = Intent(Intent.ACTION_SEND)
            .setType("application/zip")
            .putExtra(Intent.EXTRA_STREAM, uri)
            .putExtra(Intent.EXTRA_SUBJECT, file.name)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        send.clipData = ClipData.newRawUri(file.name, uri)
        activity.startActivity(Intent.createChooser(send, file.name))
        return true
    }

    /**
     * Returns the zip, or null when the recording or its raw ticks are gone. The raw
     * ticks are written whether or not the filter runs (W17a review item 4).
     */
    suspend fun writeZip(recordingId: String): File? {
        val summary = store.recording(recordingId) ?: return null
        if (summary.ticksPurged) return null
        val ticks = store.ticks(recordingId)
        val filter = ExportFilterStep.run(summary, ticks, privacy)
        val p = try { privacy() } catch (e: Exception) { null }
        val device = DeviceIdentity.current()
        // As the upload does: what held when the recording started, when it is known.
        val consentVersion = summary.origin?.consentVersion ?: (context as? ReceptionMonitorApp)?.container?.consent?.currentVersion ?: 0
        val ctx = HeaderContext(
            appVersion = summary.origin?.appVersion ?: BuildConfig.VERSION_NAME,
            osVersion = summary.origin?.osVersion ?: device.osMajor,
            deviceMaker = device.maker,
            deviceModel = device.model,
            consentVersion = consentVersion,
            filterVersion = p?.filterVersion ?: 0,
            geomVersion = p?.geomVersion ?: "none",
        )
        val dir = File(context.cacheDir, "exports").apply { deleteRecursively(); mkdirs() }
        val file = File(dir, "ride-${recordingId.take(8)}.zip")
        file.outputStream().use {
            ExportZipWriter.write(it, summary, ticks, ctx, filter, ExportExtras(sdkInt = Build.VERSION.SDK_INT))
        }
        return file
    }
}
