package com.rzailabs.receptionmonitor.ui

import com.rzailabs.receptionmonitor.R
import com.rzailabs.receptionmonitor.upload.queue.QueuedRide
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.emptyFlow
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/** Review W12 should-fix 3 and note N9: what a row says and shows, and a delete that throws. */
@OptIn(ExperimentalCoroutinesApi::class)
class UploadRowTest {
    @Before fun setUp() = Dispatchers.setMain(UnconfinedTestDispatcher())
    @After fun tearDown() = Dispatchers.resetMain()

    private val ride = QueuedRide(
        order = 3, rideId = "6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f10", rideSecret = "S".repeat(43), recordingId = "r",
        legIndex = 0, chunkCount = 1, sampleCount = 100, status = RideStatus.UPLOADED, queuedAt = 0, nextAt = 0, attempted = true,
    )

    private fun row(change: QueuedRide.() -> QueuedRide) = UploadsViewModel.toRow(ride.change())

    @Test
    fun idAndCodeStayUntilTheServerConfirmedTheDelete() {
        assertTrue(row { this }.showCode)
        assertTrue(row { copy(status = RideStatus.DELETED, deletePending = true) }.showCode)
        assertTrue(row { copy(status = RideStatus.DELETED, deletePending = true, waitingUpdate = true) }.showCode)
        assertTrue(row { copy(status = RideStatus.DELETE_FAILED, reason = "403") }.showCode)
        assertFalse(row { copy(status = RideStatus.DELETED) }.showCode)
        assertFalse(row { copy(rideId = "", rideSecret = "", status = RideStatus.REJECTED) }.showCode)
    }

    @Test
    fun aHeldDeleteSaysItIsADelete() {
        fun id(change: QueuedRide.() -> QueuedRide) = row(change).statusText().id
        assertEquals(R.string.upload_deleting, id { copy(status = RideStatus.DELETED, deletePending = true) })
        assertEquals(R.string.upload_deleting_needs_update, id { copy(status = RideStatus.DELETED, deletePending = true, waitingUpdate = true) })
        assertEquals(R.string.upload_deleted, id { copy(status = RideStatus.DELETED) })
        assertEquals(R.string.upload_needs_update, id { copy(status = RideStatus.UPLOADING, waitingUpdate = true) })
        assertEquals(R.string.upload_needs_update, id { copy(status = RideStatus.QUEUED, waitingUpdate = true) })
        assertEquals(R.string.upload_queued, id { copy(status = RideStatus.QUEUED) })
        assertEquals(StatusText(R.string.upload_rejected, "expired"), row { copy(status = RideStatus.REJECTED, reason = "expired", deletePending = true, waitingUpdate = true) }.statusText())
        assertEquals(StatusText(R.string.upload_delete_failed, "403"), row { copy(status = RideStatus.DELETE_FAILED, reason = "403") }.statusText())
    }

    @Test
    fun theConsentScreenListsOnlyWhatTheServerMayHold() {
        val rides = listOf(
            row { this },
            row { copy(status = RideStatus.DELETED) },
            row { copy(status = RideStatus.QUEUED, attempted = false) },
            row { copy(order = 9, status = RideStatus.DELETED, deletePending = true) },
        )
        assertEquals(listOf(3L, 9L), UploadsUiState(available = true, rows = rides).onServer.map { it.order })
    }

    @Test
    fun aDeleteThatThrowsIsShownAndDoesNotCrash() {
        var fail: Exception? = IllegalStateException("disk full")
        val uploads = UploadsViewModel(available = true, onDelete = { fail?.let { e -> throw e } })
        uploads.delete(3)
        assertTrue(uploads.deleteFailed.value)
        uploads.dismissDeleteFailed()
        assertFalse(uploads.deleteFailed.value)

        val list = RideListViewModel(emptyFlow(), deleteRide = { fail?.let { e -> throw e } })
        list.delete("r")
        assertTrue(list.deleteFailed.value)
        list.dismissDeleteFailed()

        fail = CancellationException("screen closed")
        uploads.delete(3)
        list.delete("r")
        fail = null
        uploads.delete(3)
        list.delete("r")
        assertFalse(uploads.deleteFailed.value || list.deleteFailed.value)
    }
}
