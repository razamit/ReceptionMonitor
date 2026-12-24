package com.rzailabs.receptionmonitor.upload

import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import java.io.IOException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** The rider's upload switch when the disk does not take it. The real app container. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = RecheckApp::class)
class SwitchNotSavedTest {
    private val app = ApplicationProvider.getApplicationContext<RecheckApp>()
    private val container get() = app.container
    private val upload get() = container.upload!!
    private val disk = PhoneDisk(app)

    @After fun endDisk() = disk.end()

    private fun agreeAndSwitchOn() {
        container.consent.accept()
        upload.setEnabled(true)
        assertTrue(disk.consentGiven && disk.uploadsOn)
    }

    private fun switchFails(on: Boolean) {
        assertThrows(IOException::class.java) { upload.setEnabled(on) }
        assertFalse("off in this process either way", upload.enabled.value)
    }

    /** The background run, which has to end in a failure so that the worker tries again. */
    private suspend fun runFails() =
        assertTrue("the worker has to try again", runCatching { upload.cycle.runOnce() }.exceptionOrNull() is IOException)

    private suspend fun waitUntil(done: suspend () -> Boolean) = withTimeout(30_000) { while (!done()) delay(20) }
    private suspend fun status(order: Long) = app.service.store.ride(order)!!.status

    private suspend fun addFreshRide(n: Int, status: RideStatus) =
        app.addRide(n, status) { it.copy(queuedAt = System.currentTimeMillis() / 1000 - 60) }

    @Test
    fun switchingOffHoldsInThisProcessAndTheRetryReachesTheDisk() = runBlocking<Unit> {
        agreeAndSwitchOn()
        val waiting = addFreshRide(1, RideStatus.QUEUED)
        disk.full()
        switchFails(on = false)
        assertTrue(upload.switchOffUnsaved)
        assertTrue("nothing reached the disk", disk.uploadsOn)
        container.store.addRealRide("after")
        runFails()
        runFails()
        assertTrue(app.transport.started.isEmpty())
        assertEquals("a switch is no withdrawal: the ride stays", RideStatus.QUEUED, status(waiting.order))
        assertEquals("nothing new was queued", 1, app.service.store.rides().size)

        disk.free()
        upload.cycle.runOnce()
        assertFalse("uploads are off on the disk", disk.uploadsOn)
        assertFalse(upload.switchOffUnsaved)
        assertTrue("consent is not touched", disk.consentGiven && container.consent.maySend())

        val next = disk.nextProcess(app.transport)
        assertFalse(next.upload!!.enabled.value)
        next.upload!!.cycle.runOnce()
        assertTrue(app.transport.started.isEmpty())
    }

    @Test
    fun aRunInProgressSendsNothingMoreWhenSwitchingOffIsNotSaved() = runBlocking<Unit> {
        agreeAndSwitchOn()
        val partly = addFreshRide(1, RideStatus.UPLOADING)
        addFreshRide(2, RideStatus.QUEUED)
        val out = CompletableDeferred<Unit>()
        val gate = CompletableDeferred<Unit>()
        app.transport.out = out
        app.transport.gate = gate
        val run = async(Dispatchers.Default) { runCatching { upload.cycle.runOnce() } }
        withTimeout(30_000) { out.await() }
        disk.full()
        switchFails(on = false)
        gate.complete(Unit)
        withTimeout(30_000) { run.await() }
        runFails()
        assertEquals(listOf(partly.order to IngestCall.CHUNK), app.transport.started.toList())
    }

    @Test
    fun switchingOnAgainWhileTheDiskIsFullStaysOff() = runBlocking<Unit> {
        agreeAndSwitchOn()
        addFreshRide(1, RideStatus.QUEUED)
        disk.full()
        switchFails(on = false)
        switchFails(on = true)
        assertTrue("the disk still says on, from before", upload.switchOffUnsaved && disk.uploadsOn)
        runFails()
        disk.free()
        upload.cycle.runOnce()
        assertFalse("the failed switching on is not what gets saved", disk.uploadsOn)
        assertTrue(app.transport.started.isEmpty())
    }

    @Test
    fun switchingOnAgainOnceTheDiskTakesItCountsFromNow() = runBlocking<Unit> {
        container.consent.accept()
        upload.setEnabled(true)
        // As if it was switched on long ago: the disk holds a time that covers the next recording.
        PrefsUploadSettingsStore(app).setEnabledSince(0)
        disk.full()
        switchFails(on = false)
        container.store.addRealRide("while off")
        disk.free()
        upload.setEnabled(true)
        assertTrue(upload.enabled.value && disk.uploadsOn)
        assertFalse(upload.switchOffUnsaved)
        upload.cycle.runOnce()
        assertTrue("on: a retry must not switch it off again", upload.enabled.value && disk.uploadsOn)
        assertTrue("recorded while uploads were off", app.service.store.rides().isEmpty())
        val next = disk.nextProcess(app.transport)
        assertTrue(next.upload!!.enabled.value)
        next.upload!!.cycle.runOnce()
        assertTrue(app.service.store.rides().isEmpty() && app.transport.started.isEmpty())
    }

    @Test
    fun switchingOffAgainTriesToSaveItAgain() {
        agreeAndSwitchOn()
        disk.full()
        switchFails(on = false)
        switchFails(on = false)
        disk.free()
        upload.setEnabled(false)
        assertFalse(disk.uploadsOn || upload.switchOffUnsaved)
    }

    @Test
    fun switchingOnThatIsNotSavedNeverStartsUploads() = runBlocking<Unit> {
        container.consent.accept()
        val waiting = addFreshRide(1, RideStatus.QUEUED)
        disk.full()
        switchFails(on = true)
        assertFalse("the disk says off, as it should", upload.switchOffUnsaved)
        upload.cycle.runOnce()
        disk.free()
        // The next write of the file (here the app version) must not carry the failed one along.
        PrefsUploadSettingsStore(app).setLastVersionCode(99)
        assertFalse(disk.uploadsOn)
        assertNull(PrefsUploadSettingsStore(app).enabledSinceWallMs())
        upload.cycle.runOnce()
        assertTrue(app.transport.started.isEmpty())
        assertFalse(disk.nextProcess(app.transport).upload!!.enabled.value)
        assertEquals(RideStatus.QUEUED, status(waiting.order))
    }

    @Test
    fun switchingOffAndThenWithdrawingBothNotSaved() = runBlocking<Unit> {
        agreeAndSwitchOn()
        val waiting = addFreshRide(1, RideStatus.QUEUED)
        disk.full()
        switchFails(on = false)
        assertThrows(IOException::class.java) { container.withdrawConsent() }
        waitUntil { status(waiting.order).final }
        runFails()
        assertTrue(disk.uploadsOn && disk.consentGiven && !disk.withdrawalNoted)

        disk.free()
        upload.cycle.runOnce()
        assertFalse(disk.uploadsOn || disk.withdrawalNoted || upload.switchOffUnsaved)
        // Switching on works on the disk, but the withdrawal is still not saved.
        upload.setEnabled(true)
        PrefsUploadSettingsStore(app).setEnabledSince(0)
        container.store.addRealRide("ride")
        upload.cycle.runOnce()
        assertTrue(app.transport.started.isEmpty())
        assertTrue(app.service.store.rides().none { it.recordingId == "ride" })

        container.withdrawConsent()
        waitUntil { !disk.withdrawalNoted }
        assertFalse(disk.uploadsOn || disk.consentGiven)
    }

    @Test
    fun aSavedWithdrawalAlsoSavesTheSwitch() = runBlocking<Unit> {
        agreeAndSwitchOn()
        disk.full()
        switchFails(on = false)
        disk.free()
        container.withdrawConsent()
        assertFalse(disk.uploadsOn || disk.consentGiven)
        waitUntil { !disk.withdrawalNoted && !upload.switchOffUnsaved }
        assertTrue(app.transport.started.isEmpty())
    }

    /** "The app will try to save it again", also when the process ends: the job outlives it. */
    @Test
    fun aSwitchOffThatIsNotSavedAsksForABackgroundRun() = runBlocking<Unit> {
        agreeAndSwitchOn()
        // One run asked for by the switch, one by the start of the app.
        waitUntil { app.runsAskedFor() >= 2 }
        val before = app.runsAskedFor()
        disk.full()
        switchFails(on = false)
        assertEquals(before + 1, app.runsAskedFor())
    }

    /** The accepted limit, as with a withdrawal: the rider was told that uploads may start again. */
    @Test
    fun theAppClosedWhileTheDiskIsStillFullComesBackWithUploadsOn() = runBlocking<Unit> {
        agreeAndSwitchOn()
        disk.full()
        switchFails(on = false)
        val next = disk.nextProcess(app.transport)
        assertTrue("the switch shows what the disk says", next.upload!!.enabled.value)
        disk.free()
        next.upload!!.setEnabled(false)
        assertFalse(disk.uploadsOn)
    }
}
