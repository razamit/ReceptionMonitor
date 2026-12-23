package com.rzailabs.receptionmonitor.upload.store

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.upload.queue.ClockAnchor
import com.rzailabs.receptionmonitor.upload.queue.QueuedRide
import com.rzailabs.receptionmonitor.upload.queue.RideBodies
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** S3: the Room queue store keeps everything the queue needs across a new process. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36])
class RoomQueueStoreTest {
    private val context: Context = ApplicationProvider.getApplicationContext()
    private var store: RoomQueueStore? = null

    private fun open(): RoomQueueStore = RoomQueueStore(QueueDatabase.open(context)).also { store = it }

    /** The app killed and started again: a new database object on the same file. */
    private fun reopen(): RoomQueueStore {
        store?.close()
        return open()
    }

    @Before fun clean() {
        context.deleteDatabase(QueueDatabase.FILE_NAME)
    }

    @After fun close() {
        store?.close()
    }

    private val ride = QueuedRide(
        order = 0, rideId = "6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f10", rideSecret = "A".repeat(43), recordingId = "rec",
        legIndex = 1, chunkCount = 2, sampleCount = 700, status = RideStatus.QUEUED, queuedAt = 10, nextAt = 10,
        fromStation = "haifa-hof-hakarmel", toStation = "binyamina", startedHour = "2026-12-22T09:00:00+02:00", durationS = 1500,
    )

    private fun bodies() = RideBodies(listOf(byteArrayOf(1, 2), byteArrayOf(3)), byteArrayOf(4), byteArrayOf(5, 6))

    @Test
    fun everyFieldAndBodySurvivesARestart() = runBlocking {
        val order = open().insert(ride, bodies())
        val changed = ride.copy(
            order = order, status = RideStatus.UPLOADING, acked = setOf(0), answer = "accepted", reason = "429",
            nextAt = 99, fails = 3, other5xx = true, waitingUpdate = true, attempted = true, deletePending = true,
            deleteNextAt = 77, deleteFails = 2, deleteOrder = 5, releaseNotBefore = "2026-12-29",
        )
        store!!.update(changed)
        store!!.markPrepared("rec")
        store!!.markPrepared("rec")
        val d1 = store!!.nextDeleteOrder()

        val s = reopen()
        assertEquals(changed, s.ride(order))
        assertEquals(listOf(changed), s.rides())
        assertEquals(listOf(changed), s.observe().first())
        val b = s.bodies(order)!!
        assertEquals(2, b.chunks.size)
        assertArrayEquals(byteArrayOf(1, 2), b.chunks[0])
        assertArrayEquals(byteArrayOf(3), b.chunks[1])
        assertArrayEquals(byteArrayOf(4), b.finish)
        assertArrayEquals(byteArrayOf(5, 6), b.delete)
        assertEquals(setOf("rec"), s.preparedRecordings())
        assertEquals("the delete order counter keeps rising", d1 + 1, s.nextDeleteOrder())
    }

    @Test
    fun anEndedRideLosesItsUploadBodiesWithTheSameWriteAndKeepsTheDeleteBody() = runBlocking {
        val s = open()
        val order = s.insert(ride, bodies())
        s.update(ride.copy(order = order, status = RideStatus.UPLOADING, acked = setOf(0)))
        assertEquals("a ride still uploading keeps its bodies", 2, s.bodies(order)!!.chunks.size)
        s.update(ride.copy(order = order, status = RideStatus.DELETED))
        val b = reopen().bodies(order)!!
        assertTrue(b.chunks.isEmpty())
        assertEquals(0, b.finish.size)
        assertArrayEquals(byteArrayOf(5, 6), b.delete)
    }

    @Test
    fun aFinalEntryWithoutBodiesHasNone() = runBlocking {
        val s = open()
        val order = s.insert(ride.copy(rideId = "", rideSecret = "", status = RideStatus.REJECTED, reason = "no_operator"), null)
        assertNull(s.bodies(order))
        assertEquals(RideStatus.REJECTED, s.ride(order)!!.status)
    }

    @Test
    fun queueOrderIsInsertOrder() = runBlocking {
        val s = open()
        val a = s.insert(ride, bodies())
        val b = s.insert(ride.copy(rideId = "b"), bodies())
        val c = s.insert(ride.copy(rideId = "c"), null)
        assertTrue(a < b && b < c)
        assertEquals(listOf(a, b, c), reopen().rides().map { it.order })
    }

    @Test
    fun theClockAnchorSurvivesARestart() {
        val anchors = PrefsClockAnchors(context)
        assertNull(anchors.load())
        anchors.save(ClockAnchor(queueMs = 5_000, elapsedMs = 1_000, wallMs = 9_000, boot = 3))
        assertEquals(ClockAnchor(5_000, 1_000, 9_000, 3), PrefsClockAnchors(context).load())
        anchors.save(ClockAnchor(queueMs = 6_000, elapsedMs = 2_000, wallMs = 10_000, boot = null))
        assertEquals(ClockAnchor(6_000, 2_000, 10_000, null), PrefsClockAnchors(context).load())
    }
}
