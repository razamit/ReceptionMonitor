package com.rzailabs.receptionmonitor.upload

import com.rzailabs.receptionmonitor.model.TickReadings
import com.rzailabs.receptionmonitor.upload.chunk.ChunkBuilder
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.InMemoryQueueStore
import com.rzailabs.receptionmonitor.upload.queue.QueueClock
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import com.rzailabs.receptionmonitor.upload.queue.Transport
import com.rzailabs.receptionmonitor.upload.queue.TransportResult
import com.rzailabs.receptionmonitor.upload.queue.UploadQueue
import com.rzailabs.receptionmonitor.upload.work.UploadCycle
import com.rzailabs.receptionmonitor.upload.work.UploadGate
import java.util.Collections
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** S3: preparing recordings into the queue, the run gate, and a delete while a request is out. */
class UploadManagerTest {
    private val case = "e-grid-break-012"
    private var now = 1_000_000L
    private val clock = QueueClock { now }
    private val store = InMemoryQueueStore()
    private val calls: MutableList<Pair<IngestCall, Int?>> = Collections.synchronizedList(mutableListOf())

    private fun manager(transport: Transport = Transport { _, call, seq, _ -> calls += call to seq; ok() }): UploadManager {
        val queue = UploadQueue(store, transport, clock, TestRides.params)
        return UploadManager(queue, store, ChunkBuilder(TestRides.params), clock)
    }

    private fun ok() = TransportResult.Answer(200, null)

    private fun kept(readings: (Int) -> TickReadings = { TestRides.readingsFor(it) }) =
        TestRides.fromCase(case, readings).let { (f, rec) -> f.keepForUpload(rec.ticks, rec.startElapsedMs, rec.startWallMs) }

    @Test
    fun aRecordingIsPreparedOnceAndALegIsNeverDoubled() = runBlocking {
        val m = manager()
        val k = kept()
        assertTrue(k.rides.isNotEmpty())
        val first = m.prepare("rec-1", k, TestRides.ctx)
        assertEquals(k.rides.size, first.queued)
        assertTrue(m.prepare("rec-1", k, TestRides.ctx).alreadyDone)
        assertEquals(k.rides.size, store.rides().size)

        // A kill after the first leg was queued but before the recording was marked: the
        // next prepare adds only the missing legs.
        val store2 = InMemoryQueueStore()
        val q2 = UploadQueue(store2, { _, _, _, _ -> ok() }, clock, TestRides.params)
        val m2 = UploadManager(q2, store2, ChunkBuilder(TestRides.params), clock)
        val one = (ChunkBuilder(TestRides.params).build(k.rides[0], TestRides.ctx) as ChunkBuilder.Result.Built).ride
        q2.enqueue(one, "rec-1")
        val again = m2.prepare("rec-1", k, TestRides.ctx)
        assertEquals(k.rides.size - 1, again.queued)
        assertEquals(k.rides.map { it.legIndex }.sorted(), store2.rides().map { it.legIndex }.sorted())
    }

    @Test
    fun aRefusedRideIsAFinalRejectedEntryThatIsNeverSent() = runBlocking {
        val m = manager()
        val p = m.prepare("rec-2", kept { TestRides.readingsFor(it, mccmnc = null) }, TestRides.ctx)
        assertTrue(p.refused > 0)
        val r = store.rides().first()
        assertEquals(RideStatus.REJECTED, r.status)
        assertEquals(ChunkBuilder.NO_OPERATOR, r.reason)
        assertEquals("", r.rideId)
        assertEquals(null, m.run(uploads = true))
        assertTrue(calls.isEmpty())
    }

    @Test
    fun theGateHoldsUploadsButNotDeletes() = runBlocking {
        val m = manager()
        var gate = UploadGate(uploadsOn = true, consent = true, recording = true)
        var prepared = 0
        val cycle = UploadCycle(m, gate = { gate }, prepareFinished = {
            prepared++
            m.prepare("rec-3", kept(), TestRides.ctx)
        })
        cycle.runOnce()
        assertEquals("nothing is prepared or sent while recording", 0, prepared)
        assertTrue(calls.isEmpty())

        gate = UploadGate(uploadsOn = true, consent = false, recording = false)
        cycle.runOnce()
        assertEquals("nothing is prepared or sent without consent", 0, prepared)
        assertTrue(calls.isEmpty())

        gate = UploadGate(uploadsOn = true, consent = true, recording = false)
        cycle.runOnce()
        assertEquals(1, prepared)
        val sent = store.rides()
        assertTrue(sent.all { it.status == RideStatus.UPLOADED })
        assertTrue(calls.any { it.first == IngestCall.FINISH })

        // Switched off: a user delete still goes out, nothing else.
        gate = UploadGate(uploadsOn = false, consent = true, recording = false)
        calls.clear()
        m.delete(sent.first().order)
        cycle.runOnce()
        assertEquals(listOf(IngestCall.DELETE to null), calls.toList())
        assertEquals(1, prepared)
    }

    @Test
    fun switchingOffDuringARunStopsAfterTheRequestInFlight() = runBlocking {
        var on = true
        val m = manager { _, call, seq, _ ->
            calls += call to seq
            on = false
            ok()
        }
        val cycle = UploadCycle(m, gate = { UploadGate(uploadsOn = on, consent = true, recording = false) }, prepareFinished = {
            m.prepare("rec-7", kept(), TestRides.ctx)
        })
        assertEquals("nothing is due while the switch is off", null, cycle.runOnce())
        assertEquals(listOf(IngestCall.CHUNK to 0), calls.toList())
        val first = store.rides().first()
        assertEquals("the answer in flight is kept", setOf(0), first.acked)
        assertEquals(RideStatus.UPLOADING, first.status)
    }

    @Test
    fun aRecordingThatCannotBePreparedDoesNotHoldBackADelete() = runBlocking {
        val m = manager()
        m.prepare("rec-8", kept(), TestRides.ctx)
        m.run(uploads = true)
        calls.clear()
        m.delete(store.rides().first().order)
        val cycle = UploadCycle(m, gate = { UploadGate(true, consent = true, recording = false) }, prepareFinished = { error("unreadable") })
        val failed = try { cycle.runOnce(); false } catch (e: IllegalStateException) { true }
        assertTrue("the worker still sees the failure and retries", failed)
        assertEquals(listOf(IngestCall.DELETE to null), calls.toList())
    }

    @Test
    fun aWithdrawalIsFinishedBeforeAnythingIsSent() = runBlocking {
        val m = manager()
        m.prepare("rec-w1", kept(), TestRides.ctx)
        var pending = true
        var prepared = 0
        val cycle = UploadCycle(
            m,
            gate = { UploadGate(uploadsOn = !pending, consent = true, recording = false) },
            finishWithdrawal = { if (pending) { m.withdraw(listOf("rec-w1")); pending = false } },
            prepareFinished = { prepared++ },
        )
        cycle.runOnce()
        assertTrue("no ride of the withdrawn consent is sent", calls.isEmpty())
        assertTrue(store.rides().all { it.status == RideStatus.DELETED && it.reason == UploadQueue.REASON_WITHDRAWN })
        assertEquals("the gate is asked after the withdrawal is finished", 1, prepared)
    }

    @Test
    fun aWithdrawalThatFailsKeepsUploadsClosedButNotDeletes() = runBlocking {
        val m = manager()
        m.prepare("rec-w2", kept(), TestRides.ctx)
        m.run(uploads = true)
        calls.clear()
        m.delete(store.rides().first().order)
        m.prepare("rec-w3", kept(), TestRides.ctx)
        val cycle = UploadCycle(
            m,
            gate = { UploadGate(uploadsOn = false, consent = true, recording = false) },
            finishWithdrawal = { error("db busy") },
            prepareFinished = {},
        )
        val failed = try { cycle.runOnce(); false } catch (e: IllegalStateException) { true }
        assertTrue("the worker sees the failure and tries again", failed)
        assertEquals(listOf(IngestCall.DELETE to null), calls.toList())
    }

    @Test
    fun anAppUpdateSendsTheDeleteThatA426HeldBack() = runBlocking {
        var code = 200
        val m = manager { _, call, seq, _ -> calls += call to seq; TransportResult.Answer(code, null) }
        m.prepare("rec-9", kept(), TestRides.ctx)
        m.run(uploads = true)
        val order = store.rides().first().order
        m.delete(order)
        code = 426
        assertEquals("nothing is due until the app is updated", null, m.run(uploads = false))
        calls.clear()
        m.run(uploads = false)
        assertTrue(calls.isEmpty())
        code = 200
        val cycle = UploadCycle(m, gate = { UploadGate(false, consent = true, recording = false) }, noteAppVersion = { m.appUpdate() }, prepareFinished = {})
        cycle.runOnce()
        assertEquals(listOf(IngestCall.DELETE to null), calls.toList())
        assertFalse(store.ride(order)!!.deletePending)
    }

    @Test
    fun aDeleteCancelsTheRequestInFlightAndNoMoreChunksGo() = runBlocking {
        val sentFirst = CompletableDeferred<Unit>()
        val never = CompletableDeferred<TransportResult>()
        val byRide = Collections.synchronizedList(mutableListOf<Pair<Long, IngestCall>>())
        val m = manager { ride, call, seq, _ ->
            calls += call to seq
            byRide += ride to call
            if (call == IngestCall.CHUNK && !sentFirst.isCompleted) {
                sentFirst.complete(Unit)
                never.await()
            } else {
                ok()
            }
        }
        m.prepare("rec-4", kept(), TestRides.ctx)
        val order = store.rides().first().order
        val run = launch { m.run(uploads = true) }
        withTimeout(5_000) { sentFirst.await() }
        m.delete(order)
        withTimeout(5_000) { run.join() }
        val r = store.ride(order)!!
        assertEquals(RideStatus.DELETED, r.status)
        assertTrue("a chunk was handed over, so a delete call is owed", r.deletePending)
        assertTrue(never.isActive)
        byRide.clear()
        m.run(uploads = true)
        assertEquals("the owed delete goes first", order to IngestCall.DELETE, byRide.first())
        assertEquals("no chunk or finish of the deleted ride", listOf(IngestCall.DELETE), byRide.filter { it.first == order }.map { it.second })
        assertFalse(store.ride(order)!!.deletePending)
    }

    @Test
    fun deletingARecordingDeletesItsRidesAndBlocksALaterPrepare() = runBlocking {
        val m = manager()
        val k = kept()
        m.prepare("rec-5", k, TestRides.ctx)
        m.deleteRecording("rec-5")
        assertTrue(store.rides().all { it.status == RideStatus.DELETED })
        assertTrue(m.prepare("rec-5", k, TestRides.ctx).alreadyDone)
        m.deleteRecording("rec-6")
        assertTrue(m.prepare("rec-6", k, TestRides.ctx).alreadyDone)
        assertEquals(k.rides.size, store.rides().size)
        m.run(uploads = true)
        assertTrue("never-sent rides owe no delete call", calls.isEmpty())
    }
}
