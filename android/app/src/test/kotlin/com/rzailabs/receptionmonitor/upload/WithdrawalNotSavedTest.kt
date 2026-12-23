package com.rzailabs.receptionmonitor.upload

import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.AppContainer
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
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** Finding R1 of docs/reviews/W12-recheck.md: withdrawing when the disk does not take it. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = RecheckApp::class)
class WithdrawalNotSavedTest {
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

    private fun withdrawFails() {
        assertThrows(IOException::class.java) { container.withdrawConsent() }
        assertTrue("consent still shows as given", container.consent.isGranted())
        assertFalse("nothing may be sent", container.consent.maySend())
        assertFalse(upload.enabled.value)
    }

    private suspend fun waitUntil(done: suspend () -> Boolean) = withTimeout(30_000) { while (!done()) delay(20) }
    private suspend fun status(order: Long) = app.service.store.ride(order)!!.status
    private suspend fun waitForNoteCleared() = waitUntil { !PrefsUploadSettingsStore(app).withdrawalPending() }

    /** Not past the age limit of the queue, so only the withdrawal can hold it back. */
    private suspend fun addFreshRide(n: Int, status: RideStatus) =
        app.addRide(n, status) { it.copy(queuedAt = System.currentTimeMillis() / 1000 - 60) }

    @Test
    fun theRidesAreDroppedAlthoughTheNoteFailedAndTheRetryReachesTheDisk() = runBlocking<Unit> {
        agreeAndSwitchOn()
        val partly = addFreshRide(1, RideStatus.UPLOADING)
        val waiting = addFreshRide(2, RideStatus.QUEUED)
        disk.full()
        withdrawFails()
        waitUntil { status(partly.order).final && status(waiting.order).final }
        assertTrue("the worker has to try again", runCatching { upload.cycle.runOnce() }.exceptionOrNull() is IOException)
        assertEquals(listOf(partly.order to IngestCall.DELETE), app.transport.started.toList())
        assertTrue("nothing reached the disk", disk.uploadsOn && !disk.withdrawalNoted)

        disk.free()
        upload.cycle.runOnce()
        assertFalse("uploads are off on the disk", disk.uploadsOn)
        assertFalse(disk.withdrawalNoted)

        // The rider did not try again: still agreed to, as told, but nothing goes out.
        val next = disk.nextProcess(app.transport)
        assertTrue(next.consent.isGranted())
        assertFalse(next.upload!!.enabled.value)
        next.upload!!.cycle.runOnce()
        assertEquals(1, app.transport.started.size)
    }

    @Test
    fun aRunInProgressSendsNothingMoreWhenTheWithdrawalIsNotSaved() = runBlocking<Unit> {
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
        withdrawFails()
        waitUntil { app.service.store.rides().all { it.status.final } }
        gate.complete(Unit)
        withTimeout(30_000) { run.await() }
        runCatching { upload.cycle.runOnce() }
        assertEquals(listOf(partly.order to IngestCall.CHUNK, partly.order to IngestCall.DELETE), app.transport.started.toList())
    }

    @Test
    fun aConsentThatCannotBeRemovedKeepsUploadsClosedUntilASecondTapWorks() = runBlocking<Unit> {
        agreeAndSwitchOn()
        disk.consentFileStuck()
        withdrawFails()
        waitForNoteCleared()
        assertFalse(disk.uploadsOn)
        // The note is gone and the switch is forced on: the gate is still closed.
        upload.setEnabled(true)
        PrefsUploadSettingsStore(app).setEnabledSince(0)
        container.store.addRealRide("after")
        upload.cycle.runOnce()
        assertTrue(app.service.store.rides().isEmpty())

        withdrawFails()
        disk.consentFileFreed()
        container.withdrawConsent()
        assertFalse(container.consent.isGranted())
        assertFalse(disk.consentGiven)
        waitForNoteCleared()

        val next = disk.nextProcess(app.transport)
        assertFalse(next.consent.isGranted())
        assertFalse(next.upload!!.enabled.value)
        next.consent.accept()
        next.upload!!.setEnabled(true)
        PrefsUploadSettingsStore(app).setEnabledSince(0)
        next.upload!!.cycle.runOnce()
        assertTrue("a recording from before the withdrawal", app.transport.started.isEmpty())
    }

    /**
     * The mirror of the case above. The withdrawal must not go on to the consent file: a next
     * process without consent, with the switch on and without the note would send the old
     * rides once the rider agrees again.
     */
    @Test
    fun whenOnlyTheNoteCannotBeWrittenTheConsentFileIsLeftAlone() = runBlocking<Unit> {
        agreeAndSwitchOn()
        val waiting = addFreshRide(1, RideStatus.QUEUED)
        disk.settingsFileStuck()
        withdrawFails()
        assertTrue("the consent file is as it was", disk.consentGiven)
        waitUntil { status(waiting.order).final }
        assertTrue("the worker has to try again", runCatching { upload.cycle.runOnce() }.exceptionOrNull() is IOException)
        assertTrue(app.transport.started.isEmpty())

        disk.settingsFileFreed()
        container.withdrawConsent()
        assertFalse(container.consent.isGranted())
        waitForNoteCleared()
        assertFalse(disk.consentGiven || disk.uploadsOn)
    }

    @Test
    fun aSecondTapAfterASavedWithdrawalIsNotAFailure() = runBlocking<Unit> {
        agreeAndSwitchOn()
        container.withdrawConsent()
        waitForNoteCleared()
        disk.full()
        container.withdrawConsent()
        assertFalse(container.consent.isGranted())
        assertFalse(container.consent.withdrawalUnsaved)
    }

    @Test
    fun aRecordingThatRunsDuringAFailedWithdrawalIsNeverQueued() = runBlocking<Unit> {
        agreeAndSwitchOn()
        val end = container.store.addRealRide("running", finish = false)
        disk.full()
        withdrawFails()
        end()
        assertTrue(runCatching { upload.cycle.runOnce() }.isFailure)
        disk.free()
        container.withdrawConsent()
        waitForNoteCleared()
        container.consent.accept()
        upload.setEnabled(true)
        PrefsUploadSettingsStore(app).setEnabledSince(0)
        upload.cycle.runOnce()
        assertTrue(app.service.store.rides().isEmpty())
        assertTrue(app.transport.started.isEmpty())
    }

    /** Closed after the first of the two writes: the next process finishes the withdrawal. */
    @Test
    fun theAppClosedBetweenTheTwoWritesSendsNothingAfterwards() = runBlocking<Unit> {
        agreeAndSwitchOn()
        val waiting = addFreshRide(1, RideStatus.QUEUED)
        upload.markWithdrawn()
        val next = disk.nextProcess(app.transport)
        assertTrue("the consent screen does not show yet", next.consent.isGranted())
        assertFalse(next.upload!!.enabled.value)
        next.upload!!.cycle.runOnce()
        assertTrue(app.transport.started.isEmpty())
        assertEquals(RideStatus.DELETED, status(waiting.order))
        assertFalse(disk.withdrawalNoted)
    }

    /**
     * The accepted limit: nothing could be written and the process ended. The old state is
     * back, and it says so: consent shows as given, as the rider was told.
     */
    @Test
    fun theAppClosedWhileTheDiskIsStillFullComesBackWithTheOldState() = runBlocking<Unit> {
        agreeAndSwitchOn()
        disk.full()
        withdrawFails()
        val next: AppContainer = disk.nextProcess(app.transport)
        assertTrue(next.consent.isGranted())
        assertTrue(next.upload!!.enabled.value)
        disk.free()
        next.withdrawConsent()
        assertFalse(disk.consentGiven || disk.uploadsOn)
    }
}
