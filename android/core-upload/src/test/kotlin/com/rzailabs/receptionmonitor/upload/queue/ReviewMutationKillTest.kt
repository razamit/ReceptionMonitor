package com.rzailabs.receptionmonitor.upload.queue

import com.rzailabs.receptionmonitor.model.IngestResponse
import com.rzailabs.receptionmonitor.model.ResponseStatus
import com.rzailabs.receptionmonitor.upload.TestRides
import com.rzailabs.receptionmonitor.upload.chunk.PreparedRide
import com.rzailabs.receptionmonitor.upload.chunk.RideLabel
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

// Written by the W12 and W21 review, S3 (docs/reviews/W12-W21-review.md, "Mutation run").
// Each test pins one queue rule that the existing tests and 500 model cases let change
// unnoticed. All of them pass on main at fac8c5b; each fails when its rule is broken.

class ReviewMutationKillTest {
    private var now = 1_000_000L
    private val clock = QueueClock { now }
    private val store = InMemoryQueueStore()
    private val sent = mutableListOf<Triple<Long, IngestCall, Int?>>()
    private var answer: (Long, IngestCall, Int?) -> TransportResult = { _, _, _ -> ok }
    private val ok = TransportResult.Answer(200, null)
    private val steps get() = TestRides.params.retryBackoffS
    private val day = UploadQueue.DAY_S

    private fun queue() = UploadQueue(store, { order, call, seq, _ -> sent += Triple(order, call, seq); answer(order, call, seq) }, clock, TestRides.params)

    private fun ride(i: Int, chunks: Int = 2) = PreparedRide.of(
        rideId = "ride-$i", rideSecret = "secret-$i", chunks = (0 until chunks).map { byteArrayOf(1, it.toByte()) },
        finish = byteArrayOf(2), delete = byteArrayOf(3), sampleCount = 100 * chunks,
        label = RideLabel(i, "a", "b", "2027-01-05T09:00:00+02:00", 0),
    )

    private fun code(http: Int, retryAfterS: Int? = null) =
        TransportResult.Answer(http, retryAfterS?.let { IngestResponse(status = ResponseStatus.UNAVAILABLE, retryAfterS = it) })

    private fun deletes() = sent.filter { it.second == IngestCall.DELETE }

    // ---- owing a delete ------------------------------------------------------------------

    /** Mutant 3: a rider delete of a ride whose delete is already owed must not start the wait again. */
    @Test
    fun aRiderDeleteOfARideThatAlreadyOwesItsDeleteKeepsTheRetryTime() = runBlocking {
        val a = queue().enqueue(ride(0), null)
        answer = { _, _, _ -> TransportResult.NoAnswer }
        queue().run()
        now += 31 * day
        queue().run() // given up, the delete is owed
        answer = { _, _, _ -> code(503, retryAfterS = 7200) }
        queue().run()
        assertEquals(1, deletes().size)
        queue().userDelete(a)
        now += 60
        queue().run()
        assertEquals("the server asked for two hours", 1, deletes().size)
        now += 7200
        answer = { _, _, _ -> ok }
        queue().run()
        assertEquals(2, deletes().size)
        assertFalse(store.ride(a)!!.deletePending)
    }

    /** Mutant 5: nothing of the ride ever left the phone, so no delete call (it would name the ride to the server). */
    @Test
    fun aRideGivenUpBeforeAnyChunkWasHandedOverOwesNoDelete() = runBlocking {
        val a = queue().enqueue(ride(0), null)
        now += 31 * day
        queue().run()
        queue().run()
        val r = store.ride(a)!!
        assertEquals(RideStatus.REJECTED, r.status)
        assertEquals(UploadQueue.REASON_EXPIRED, r.reason)
        assertFalse(r.deletePending)
        assertTrue(sent.isEmpty())
    }

    /** Mutant 76: a later delete call of the same ride starts from the first retry step. */
    @Test
    fun aSecondDeleteCallStartsItsBackoffFromTheFirstStep() = runBlocking {
        val a = queue().enqueue(ride(0), null)
        answer = { _, _, _ -> TransportResult.NoAnswer }
        queue().run()
        now += 31 * day
        queue().run() // given up, owes a delete
        queue().run() // delete: no answer, first step
        now += steps[0]
        answer = { _, _, _ -> ok }
        queue().run() // delete confirmed
        assertFalse(store.ride(a)!!.deletePending)
        queue().userDelete(a) // the rider deletes the given up ride: one more call (client.py)
        answer = { _, _, _ -> TransportResult.NoAnswer }
        val due = queue().run()
        assertEquals(3, deletes().size)
        assertEquals(now + steps[0], due)
    }

    // ---- a delete while a request is out --------------------------------------------------

    /** Mutant 9: a delete that lands between the run's check of the ride and the pick of its request. */
    @Test
    fun aDeleteBetweenTheRunsCheckAndThePickOfTheRequestSendsNothing() = runBlocking {
        val a = queue().enqueue(ride(0), null)
        val q = queue()
        var asked = 0
        q.run(mayUpload = {
            asked++
            if (asked == 2) runBlocking { q.userDelete(a) } // the ask before the request, after the run's check
            true
        })
        assertTrue("nothing of a deleted ride is sent: $sent", sent.isEmpty())
        val r = store.ride(a)!!
        assertEquals(RideStatus.DELETED, r.status)
        assertFalse(r.deletePending)
    }

    /** Mutant 10: the answer came, then the rider deleted, then the queue got to handle the answer. */
    @Test
    fun anAnswerHandledAfterTheRiderDeletedChangesNothing() = runBlocking {
        val a = queue().enqueue(ride(0), null)
        val q = queue()
        val scope: CoroutineScope = this
        answer = { order, call, seq ->
            // Queued on the same event loop before the queue is resumed with the answer.
            if (call == IngestCall.CHUNK && seq == 0) scope.launch { q.userDelete(order) }
            ok
        }
        q.run()
        assertEquals(listOf(Triple(a, IngestCall.CHUNK, 0 as Int?)), sent.toList())
        val r = store.ride(a)!!
        assertEquals(RideStatus.DELETED, r.status)
        assertTrue("chunk 0 was handed over, so a delete is owed", r.deletePending)
        assertTrue(r.acked.isEmpty())
        q.run()
        assertEquals(IngestCall.DELETE, sent.last().second)
        assertEquals(2, sent.size)
    }

    // ---- delete answers -------------------------------------------------------------------

    private suspend fun uploadedThenDeleted(): Long {
        val a = queue().enqueue(ride(0), null)
        queue().run()
        assertEquals(RideStatus.UPLOADED, store.ride(a)!!.status)
        queue().userDelete(a)
        return a
    }

    /** Mutants 24 and 25: 404 and 410 mean the server holds no such ride. The model cases never answer a delete so. */
    @Test
    fun aDeleteAnswered404Or410IsDone() {
        for (http in listOf(404, 410)) runBlocking {
            val a = uploadedThenDeleted()
            answer = { _, _, _ -> code(http) }
            queue().run()
            val r = store.ride(a)!!
            assertEquals("after $http", RideStatus.DELETED, r.status)
            assertEquals(UploadQueue.REASON_USER, r.reason)
            assertFalse(r.deletePending)
            answer = { _, _, _ -> ok }
        }
    }

    /** Mutant 48: owed deletes go out in the order they became owed, not in queue order. */
    @Test
    fun owedDeletesGoOutInTheOrderTheyBecameOwed() = runBlocking {
        val a = queue().enqueue(ride(0), null)
        val b = queue().enqueue(ride(1), null)
        queue().run()
        queue().userDelete(b)
        queue().userDelete(a)
        queue().run()
        assertEquals(listOf(b, a), deletes().map { it.first })
    }

    /** Mutant 71: the wake time must include the retry of an owed delete, or it waits for the rider to open the app. */
    @Test
    fun theNextDueTimeIncludesTheRetryOfAnOwedDelete() = runBlocking {
        uploadedThenDeleted()
        answer = { _, _, _ -> TransportResult.NoAnswer }
        assertEquals(now + steps[0], queue().run())
        assertEquals(now + steps[0], queue().nextDue(uploads = false))
    }

    // ---- giving up ------------------------------------------------------------------------

    /** Mutant 41: a ride is given up when it is older than the limit, not at the limit. */
    @Test
    fun aRideExactlyAtTheAgeLimitIsStillTried() = runBlocking {
        val a = queue().enqueue(ride(0), null)
        now += TestRides.params.keepIfOnly429503NetworkDays * day
        answer = { _, _, _ -> TransportResult.NoAnswer }
        queue().run()
        assertEquals(1, sent.size)
        assertEquals(RideStatus.QUEUED, store.ride(a)!!.status)
        now += 1
        queue().run()
        assertEquals(RideStatus.REJECTED, store.ride(a)!!.status)

        val b = queue().enqueue(ride(1), null)
        answer = { _, _, _ -> code(500) }
        queue().run()
        now += TestRides.params.giveUpAfterOther5xxDays * day
        queue().run()
        assertEquals("at 14 days exactly", RideStatus.QUEUED, store.ride(b)!!.status)
        now += 1
        queue().run()
        assertEquals(RideStatus.REJECTED, store.ride(b)!!.status)
    }

    /** Mutant 43: a ride given up while it waited for an app update sends its delete without an update. */
    @Test
    fun aRideGivenUpWhileWaitingForAnUpdateSendsItsDelete() = runBlocking {
        val a = queue().enqueue(ride(0), null)
        answer = { _, _, _ -> code(426) }
        queue().run()
        assertTrue(store.ride(a)!!.waitingUpdate)
        now += 31 * day
        queue().run()
        val r = store.ride(a)!!
        assertEquals(RideStatus.REJECTED, r.status)
        assertFalse(r.waitingUpdate)
        assertTrue(r.deletePending)
        answer = { _, _, _ -> ok }
        queue().run()
        assertEquals(1, deletes().size)
        assertFalse(store.ride(a)!!.deletePending)
    }

    // ---- the gate and the wake time -------------------------------------------------------

    /** Mutant 55: with uploads off a run sends owed deletes and nothing else, whatever mayUpload says. */
    @Test
    fun aRunWithUploadsOffSendsOnlyOwedDeletes() = runBlocking {
        val a = uploadedThenDeleted()
        val b = queue().enqueue(ride(1), null)
        sent.clear()
        queue().run(uploads = false)
        assertEquals(listOf(Triple(a, IngestCall.DELETE, null as Int?)), sent.toList())
        assertEquals(RideStatus.QUEUED, store.ride(b)!!.status)
        assertFalse(store.ride(b)!!.attempted)
    }

    /** Mutant 73: a ride that waits for an app update asks for no wake. */
    @Test
    fun aRideWaitingForAnUpdateAsksForNoWake() = runBlocking {
        queue().enqueue(ride(0), null)
        answer = { _, _, _ -> code(426) }
        assertNull(queue().run())
    }

    // ---- bodies of final rides (plan: positions do not stay on the phone once a ride is final) ----

    private suspend fun assertNoUploadBodies(order: Long, what: String) {
        val b = store.bodies(order)!!
        assertTrue("$what: chunk bodies stay", b.chunks.isEmpty())
        assertEquals("$what: the finish body stays", 0, b.finish.size)
        assertEquals("$what: the delete body is kept for a later delete", 1, b.delete.size)
    }

    /** Mutant 58. */
    @Test
    fun aRideDeletedByTheRiderKeepsNoChunkOrFinishBody() = runBlocking {
        val a = queue().enqueue(ride(0), null)
        queue().userDelete(a)
        assertNoUploadBodies(a, "deleted before a run")
    }

    /** Mutant 67. */
    @Test
    fun anUploadedRideKeepsNoChunkOrFinishBody() = runBlocking {
        val a = queue().enqueue(ride(0), null)
        queue().run()
        assertEquals(RideStatus.UPLOADED, store.ride(a)!!.status)
        assertNoUploadBodies(a, "uploaded")
    }

    /** Mutant 68. */
    @Test
    fun aRideTheServerDeletedKeepsNoChunkOrFinishBody() = runBlocking {
        val a = queue().enqueue(ride(0), null)
        answer = { _, _, _ -> code(410) }
        queue().run()
        assertEquals(RideStatus.DELETED, store.ride(a)!!.status)
        assertNoUploadBodies(a, "410")
    }

    /** Mutant 69. */
    @Test
    fun aRefusedRideKeepsNoChunkOrFinishBody() = runBlocking {
        val a = queue().enqueue(ride(0), null)
        answer = { _, _, _ -> code(422) }
        queue().run()
        assertEquals(RideStatus.REJECTED, store.ride(a)!!.status)
        assertNoUploadBodies(a, "422")
    }

    /** Mutant 70. */
    @Test
    fun aRideGivenUpForAgeKeepsNoChunkOrFinishBody() = runBlocking {
        val a = queue().enqueue(ride(0), null)
        now += 31 * day
        queue().run()
        assertEquals(RideStatus.REJECTED, store.ride(a)!!.status)
        assertNoUploadBodies(a, "expired")
    }

    // ---- queue time across a reboot (QueueClock.kt) ---------------------------------------

    private class Phone(var elapsedMs: Long, var wallMs: Long, var boot: Int?) {
        val clock = MonotonicQueueClock(MonotonicQueueClock.InMemoryAnchors(), { elapsedMs }, { wallMs }, { boot })
    }

    /** Mutant 66: the time the phone was off counts, taken from the wall clock. */
    @Test
    fun theTimeThePhoneWasOffIsCounted() {
        val p = Phone(elapsedMs = 900_000, wallMs = 1_800_000_000_000, boot = 1)
        val q0 = p.clock.nowS()
        p.elapsedMs = 5_000; p.wallMs += 3_600_000; p.boot = 2
        assertEquals(q0 + 3600, p.clock.nowS())
    }

    /** Mutant 79: a wall clock set back while the phone was off never moves queue time back. */
    @Test
    fun aWallClockSetBackAcrossARebootDoesNotMoveQueueTimeBack() {
        val p = Phone(elapsedMs = 900_000, wallMs = 1_800_000_000_000, boot = 1)
        val q0 = p.clock.nowS()
        p.elapsedMs = 5_000; p.wallMs -= 3_600_000; p.boot = 2
        assertEquals(q0, p.clock.nowS())
    }

    /** Mutant 80: a new boot is seen by the boot count, also when the phone has been up longer than before. */
    @Test
    fun aNewBootIsSeenEvenWhenTheUptimeIsLonger() {
        val p = Phone(elapsedMs = 10_000, wallMs = 1_800_000_000_000, boot = 1)
        val q0 = p.clock.nowS()
        p.elapsedMs = 50_000; p.wallMs += 3_600_000; p.boot = 2
        assertEquals(q0 + 3600, p.clock.nowS())
    }
}
