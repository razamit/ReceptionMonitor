package com.rzailabs.receptionmonitor.export

import android.app.Activity
import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import com.rzailabs.receptionmonitor.BuildConfig
import com.rzailabs.receptionmonitor.ReceptionMonitorApp
import com.rzailabs.receptionmonitor.privacy.PhonePrivacy
import com.rzailabs.receptionmonitor.recorder.readings.DeviceIdentity
import com.rzailabs.receptionmonitor.rides.RideFilterRunner
import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * Writes the export zip into the app's cache and opens the share sheet. The zip holds raw
 * GPS, so it exists only in debug builds; old exports are deleted before each new one.
 */
class DebugRideExporter(
    private val context: Context,
    private val runner: RideFilterRunner,
    private val privacy: PhonePrivacy?,
) : RideExporter {

    override suspend fun exportAndShare(activity: Activity, recordingId: String): Boolean {
        val file = withContext(Dispatchers.IO) { writeZip(recordingId) } ?: return false
        val uri = FileProvider.getUriForFile(activity, "${activity.packageName}.debugexport", file)
        val send = Intent(Intent.ACTION_SEND)
            .setType("application/zip")
            .putExtra(Intent.EXTRA_STREAM, uri)
            .putExtra(Intent.EXTRA_SUBJECT, file.name)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        activity.startActivity(Intent.createChooser(send, file.name))
        return true
    }

    /** Returns the zip, or null when the recording has no ticks or no geometry. */
    suspend fun writeZip(recordingId: String): File? {
        val outcome = runner.run(recordingId) as? RideFilterRunner.Outcome.Done ?: return null
        val p = privacy ?: return null
        val device = DeviceIdentity.current()
        val consentVersion = (context as? ReceptionMonitorApp)?.container?.consent?.currentVersion ?: 0
        val ctx = HeaderContext(
            appVersion = BuildConfig.VERSION_NAME,
            osVersion = device.osMajor,
            deviceMaker = device.maker,
            deviceModel = device.model,
            consentVersion = consentVersion,
            filterVersion = p.filterVersion,
            geomVersion = p.geomVersion,
        )
        val dir = File(context.cacheDir, "exports").apply { deleteRecursively(); mkdirs() }
        val file = File(dir, "ride-${recordingId.take(8)}.zip")
        file.outputStream().use { ExportZipWriter.write(it, outcome.recording, ctx) }
        return file
    }
}
