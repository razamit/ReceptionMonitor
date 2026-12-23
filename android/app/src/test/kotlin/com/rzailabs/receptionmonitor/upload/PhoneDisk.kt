package com.rzailabs.receptionmonitor.upload

import com.rzailabs.receptionmonitor.AppContainer
import com.rzailabs.receptionmonitor.ReceptionMonitorApp
import com.rzailabs.receptionmonitor.upload.queue.Transport
import java.io.File
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.job
import org.robolectric.util.ReflectionHelpers

/** The app's preferences files, with the ways a write of them fails, and the end of the process. */
class PhoneDisk(private val app: ReceptionMonitorApp) {
    private val dir = File(app.dataDir, "shared_prefs")
    private val consent = File(dir, "consent.xml")
    private val consentBackup = File(dir, "consent.xml.bak")

    val uploadsOn get() = "enabled_since_wall_ms" in read("upload_settings.xml")
    val withdrawalNoted get() = "withdrawal_pending" in read("upload_settings.xml")
    val consentGiven get() = "accepted_version" in read("consent.xml")

    private fun read(name: String) = File(dir, name).takeIf { it.isFile }?.readText().orEmpty()

    /** No preferences file can be written. */
    fun full() = check(dir.setWritable(false) && !dir.canWrite()) { "still writable, is this root?" }

    fun free() = check(dir.setWritable(true))

    /** Only the consent file cannot be written: a folder is in its place, the old file is the backup. */
    fun consentFileStuck() {
        check(consent.renameTo(consentBackup))
        check(File(consent, "x").mkdirs())
    }

    fun consentFileFreed() {
        check(consent.deleteRecursively())
        check(consentBackup.renameTo(consent))
    }

    /** The process ends and the app starts again: what was only in memory is gone. */
    suspend fun nextProcess(transport: Transport): AppContainer {
        app.container.scope.coroutineContext.job.cancelAndJoin()
        ReflectionHelpers.setStaticField(Class.forName("android.app.ContextImpl"), "sSharedPrefsCache", null)
        return AppContainer(app) { UploadService.create(it, transport) }
    }
}
