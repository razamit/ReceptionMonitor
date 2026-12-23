package com.rzailabs.receptionmonitor.upload

import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.model.NetworkIdentity
import com.rzailabs.receptionmonitor.model.RadioReading
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.model.TickReadings
import com.rzailabs.receptionmonitor.model.Transport
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.store.RecordingOrigin
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import com.rzailabs.receptionmonitor.recorder.store.RideStore
import com.rzailabs.receptionmonitor.upload.chunk.Gzip
import com.rzailabs.receptionmonitor.upload.chunk.HeaderContext
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import com.rzailabs.receptionmonitor.upload.queue.UploadQueue
import java.io.File
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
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
            header = { HeaderContext("0.2.0", "16", "samsung", "SM-S921B", consentVersion = consentNow) }, schedule = {},
        )
    }

    /** A recording of a real ride that the filter keeps, finished, in the app's store. */
    private suspend fun addRecording(id: String, origin: RecordingOrigin?) {
        val rec = Json.parseToJsonElement(File(System.getProperty("schemaDir")!!, "fixtures/privacy/cases/e-grid-break-012.json").readText())
            .jsonObject.getValue("recording").jsonObject
        val wall0 = rec.getValue("wall_ms_at_t0").jsonPrimitive.long
        val base = 9_000_000L
        val store = app.container.store
        store.createRecording(id, wall0, base, origin)
        val readings = TickReadings(
            radio = RadioReading(Rat.LTE, inService = true, dataState = DataState.CONNECTED, transport = Transport.CELLULAR, rsrp = -100),
            network = NetworkIdentity.cleaned("42502", "Cellcom", "42502", false, false),
            device = DeviceReading(batteryPct = 80, charging = false, screenOn = false),
        )
        var last = 0L
        rec.getValue("ticks").jsonArray.forEachIndexed { i, el ->
            val a = el.jsonArray
            last = a[0].jsonPrimitive.long
            val fix = if (a.size == 1) null else RawFix(
                lat = a[1].jsonPrimitive.double, lon = a[2].jsonPrimitive.double,
                accuracyM = a[3].takeIf { it !is JsonNull }?.jsonPrimitive?.double?.toFloat(),
                speedMps = a[5].takeIf { it !is JsonNull }?.jsonPrimitive?.double?.toFloat(),
                elapsedMs = base + a[4].jsonPrimitive.long, wallMs = wall0 + a[4].jsonPrimitive.long,
            )
            store.appendTick(id, RawTick(i, base + last, wall0 + last, fix, readings), freshFix = fix != null)
        }
        store.finishRecording(id, wall0 + last, base + last, EndReason.USER)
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
        addRecording("before", RecordingOrigin(1, "0.1.0", "15"))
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
        addRecording("old-text", RecordingOrigin(consentVersion = 1, appVersion = "0.1.0", osVersion = "15"))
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
        addRecording("no-origin", null)
        coordinator(MemoryUploadSettingsStore().apply { since = 0 }, consentNow = 2).cycle.runOnce()
        assertTrue(headers().any { "\"consent_version\":2" in it && "\"app_version\":\"0.2.0\"" in it })
    }
}
