package com.rzailabs.receptionmonitor.upload

import com.rzailabs.receptionmonitor.recorder.store.RecordingState
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import com.rzailabs.receptionmonitor.ui.UploadsViewModel
import com.rzailabs.receptionmonitor.upload.queue.QueuedRide
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** S3: the upload switch, which recordings it covers, and what My rides shows. */
class UploadSettingsTest {
    private val store = MemoryUploadSettingsStore()

    @Test
    fun offByDefaultAndOnRecordsWhen() {
        var now = 1_000L
        val s = UploadSettings(store) { now }
        assertFalse(s.enabled.value)
        assertNull(s.enabledSinceWallMs())
        s.setEnabled(true)
        assertTrue(s.enabled.value)
        assertEquals(1_000L, s.enabledSinceWallMs())
        now = 5_000L
        s.setEnabled(true)
        assertEquals("switching on again keeps the first time", 1_000L, s.enabledSinceWallMs())
        s.setEnabled(false)
        assertFalse(s.enabled.value)
        assertNull(store.since)
        assertTrue("a new settings object reads the stored state", !UploadSettings(store).enabled.value)
    }

    @Test
    fun aNewVersionIsNotedOnceAndOnlyWhenItsActionWorked() = runBlocking {
        val s = UploadSettings(store)
        var ran = 0
        s.onNewVersion(1) { ran++ }
        s.onNewVersion(1) { ran++ }
        assertEquals(1, ran)
        runCatching { s.onNewVersion(2) { error("db busy") } }
        assertEquals(1, store.version)
        s.onNewVersion(2) { ran++ }
        assertEquals(2, ran)
    }

    @Test
    fun aWithdrawalSwitchesOffAndStaysPendingUntilFinished() {
        val s = UploadSettings(store) { 1_000L }
        s.setEnabled(true)
        s.markWithdrawn()
        assertFalse(s.enabled.value)
        assertNull(store.since)
        assertTrue("kept across an app kill", UploadSettings(store).withdrawalPending)
        s.setEnabled(true)
        assertTrue("switching on does not end it", s.withdrawalPending)
        s.withdrawalFinished()
        assertFalse(s.withdrawalPending)
        assertTrue(s.enabled.value)
    }

    private fun summary(started: Long, ended: Long?, purged: Boolean = false) = RecordingSummary(
        id = "r", startedWallMs = started, endedWallMs = ended, durationS = null,
        state = if (ended == null) RecordingState.RECORDING else RecordingState.RECORDED, endReason = null,
        tickCount = 0, fixCount = 0, ticksPurged = purged,
    )

    @Test
    fun onlyFinishedRecordingsStartedAfterTheSwitchAreSent() {
        assertTrue(UploadCoordinator.eligible(summary(2_000, 3_000), 2_000))
        assertFalse("recorded before the rider chose to share", UploadCoordinator.eligible(summary(1_999, 3_000), 2_000))
        assertFalse("still recording", UploadCoordinator.eligible(summary(2_500, null), 2_000))
        assertFalse("raw ticks gone", UploadCoordinator.eligible(summary(2_500, 3_000, purged = true), 2_000))
    }

    private val ride = QueuedRide(
        order = 3, rideId = "6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f10", rideSecret = "S".repeat(43), recordingId = "r",
        legIndex = 0, chunkCount = 1, sampleCount = 100, status = RideStatus.UPLOADED, queuedAt = 0, nextAt = 0,
        fromStation = "haifa", toStation = "binyamina",
    )

    @Test
    fun rowsShowIdAndCodeOnlyForRealRides() {
        val row = UploadsViewModel.toRow(ride)
        assertEquals(ride.rideId, row.rideId)
        assertEquals(ride.rideSecret, row.deletionCode)
        assertTrue(row.canDelete)

        val refused = UploadsViewModel.toRow(ride.copy(rideId = "", rideSecret = "", status = RideStatus.REJECTED, reason = "no_operator"))
        assertNull(refused.rideId)
        assertNull(refused.deletionCode)
        assertFalse("nothing on the server to delete", refused.canDelete)

        assertFalse(UploadsViewModel.toRow(ride.copy(status = RideStatus.DELETED)).canDelete)
        assertFalse(UploadsViewModel.toRow(ride.copy(status = RideStatus.DELETE_FAILED)).canDelete)
    }
}
