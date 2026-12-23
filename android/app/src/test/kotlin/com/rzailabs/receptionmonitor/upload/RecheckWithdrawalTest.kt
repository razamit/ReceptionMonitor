package com.rzailabs.receptionmonitor.upload

import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import java.io.File
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

// W12 re-check (docs/reviews/W12-recheck.md). The real app container.

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = RecheckApp::class)
class RecheckWithdrawalTest {
    private val app = ApplicationProvider.getApplicationContext<RecheckApp>()
    private val upload get() = app.container.upload!!

    private suspend fun status(order: Long) = app.service.store.ride(order)!!.status

    /** The control for the next test: without a withdrawal this recording is queued and sent. */
    @Test
    fun theRecordingIsQueuedWhenNothingWasWithdrawn() = runBlocking<Unit> {
        app.container.consent.accept()
        upload.setEnabled(true)
        PrefsUploadSettingsStore(app).setEnabledSince(0)
        app.container.store.addRealRide("ride", finish = true)
        upload.cycle.runOnce()
        assertTrue(app.service.store.rides().any { it.recordingId == "ride" && it.status == RideStatus.UPLOADED })
        assertTrue(app.transport.started.any { it.second == IngestCall.CHUNK })
    }

    /** A recording that was still running when the rider withdrew, ended after it. */
    @Test
    fun aRecordingStillRunningAtTheWithdrawalIsNeverQueued() = runBlocking<Unit> {
        app.container.consent.accept()
        upload.setEnabled(true)
        val end = app.container.store.addRealRide("running", finish = false)
        app.container.withdrawConsent()
        withTimeout(30_000) { while (PrefsUploadSettingsStore(app).withdrawalPending()) delay(20) }
        end()
        // The rider agrees again and switches uploads on; even a switch time that covers the recording.
        app.container.consent.accept()
        upload.setEnabled(true)
        PrefsUploadSettingsStore(app).setEnabledSince(0)
        upload.cycle.runOnce()
        upload.cycle.runOnce()
        assertTrue("queue: ${app.service.store.rides().map { it.status.wire }}", app.service.store.rides().isEmpty())
        assertTrue(app.transport.started.isEmpty())
    }

    /** A run is in the middle of a request when the rider withdraws, agrees again and switches uploads on at once. */
    @Test
    fun withdrawingDuringARunAndAgreeingAgainAtOnceSendsNothingMore() = runBlocking<Unit> {
        app.container.consent.accept()
        upload.setEnabled(true)
        // Queued a minute ago by the wall clock, which the queue clock starts from: not past the age limit.
        val fresh = System.currentTimeMillis() / 1000 - 60
        val partly = app.addRide(1, RideStatus.UPLOADING) { it.copy(queuedAt = fresh) }
        val waiting = app.addRide(2, RideStatus.QUEUED) { it.copy(queuedAt = fresh) }
        val out = CompletableDeferred<Unit>()
        val gate = CompletableDeferred<Unit>()
        app.transport.out = out
        app.transport.gate = gate
        val run = async(Dispatchers.Default) { runCatching { upload.cycle.runOnce() } }
        withTimeout(30_000) { out.await() }

        app.container.withdrawConsent()
        app.container.consent.accept()
        upload.setEnabled(true)
        withTimeout(30_000) { while (!status(partly.order).final || !status(waiting.order).final) delay(20) }
        gate.complete(Unit)
        val first = withTimeout(30_000) { run.await() }
        app.transport.gate = null
        app.transport.out = null
        upload.cycle.runOnce()
        upload.cycle.runOnce()

        val calls = app.transport.started.toList()
        println("OBSERVED withdrawal during a run, agreeing again at once: first run ${first.exceptionOrNull()}, requests $calls")
        assertEquals(listOf(partly.order to IngestCall.CHUNK, partly.order to IngestCall.DELETE), calls)
        assertEquals(RideStatus.DELETED, status(partly.order))
        assertEquals(RideStatus.DELETED, status(waiting.order))
        assertFalse(app.service.store.ride(partly.order)!!.deletePending)
        assertTrue("agreeing again kept the switch the rider set", upload.enabled.value)
    }

    /**
     * The first step of a withdrawal is a note in the preferences. When that write does not
     * reach the disk (a full disk; here a folder that cannot be written), the withdrawal
     * must not look done: a new process would read the old state. States the wanted
     * behaviour: the call fails, or the disk says uploads are off.
     */
    @Test
    fun aWithdrawalWhoseNoteDoesNotReachTheDiskDoesNotLookDone() = runBlocking<Unit> {
        app.container.consent.accept()
        upload.setEnabled(true)
        val dir = File(app.dataDir, "shared_prefs")
        val uploadFile = File(dir, "upload_settings.xml")
        val consentFile = File(dir, "consent.xml")
        assertTrue("the switch is on disk", "enabled_since_wall_ms" in uploadFile.readText())
        assertTrue(dir.setWritable(false))
        val threw = try {
            runCatching { app.container.withdrawConsent() }.isFailure
        } finally {
            dir.setWritable(true)
        }
        val onDiskUploadsOn = "enabled_since_wall_ms" in uploadFile.readText()
        val onDiskPending = "withdrawal_pending" in uploadFile.readText()
        val onDiskConsent = "accepted_version" in consentFile.readText()
        println(
            "OBSERVED withdrawal with a preferences folder that cannot be written: threw $threw; in this process consent " +
                "${app.container.consent.isGranted()}, uploads ${upload.enabled.value}; on disk for the next process: uploads on " +
                "$onDiskUploadsOn, withdrawal noted $onDiskPending, consent given $onDiskConsent",
        )
        assertTrue("the app said the withdrawal was done while the disk still says uploads are on and consent is given", threw || !onDiskUploadsOn)
    }
}
