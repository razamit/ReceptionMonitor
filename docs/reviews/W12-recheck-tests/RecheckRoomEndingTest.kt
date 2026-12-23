package com.rzailabs.receptionmonitor.upload.store

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.upload.queue.QueuedRide
import com.rzailabs.receptionmonitor.upload.queue.RideBodies
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

// W12 re-check (docs/reviews/W12-recheck.md). Goes in
// android/core-upload/src/test/kotlin/com/rzailabs/receptionmonitor/upload/store/.

/**
 * Note N8 on the real store: the end of a ride and the end of its bodies are one write.
 * The review's sweeps run on the in-memory store, where this holds by construction, so
 * only a test on Room can see a store that writes the two apart.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36])
class RecheckRoomEndingTest {
    private val context: Context = ApplicationProvider.getApplicationContext()

    private val ride = QueuedRide(
        order = 0, rideId = "6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f10", rideSecret = "A".repeat(43), recordingId = "rec",
        legIndex = 1, chunkCount = 2, sampleCount = 700, status = RideStatus.QUEUED, queuedAt = 10, nextAt = 10,
    )

    @Test
    fun anEndingWhoseBodiesCannotBeDroppedChangesNothing() = runBlocking {
        context.deleteDatabase(QueueDatabase.FILE_NAME)
        val db = QueueDatabase.open(context)
        try {
            val store = RoomQueueStore(db)
            val order = store.insert(ride, RideBodies(listOf(byteArrayOf(1, 2), byteArrayOf(3)), byteArrayOf(4), byteArrayOf(5, 6)))
            // The second statement of the ending fails, as a full disk or a kill would stop it.
            db.openHelper.writableDatabase.execSQL(
                "CREATE TRIGGER no_drop BEFORE DELETE ON ride_bodies BEGIN SELECT RAISE(ABORT, 'disk full'); END",
            )
            val threw = try {
                store.update(ride.copy(order = order, status = RideStatus.DELETED, reason = "user"))
                false
            } catch (e: Exception) {
                true
            }
            val after = store.ride(order)!!
            val bodies = store.bodies(order)!!
            println("OBSERVED Room ending with a failing body drop: threw $threw, status ${after.status.wire}, chunks ${bodies.chunks.size}")
            assertTrue("the failure reaches the caller", threw)
            assertEquals("the ride did not end without its bodies going", RideStatus.QUEUED, after.status)
            assertEquals(2, bodies.chunks.size)
            db.openHelper.writableDatabase.execSQL("DROP TRIGGER no_drop")
            store.update(ride.copy(order = order, status = RideStatus.DELETED, reason = "user"))
            assertEquals(RideStatus.DELETED, store.ride(order)!!.status)
            assertTrue(store.bodies(order)!!.chunks.isEmpty())
            assertEquals(2, store.bodies(order)!!.delete.size)
        } finally {
            db.close()
        }
    }
}
