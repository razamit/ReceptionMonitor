package com.rzailabs.receptionmonitor.upload

import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

// W12 re-check (docs/reviews/W12-recheck.md). Goes in
// android/app/src/test/kotlin/com/rzailabs/receptionmonitor/upload/. Needs RM_FIXTURE_DIR.

/** The app of 687e4d6 started on the data of the field build 30e8b0f. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = FieldBuildApp::class)
class FieldBuildAppUpgradeTest {
    private val app = ApplicationProvider.getApplicationContext<FieldBuildApp>()

    @Test
    fun theNewBuildStartsOnTheFieldBuildsDataAndSendsNoneOfItsRecordings() = runBlocking<Unit> {
        val store = app.container.store
        // App start: the housekeeping opens the old store (migration 1 to 2) and closes the
        // recording the old process died in.
        withTimeout(30_000) { while (store.recording("open")?.endedWallMs == null) delay(20) }
        val all = store.recordings().first()
        assertEquals(setOf("done", "open", "purged"), all.map { it.id }.toSet())
        assertTrue(all.all { it.origin == null })
        assertEquals(6, store.ticks("done").size)

        // The field build had no upload queue: it is new and empty, and the switch is off.
        val upload = app.container.upload!!
        assertTrue(app.service.store.rides().isEmpty())
        assertFalse(upload.enabled.value)
        assertFalse(PrefsUploadSettingsStore(app).withdrawalPending())

        app.container.consent.accept()
        upload.setEnabled(true)
        upload.cycle.runOnce()
        assertTrue("recordings from before the switch are not prepared", app.service.store.rides().isEmpty())
        assertTrue(app.transport.started.isEmpty())

        // Even with a switch time that covers them (a wall clock that was set back), the
        // old recordings go through the filter with today's header values and nothing breaks.
        PrefsUploadSettingsStore(app).setEnabledSince(0)
        upload.cycle.runOnce()
        val queued = app.service.store.rides()
        println("OBSERVED field build recordings with the switch time at 0: queue ${queued.map { "${it.recordingId} ${it.status.wire}/${it.reason}" }}, requests ${app.transport.started.toList()}")

        // Withdrawing on this phone works to its end.
        app.container.withdrawConsent()
        withTimeout(30_000) { while (PrefsUploadSettingsStore(app).withdrawalPending()) delay(20) }
        assertTrue(app.service.store.rides().none { !it.status.final })
        assertFalse(upload.enabled.value)

        // An old recording can be deleted in the new build.
        app.container.consent.accept()
        app.container.deleteRecording("done")
        assertNull(store.recording("done"))
        assertTrue(store.ticks("done").isEmpty())
    }
}
