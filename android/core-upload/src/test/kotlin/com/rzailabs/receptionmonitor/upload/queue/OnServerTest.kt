package com.rzailabs.receptionmonitor.upload.queue

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Which rides the consent screen lists after a withdrawal: those the server may hold. */
class OnServerTest {
    private fun ride(status: RideStatus, attempted: Boolean = true, owed: Boolean = false, reason: String? = null) = QueuedRide(
        order = 1, rideId = "id", rideSecret = "s", recordingId = "r", legIndex = 0, chunkCount = 1, sampleCount = 1,
        status = status, reason = reason, queuedAt = 0, nextAt = 0, attempted = attempted, deletePending = owed,
    )

    @Test
    fun heldUntilADeleteIsConfirmed() {
        assertTrue(ride(RideStatus.UPLOADED).mayBeOnServer)
        assertTrue(ride(RideStatus.UPLOADING).mayBeOnServer)
        assertTrue("restarted from seq 0 after a part was sent", ride(RideStatus.QUEUED).mayBeOnServer)
        assertTrue(ride(RideStatus.DELETED, owed = true).mayBeOnServer)
        assertTrue(ride(RideStatus.DELETE_FAILED).mayBeOnServer)
        assertTrue(ride(RideStatus.REJECTED, owed = true, reason = "expired").mayBeOnServer)
        assertTrue(ride(RideStatus.REJECTED, reason = "400").mayBeOnServer)
    }

    @Test
    fun neverSentOrConfirmedGone() {
        assertFalse(ride(RideStatus.QUEUED, attempted = false).mayBeOnServer)
        assertFalse(ride(RideStatus.REJECTED, attempted = false, reason = "no_operator").mayBeOnServer)
        assertFalse(ride(RideStatus.TOO_SHORT, attempted = false).mayBeOnServer)
        assertFalse(ride(RideStatus.DELETED).mayBeOnServer)
        assertFalse(ride(RideStatus.REJECTED, reason = "expired").mayBeOnServer)
    }
}
