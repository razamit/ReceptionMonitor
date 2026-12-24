package com.rzailabs.receptionmonitor.upload

import android.os.Looper
import androidx.lifecycle.Lifecycle
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.AppContainer
import com.rzailabs.receptionmonitor.ui.MainActivity
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import java.io.IOException
import java.util.concurrent.CopyOnWriteArrayList
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.After
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/**
 * Finding 1 of docs/reviews/T0027-android-withdrawal-review.md: the disk was full for one
 * tap, and there is no reception. No test here runs the background job, as WorkManager does
 * not without a network. The real app container.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = RecheckApp::class)
class UnsavedRetryAppTest {
    private val app = ApplicationProvider.getApplicationContext<RecheckApp>()
    private val container get() = app.container
    private val upload get() = container.upload!!
    private val disk = PhoneDisk(app)
    private var screen: ActivityScenario<MainActivity>? = null

    @After fun end() {
        disk.free()
        screen?.close()
        disk.end()
    }

    /** As if it was switched on long ago: the disk holds a time that covers the next recording. */
    private fun agreeAndSwitchOnLongAgo() {
        container.consent.accept()
        upload.setEnabled(true)
        PrefsUploadSettingsStore(app).setEnabledSince(0)
        assertTrue(disk.consentGiven && disk.uploadsOn)
    }

    private fun switchOffFails() {
        assertThrows(IOException::class.java) { upload.setEnabled(false) }
        assertTrue(disk.uploadsOn && upload.switchOffUnsaved)
    }

    private suspend fun waitUntil(ms: Long = 30_000, done: suspend () -> Boolean) = withTimeout(ms) { while (!done()) delay(20) }

    /** Shorter than the first wait of the retry, so only the screen can have asked for it. */
    private suspend fun savedAtOnce() = waitUntil(3_000) { !disk.uploadsOn && !upload.switchOffUnsaved }

    /** The reviewer's case. In his version the next process sent the ride. */
    @Test
    fun aSwitchOffIsSavedOnceTheDiskIsFreeAlsoWithoutANetwork() = runBlocking<Unit> {
        agreeAndSwitchOnLongAgo()
        waitUntil { app.runsAskedFor() >= 2 }
        disk.full()
        switchOffFails()
        val asked = app.runsAskedFor()
        container.store.addRealRide("recorded while the switch showed off")
        disk.free()
        waitUntil { !upload.switchOffUnsaved }
        assertFalse(disk.uploadsOn)
        assertFalse(upload.enabled.value)
        // A disk that was full may have lost the job that was asked for then.
        waitUntil { app.runsAskedFor() == asked + 1 }

        val next = disk.nextProcess(app.transport)
        assertFalse(next.upload!!.enabled.value)
        next.upload!!.cycle.runOnce()
        assertTrue(app.service.store.rides().isEmpty())
        assertTrue("nothing left the phone", app.transport.started.isEmpty())
    }

    @Test
    fun theUploadsOffOfAnUnsavedWithdrawalIsSavedOnceTheDiskIsFree() = runBlocking<Unit> {
        agreeAndSwitchOnLongAgo()
        val waiting = app.addRide(1, RideStatus.QUEUED) { it.copy(queuedAt = System.currentTimeMillis() / 1000 - 60) }
        disk.full()
        assertThrows(IOException::class.java) { container.withdrawConsent() }
        waitUntil { app.service.store.ride(waiting.order)!!.status.final }
        assertTrue(disk.uploadsOn)
        container.store.addRealRide("recorded after the withdrawal")
        disk.free()
        waitUntil { !disk.uploadsOn && !PrefsUploadSettingsStore(app).withdrawalPending() }
        // The consent itself waits for the rider's second tap, as the dialog says.
        assertTrue(container.consent.isGranted() && container.consent.withdrawalUnsaved)

        val next = disk.nextProcess(app.transport)
        assertFalse(next.upload!!.enabled.value)
        next.upload!!.cycle.runOnce()
        assertTrue(app.transport.started.isEmpty())
    }

    @Test
    fun leavingTheAppTriesAtOnce() = runBlocking<Unit> {
        agreeAndSwitchOnLongAgo()
        screen = ActivityScenario.launch(MainActivity::class.java)
        disk.full()
        switchOffFails()
        disk.free()
        screen!!.moveToState(Lifecycle.State.CREATED)
        savedAtOnce()
    }

    /** The rider frees space in the phone's settings, as the dialog asks, and comes back. */
    @Test
    fun comingBackToTheAppTriesAtOnce() = runBlocking<Unit> {
        agreeAndSwitchOnLongAgo()
        screen = ActivityScenario.launch(MainActivity::class.java)
        disk.full()
        switchOffFails()
        screen!!.moveToState(Lifecycle.State.CREATED)
        delay(500) // The try of leaving fails first.
        assertTrue(upload.switchOffUnsaved)
        disk.free()
        screen!!.moveToState(Lifecycle.State.RESUMED)
        savedAtOnce()
    }

    @Test
    fun aRetryDoesNotUndoASwitchOnThatIsSaved() = runBlocking<Unit> {
        agreeAndSwitchOnLongAgo()
        screen = ActivityScenario.launch(MainActivity::class.java)
        disk.full()
        switchOffFails()
        disk.free()
        upload.setEnabled(true)
        screen!!.moveToState(Lifecycle.State.CREATED)
        delay(6_000) // Past the first wait of the retry.
        assertTrue(upload.enabled.value && disk.uploadsOn)
        assertFalse(upload.switchOffUnsaved)
    }

    @Test
    fun theRetryWritesOutsideTheMainThread() = runBlocking<Unit> {
        checkNotNull(app.container.upload)
        val threads = CopyOnWriteArrayList<Thread>()
        val watched = AppContainer(WatchedPrefsContext(app) { threads += Thread.currentThread() }) { UploadService.create(it, app.transport) }
        try {
            watched.upload!!.setEnabled(true)
            disk.full()
            assertThrows(IOException::class.java) { watched.upload!!.setEnabled(false) }
            threads.clear()
            watched.upload!!.retryUnsaved()
            waitUntil { threads.isNotEmpty() }
            disk.free()
            waitUntil { !watched.upload!!.switchOffUnsaved }
            assertFalse(disk.uploadsOn)
            assertTrue(threads.none { it == Looper.getMainLooper().thread })
        } finally {
            watched.scope.cancel()
        }
    }
}
