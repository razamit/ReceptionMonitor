package com.rzailabs.receptionmonitor.upload

import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.recorder.store.RecordingOrigin
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import com.rzailabs.receptionmonitor.recorder.store.RideStore
import com.rzailabs.receptionmonitor.upload.chunk.Gzip
import com.rzailabs.receptionmonitor.upload.chunk.HeaderContext
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import com.rzailabs.receptionmonitor.upload.queue.UploadQueue
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** Review W12 should-fix 4 and 5: withdrawing consent, and the consent a ride was made under. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = UploadTestApp::class)
class WithdrawalTest {
    private val app = ApplicationProvider.getApplicationContext<UploadTestApp>()
    private val upload get() = app.container.upload!!
    private val transport get() = app.transport

    private suspend fun status(order: Long) = app.service.store.ride(order)!!.status

    /** A coordinator of its own, on the app's queue, with what the test wants to control. */
    private fun coordinator(settings: MemoryUploadSettingsStore, rides: RideStore = app.container.store, consentNow: Int = 1): UploadCoordinator {
        checkNotNull(app.container.upload)
        return UploadCoordinator(
            service = app.service, settings = UploadSettings(settings), rides = rides,
            privacy = { app.container.privacy }, recording = { false }, consent = { true }, appVersionCode = 1,
            header = { HeaderContext("0.2.0", "16", "samsung", "SM-S921B", consentVersion = consentNow) },
            scope = app.container.scope, schedule = {},
        )
    }

    private fun headers(): List<String> = transport.sent.filter { it.call == IngestCall.CHUNK }.map { Gzip.decompress(it.body).decodeToString() }

    @Test
    fun withdrawingDropsWhatWasNotFullyUploadedAndKeepsTheRest() = runBlocking {
        app.container.consent.accept()
        upload.setEnabled(true)
        val done = app.addRide(1, RideStatus.UPLOADED)
        val waiting = app.addRide(2, RideStatus.QUEUED)
        val partly = app.addRide(3, RideStatus.UPLOADING)

        app.container.withdrawConsent()
        assertFalse(app.container.consent.isGranted())
        assertFalse("uploads are off at once", upload.enabled.value)
        withTimeout(10_000) { while (!status(partly.order).final) delay(10) }

        upload.cycle.runOnce()
        assertEquals("only the owed delete goes out", listOf(partly.order to IngestCall.DELETE), transport.calls)
        assertEquals(RideStatus.UPLOADED, status(done.order))
        assertEquals(RideStatus.DELETED, status(waiting.order))
        assertEquals(UploadQueue.REASON_WITHDRAWN, app.service.store.ride(waiting.order)!!.reason)

        app.container.consent.accept()
        upload.setEnabled(true)
        transport.sent.clear()
        upload.cycle.runOnce()
        assertTrue("agreeing again sends none of them", transport.calls.isEmpty())
    }

    @Test
    fun aWithdrawalCutOffByAKillIsFinishedByTheNextRun() = runBlocking<Unit> {
        app.container.consent.accept()
        upload.setEnabled(true)
        val waiting = app.addRide(1, RideStatus.QUEUED)
        // Killed right after the first half; the rider opens the app and agrees again.
        upload.markWithdrawn()
        val settings = PrefsUploadSettingsStore(app)
        assertTrue(settings.withdrawalPending())
        upload.setEnabled(true)
        upload.cycle.runOnce()
        assertTrue(transport.calls.isEmpty())
        assertEquals(RideStatus.DELETED, status(waiting.order))
        assertFalse(settings.withdrawalPending())
    }

    @Test
    fun aWithdrawalThatCannotBeStoredKeepsUploadsClosed() = runBlocking<Unit> {
        val waiting = app.addRide(1, RideStatus.QUEUED)
        val settings = MemoryUploadSettingsStore()
        var broken = true
        val real = app.container.store
        val rides = object : RideStore by real {
            override fun recordings(): Flow<List<RecordingSummary>> = if (broken) flow { error("disk full") } else real.recordings()
        }
        val c = coordinator(settings, rides)
        c.markWithdrawn()
        assertTrue(runCatching { c.finishWithdrawal() }.isFailure)
        c.setEnabled(true)
        assertTrue(runCatching { c.cycle.runOnce() }.isFailure)
        assertTrue("nothing is sent while the withdrawal is not done", transport.calls.isEmpty())
        broken = false
        c.cycle.runOnce()
        assertTrue(transport.calls.isEmpty())
        assertEquals(RideStatus.DELETED, status(waiting.order))
    }

    @Test
    fun recordingsMadeBeforeAWithdrawalAreNeverQueued() = runBlocking {
        app.container.store.addRealRide("before", RecordingOrigin(1, "0.1.0", "15"))
        val settings = MemoryUploadSettingsStore()
        val c = coordinator(settings)
        c.markWithdrawn()
        c.finishWithdrawal()
        // Even with a switch time that would cover the recording.
        c.setEnabled(true)
        settings.since = 0
        c.cycle.runOnce()
        assertTrue(app.service.store.rides().isEmpty())
        assertTrue(transport.calls.isEmpty())
    }

    @Test
    fun theHeaderSaysWhatHeldWhenTheRecordingStarted() = runBlocking {
        app.container.store.addRealRide("old-text", RecordingOrigin(consentVersion = 1, appVersion = "0.1.0", osVersion = "15"))
        val c = coordinator(MemoryUploadSettingsStore().apply { since = 0 }, consentNow = 2)
        c.cycle.runOnce()
        val sent = headers()
        assertTrue("the filter keeps a ride of this recording", sent.isNotEmpty())
        for (h in sent.filter { "consent_version" in it }) {
            assertTrue(h.take(600), "\"consent_version\":1" in h && "\"app_version\":\"0.1.0\"" in h && "\"os_version\":\"15\"" in h)
        }
        assertTrue(sent.any { "consent_version" in it })
    }

    @Test
    fun aRecordingFromBeforeTheOriginWasStoredGetsTodaysValues() = runBlocking {
        app.container.store.addRealRide("no-origin", null)
        coordinator(MemoryUploadSettingsStore().apply { since = 0 }, consentNow = 2).cycle.runOnce()
        assertTrue(headers().any { "\"consent_version\":2" in it && "\"app_version\":\"0.2.0\"" in it })
    }
}
