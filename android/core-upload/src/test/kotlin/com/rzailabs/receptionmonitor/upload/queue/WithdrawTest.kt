package com.rzailabs.receptionmonitor.upload.queue

import com.rzailabs.receptionmonitor.upload.TestRides
import com.rzailabs.receptionmonitor.upload.UploadManager
import com.rzailabs.receptionmonitor.upload.chunk.ChunkBuilder
import com.rzailabs.receptionmonitor.upload.chunk.PreparedRide
import com.rzailabs.receptionmonitor.upload.chunk.RideLabel
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Decision 28: withdrawing consent drops every ride not fully uploaded, owes a delete for
 * a partly sent one, and leaves uploaded rides alone. Also the limits of queue time across
 * a reboot (review note N2).
 */
class WithdrawTest {
    private var now = 1_000_000L
    private val clock = QueueClock { now }
    private val store = InMemoryQueueStore()

    private fun ride(i: Int) = PreparedRide.of(
        rideId = "ride-$i", rideSecret = "secret-$i", chunks = listOf(byteArrayOf(1, 0), byteArrayOf(1, 1)),
        finish = byteArrayOf(2), delete = byteArrayOf(3), sampleCount = 200,
        label = RideLabel(i, "a", "b", "2027-01-05T09:00:00+02:00", 0),
    )

    @Test
    fun unsentRidesAreDroppedPartlySentOnesOweADeleteAndUploadedOnesStay() = runBlocking {
        val wire = Wire()
        val q = UploadQueue(store, wire, clock, TestRides.params)
        val uploaded = q.enqueue(ride(0), "r0")
        q.run()
        val partly = q.enqueue(ride(1), "r1")
        val lost = UploadQueue(store, Wire { _, seq, _ -> if (seq == 1) TransportResult.NoAnswer else null }, clock, TestRides.params)
        lost.run()
        assertEquals(RideStatus.UPLOADING, store.ride(partly)!!.status)
        val unsent = q.enqueue(ride(2), "r2")
        wire.wire.clear()

        q.withdraw()

        assertEquals(RideStatus.UPLOADED, store.ride(uploaded)!!.status)
        assertFalse(store.ride(uploaded)!!.deletePending)
        val p = store.ride(partly)!!
        assertEquals(RideStatus.DELETED to UploadQueue.REASON_WITHDRAWN, p.status to p.reason)
        assertTrue("the server may hold a part of it", p.deletePending)
        val u = store.ride(unsent)!!
        assertEquals(RideStatus.DELETED to UploadQueue.REASON_WITHDRAWN, u.status to u.reason)
        assertFalse("the server never saw it", u.deletePending)
        assertTrue(listOf(partly, unsent).all { store.bodies(it)!!.chunks.isEmpty() })

        // The rider agrees again and uploads are on: only the owed delete goes out.
        q.withdraw() // a repeat after a failure changes nothing
        now += 86_400
        q.run()
        assertEquals(listOf<Pair<IngestCall, Int?>>(IngestCall.DELETE to null), wire.wire.toList())
        assertFalse(store.ride(partly)!!.deletePending)
    }

    @Test
    fun aRideWaitingForAnAppUpdateIsDroppedAndItsDeleteDoesNotWait() = runBlocking {
        var code = 426
        val calls = mutableListOf<IngestCall>()
        val q = UploadQueue(store, { _, call, _, _ -> calls += call; TransportResult.Answer(code, null) }, clock, TestRides.params)
        val a = q.enqueue(ride(0), null)
        q.run()
        assertTrue(store.ride(a)!!.waitingUpdate)
        q.withdraw()
        code = 200
        q.run(uploads = false)
        assertEquals(listOf(IngestCall.CHUNK, IngestCall.DELETE), calls)
        assertFalse(store.ride(a)!!.deletePending)
    }

    @Test
    fun theRequestInFlightIsCancelledAndNothingFollowsIt() = runBlocking {
        val out = CompletableDeferred<Unit>()
        val never = CompletableDeferred<TransportResult>()
        val calls = mutableListOf<Pair<Long, IngestCall>>()
        val q = UploadQueue(store, { order, call, _, _ -> calls += order to call; out.complete(Unit); never.await() }, clock, TestRides.params)
        val a = q.enqueue(ride(0), null)
        q.enqueue(ride(1), null)
        val run = launch { q.run() }
        withTimeout(5_000) { out.await() }
        q.withdraw()
        withTimeout(5_000) { run.join() }
        assertEquals(listOf(a to IngestCall.CHUNK), calls)
        assertTrue(store.rides().all { it.status == RideStatus.DELETED })
    }

    @Test
    fun aFullDiskDuringWithdrawalIsFinishedByTheNextTry() = runBlocking {
        val faulty = FaultyStore(store)
        val q = UploadQueue(faulty, Wire(), clock, TestRides.params)
        repeat(3) { q.enqueue(ride(it), null) }
        faulty.fullFromWrite = faulty.writes + 2
        val failed = try { q.withdraw(); false } catch (e: DiskFull) { true }
        assertTrue(failed)
        assertEquals(1, store.rides().count { it.status == RideStatus.DELETED })
        faulty.fullFromWrite = null
        q.withdraw()
        assertTrue(store.rides().all { it.status == RideStatus.DELETED })
    }

    @Test
    fun aRecordingMadeBeforeTheWithdrawalIsNeverQueuedLater() = runBlocking {
        val q = UploadQueue(store, Wire(), clock, TestRides.params)
        val m = UploadManager(q, store, ChunkBuilder(TestRides.params), clock)
        val (filter, rec) = TestRides.fromCase("e-grid-break-012")
        val kept = filter.keepForUpload(rec.ticks, rec.startElapsedMs, rec.startWallMs)
        assertTrue(m.prepare("sent", kept, TestRides.ctx).queued > 0)
        m.withdraw(listOf("sent", "waiting"))
        assertTrue(m.prepare("waiting", kept, TestRides.ctx).alreadyDone)
        assertTrue(store.rides().all { it.status == RideStatus.DELETED })
        assertTrue("a recording made after agreeing again is sent", m.prepare("later", kept, TestRides.ctx).queued > 0)
    }

    // ---- queue time across a reboot --------------------------------------------------------

    @Test
    fun aRebootAddsAtMostADayPlusTheUptimeSinceIt() {
        var elapsed = 900_000L
        var wall = 1_800_000_000_000L
        var boot = 1
        val c = MonotonicQueueClock(MonotonicQueueClock.InMemoryAnchors(), { elapsed }, { wall }, { boot })
        val q0 = c.nowS()
        // Off for two hours, then three days of running before the queue looks again: all counts.
        elapsed = 3 * 86_400_000L
        wall += 2 * 3_600_000L + elapsed
        boot = 2
        val q1 = c.nowS()
        assertEquals(q0 + 2 * 3_600 + 3 * 86_400, q1)
        // Forty days by the wall clock, off or set ahead: one day and the uptime count.
        elapsed = 60_000L
        wall += 40 * 86_400_000L
        boot = 3
        assertEquals(q1 + 86_400 + 60, c.nowS())
    }
}
