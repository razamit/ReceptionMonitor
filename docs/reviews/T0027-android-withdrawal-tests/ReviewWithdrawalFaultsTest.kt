package com.rzailabs.receptionmonitor.upload

import androidx.test.core.app.ApplicationProvider
import androidx.work.WorkInfo
import androidx.work.WorkManager
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import com.rzailabs.receptionmonitor.upload.work.UploadWorker
import java.io.File
import java.io.IOException
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** T0027 Android withdrawal review: cases the tests of the change do not have. The real app container. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = RecheckApp::class)
class ReviewWithdrawalFaultsTest {
    private val app = ApplicationProvider.getApplicationContext<RecheckApp>()
    private val container get() = app.container
    private val upload get() = container.upload!!
    private val disk = PhoneDisk(app)
    private val settingsFile = File(File(app.dataDir, "shared_prefs"), "upload_settings.xml")
    private val settingsBackup = File(settingsFile.path + ".bak")
    private var stuck = false

    @After fun makeWritable() {
        disk.free()
        if (stuck) settingsFreed()
        // Since the fix round: no retry of this app goes on during the next test.
        disk.end()
    }

    /** Only the upload settings cannot be written: the mirror of PhoneDisk.consentFileStuck. */
    private fun settingsStuck() {
        check(settingsFile.renameTo(settingsBackup))
        check(File(settingsFile, "x").mkdirs())
        stuck = true
    }

    private fun settingsFreed() {
        check(settingsFile.deleteRecursively())
        check(settingsBackup.renameTo(settingsFile))
        stuck = false
    }

    private fun agreeAndSwitchOn() {
        container.consent.accept()
        upload.setEnabled(true)
        assertTrue(disk.consentGiven && disk.uploadsOn)
    }

    private suspend fun waitUntil(done: suspend () -> Boolean) = withTimeout(30_000) { while (!done()) delay(20) }
    private suspend fun status(order: Long) = app.service.store.ride(order)!!.status
    private fun nowWorks() = WorkManager.getInstance(app).getWorkInfosForUniqueWork(UploadWorker.TAG_NOW).get()

    /**
     * The note fails and the consent file could be written. The withdrawal must not go on to
     * the consent file: a next process without consent, with the switch on and without the
     * note would send the old rides once the rider agrees again.
     */
    @Test
    fun whenOnlyTheNoteCannotBeWrittenTheConsentFileIsLeftAlone() = runBlocking<Unit> {
        agreeAndSwitchOn()
        val waiting = app.addRide(1, RideStatus.QUEUED) { it.copy(queuedAt = System.currentTimeMillis() / 1000 - 60) }
        settingsStuck()
        assertThrows(IOException::class.java) { container.withdrawConsent() }
        assertTrue("consent still shows as given", container.consent.isGranted())
        assertFalse(container.consent.maySend())
        assertFalse(upload.enabled.value)
        assertTrue("the consent file is as it was", disk.consentGiven)
        waitUntil { status(waiting.order).final }
        assertTrue(runCatching { upload.cycle.runOnce() }.exceptionOrNull() is IOException)
        assertTrue(app.transport.started.isEmpty())

        settingsFreed()
        container.withdrawConsent()
        assertFalse(container.consent.isGranted())
        waitUntil { !PrefsUploadSettingsStore(app).withdrawalPending() }
        assertFalse(disk.consentGiven || disk.uploadsOn)
    }

    /** "The app will try to save it again": a failed switch has to ask for a background run. */
    @Test
    fun aSwitchOffThatIsNotSavedAsksForABackgroundRun() {
        agreeAndSwitchOn()
        val before = nowWorks().size
        disk.full()
        assertThrows(IOException::class.java) { upload.setEnabled(false) }
        assertEquals(before + 1, nowWorks().size)
    }

    /**
     * Showed finding 1 of the review. Since the fix round (57027dd) the app saves again by
     * itself, 5 seconds after the tap at the earliest. This test ends the process within
     * milliseconds of the disk being free, so it now shows what is left of finding 1: a
     * process that ends before the first try comes back with uploads on, and the ride
     * recorded while the switch showed off is sent. It does not guard against it.
     */
    @Test
    fun aSwitchOffIsStillForgottenWhenTheProcessEndsBeforeTheFirstTry() = runBlocking<Unit> {
        agreeAndSwitchOn()
        // As if it was switched on long ago: the disk holds a time that covers the next recording.
        PrefsUploadSettingsStore(app).setEnabledSince(0)
        disk.full()
        assertThrows(IOException::class.java) { upload.setEnabled(false) }
        disk.free()

        assertTrue("the retry waits in WorkManager", nowWorks().none { it.state == WorkInfo.State.RUNNING || it.state == WorkInfo.State.SUCCEEDED })
        assertTrue("nothing else saved it", disk.uploadsOn && upload.switchOffUnsaved)
        assertFalse("the switch shows off", upload.enabled.value)
        container.store.addRealRide("recorded while the switch showed off")

        val next = disk.nextProcess(app.transport)
        assertTrue(next.upload!!.enabled.value)
        next.upload!!.cycle.runOnce()
        assertTrue(app.service.store.rides().any { it.recordingId == "recorded while the switch showed off" })
        assertTrue("it left the phone", app.transport.started.any { it.second == IngestCall.CHUNK })
    }
}
