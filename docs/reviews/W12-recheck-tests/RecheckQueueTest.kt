package com.rzailabs.receptionmonitor.upload.queue

import com.rzailabs.receptionmonitor.upload.TestRides
import com.rzailabs.receptionmonitor.upload.chunk.PreparedRide
import com.rzailabs.receptionmonitor.upload.chunk.RideLabel
import java.util.Collections
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

// W12 re-check (docs/reviews/W12-recheck.md). Goes in
// android/core-upload/src/test/kotlin/com/rzailabs/receptionmonitor/upload/queue/.
// Uses the review's doubles in ReviewFaults.kt.

class RecheckQueueTest {
    private var now = 1_000_000L
    private val clock = QueueClock { now }
    private val params = TestRides.params

    private fun ride(i: Int, chunks: Int = 2) = PreparedRide.of(
        rideId = "ride-$i", rideSecret = "secret-$i", chunks = (0 until chunks).map { byteArrayOf(1, it.toByte()) },
        finish = byteArrayOf(2), delete = byteArrayOf(3), sampleCount = 100 * chunks,
        label = RideLabel(i, "a", "b", "2027-01-05T09:00:00+02:00", 0),
    )

    // ---- the in-flight rule ----------------------------------------------------------------

    /** Deleting one ride must not cancel the request of another ride that is out. */
    @Test
    fun aDeleteOfOneRideLeavesTheRequestOfAnotherRideAlone() = runBlocking {
        val store = InMemoryQueueStore()
        val out = CompletableDeferred<Unit>()
        val answer = CompletableDeferred<TransportResult>()
        val calls = Collections.synchronizedList(mutableListOf<Pair<Long, IngestCall>>())
        var first = true
        val q = UploadQueue(store, { order, call, _, _ ->
            calls += order to call
            if (first) {
                first = false
                out.complete(Unit)
                answer.await()
            } else {
                TransportResult.Answer(200, null)
            }
        }, clock, params)
        val a = q.enqueue(ride(0), null)
        val b = q.enqueue(ride(1), null)
        val run = launch { q.run() }
        withTimeout(5_000) { out.await() }
        q.userDelete(b)
        answer.complete(TransportResult.Answer(200, null))
        withTimeout(5_000) { run.join() }
        assertEquals("ride a went on after its first chunk was answered", RideStatus.UPLOADED, store.ride(a)!!.status)
        assertEquals(listOf(a to IngestCall.CHUNK, a to IngestCall.CHUNK, a to IngestCall.FINISH), calls.toList())
        assertEquals(RideStatus.DELETED, store.ride(b)!!.status)
        assertFalse("b was never handed over", store.ride(b)!!.deletePending)
    }

    /** A rider delete of a ride whose owed delete call is out must not cancel that call. */
    @Test
    fun aRiderDeleteDoesNotCancelTheDeleteCallThatIsOut() = runBlocking {
        val store = InMemoryQueueStore()
        // Chunk 0 is stored, chunk 1 never answers; after 31 days the ride is given up and owes a delete.
        val setup = UploadQueue(store, { _, _, seq, _ -> if (seq == 1) TransportResult.NoAnswer else TransportResult.Answer(200, null) }, clock, params)
        val a = setup.enqueue(ride(0), null)
        setup.run()
        now += 31 * 86_400L
        val out = CompletableDeferred<Unit>()
        val answer = CompletableDeferred<TransportResult>()
        val calls = Collections.synchronizedList(mutableListOf<IngestCall>())
        val q = UploadQueue(store, { _, call, _, _ ->
            calls += call
            if (call == IngestCall.DELETE) {
                out.complete(Unit)
                answer.await()
            } else {
                TransportResult.Answer(200, null)
            }
        }, clock, params)
        // First run gives the ride up (the delete becomes owed), the second sends the delete call.
        q.run()
        assertTrue(store.ride(a)!!.let { it.status == RideStatus.REJECTED && it.deletePending })
        val run = launch { q.run() }
        withTimeout(5_000) { out.await() }
        q.userDelete(a)
        answer.complete(TransportResult.Answer(200, null))
        withTimeout(5_000) { run.join() }
        val r = store.ride(a)!!
        assertEquals(RideStatus.DELETED, r.status)
        assertFalse("the delete call that was out was answered 200 and counts", r.deletePending)
        assertEquals(1, calls.count { it == IngestCall.DELETE })
    }

    // ---- withdrawal with a run in progress ---------------------------------------------------

    /**
     * The rider withdraws while request number k of a run is out, for every k. After the
     * withdrawal returned nothing but delete calls leaves, every ride that was not fully
     * uploaded ends deleted, and the server holds none of them after the next run.
     */
    @Test
    fun aWithdrawalAtAnyRequestOfARunLetsNothingElseOut() = runBlocking {
        var k = 0
        var points = 0
        val bad = mutableListOf<String>()
        while (true) {
            k++
            now = 1_000_000L
            val store = InMemoryQueueStore()
            val events = Collections.synchronizedList(mutableListOf<String>())
            val held = Collections.synchronizedSet(mutableSetOf<Long>())
            var sends = 0
            var withdrew = false
            lateinit var q: UploadQueue
            q = UploadQueue(store, { order, call, seq, _ ->
                sends++
                events += "$order ${call.path}${seq?.let { " $it" } ?: ""}"
                if (call == IngestCall.CHUNK) held += order
                if (call == IngestCall.DELETE) held -= order
                if (sends == k && !withdrew) {
                    // The request reached the server; the withdrawal lands before its answer is handled.
                    withdrew = true
                    q.withdraw()
                    events += "withdraw returned"
                }
                TransportResult.Answer(200, null)
            }, clock, params)
            val orders = (0 until 3).map { q.enqueue(ride(it), null) }
            q.run()
            if (!withdrew) break
            points++
            val at = events.indexOf("withdraw returned")
            val uploadedBefore = store.rides().filter { it.status == RideStatus.UPLOADED }.map { it.order }
            now += 86_400
            q.run()
            q.run()
            val after = events.drop(at + 1).filter { !it.endsWith(" delete") }
            if (after.isNotEmpty()) bad += "k=$k: left after the withdrawal returned: $after"
            for (o in orders) {
                val r = store.ride(o)!!
                if (o in uploadedBefore) {
                    if (r.status != RideStatus.UPLOADED) bad += "k=$k: uploaded ride $o became ${r.status.wire}"
                } else {
                    if (r.status != RideStatus.DELETED || r.reason != UploadQueue.REASON_WITHDRAWN) bad += "k=$k: ride $o ended ${r.status.wire}/${r.reason}"
                    if (r.deletePending) bad += "k=$k: ride $o still owes its delete"
                    if (o in held) bad += "k=$k: the server still holds ride $o"
                    if (store.bodies(o)!!.chunks.isNotEmpty()) bad += "k=$k: ride $o kept its chunk bodies"
                }
            }
        }
        println("OBSERVED withdrawal during a run: $points points, ${bad.size} bad")
        bad.forEach { println("OBSERVED withdrawal during a run: $it") }
        assertTrue("the sweep ran", points >= 9)
        assertTrue(bad.joinToString("\n"), bad.isEmpty())
    }

    // ---- a kill inside the withdrawal ----------------------------------------------------------

    /**
     * The process dies before or after every store write of a withdrawal, with one ride
     * uploaded, one partly sent, one waiting for an app update and one never sent. The app
     * tries the withdrawal again after the restart (its note is still on disk). Then
     * nothing but delete calls leaves and no ride that was not fully uploaded is left.
     */
    @Test
    fun aKillAtAnyWriteOfAWithdrawalIsMadeUpForByTheNextTry() = runBlocking {
        fun build(inner: InMemoryQueueStore, w: Wire, fuse: Fuse): UploadQueue {
            w.fuse = fuse
            return UploadQueue(FaultyStore(inner, fuse), w, clock, params)
        }
        suspend fun story(inner: InMemoryQueueStore): Pair<Wire, List<Long>> {
            now = 1_000_000L
            val w = Wire { call, seq, attempt ->
                when {
                    call == IngestCall.CHUNK && seq == 1 && attempt == 1 -> TransportResult.NoAnswer
                    else -> null
                }
            }
            val q = build(inner, w, Fuse())
            val uploaded = q.enqueue(ride(0), null)
            // Chunk 1 of the first ride is lost once, so two runs upload it.
            q.run()
            now += 3_600
            q.run()
            val partly = q.enqueue(ride(1), null)
            q.run() // chunk 0 stored, chunk 1 lost
            val unsent = q.enqueue(ride(2), null)
            return w to listOf(uploaded, partly, unsent)
        }
        // Count the effects of a clean withdrawal.
        val clean = InMemoryQueueStore()
        val (w0, _) = story(clean)
        val probe = Fuse()
        build(clean, w0, probe).withdraw()
        val effects = probe.count
        assertTrue("a withdrawal writes", effects >= 2)

        val bad = mutableListOf<String>()
        var points = 0
        for (n in 1..effects) for (fuse in listOf(Fuse(before = n), Fuse(after = n))) {
            points++
            val inner = InMemoryQueueStore()
            val (w, orders) = story(inner)
            val (uploaded, partly, unsent) = orders
            assertEquals(RideStatus.UPLOADED, inner.ride(uploaded)!!.status)
            assertEquals(RideStatus.UPLOADING, inner.ride(partly)!!.status)
            val before = w.wire.size
            try {
                build(inner, w, fuse).withdraw()
            } catch (e: Dead) {
                // the process is gone
            }
            // Restart: uploads are closed until the withdrawal worked (UploadCycle), so only deletes run.
            val again = build(inner, w, Fuse())
            again.run(uploads = false)
            again.withdraw()
            now += 86_400
            again.run()
            again.run()
            val left = w.wire.drop(before).filter { it.first != IngestCall.DELETE }
            if (left.isNotEmpty()) bad += "$fuse: left the phone: $left"
            if (inner.ride(uploaded)!!.status != RideStatus.UPLOADED) bad += "$fuse: the uploaded ride became ${inner.ride(uploaded)!!.status.wire}"
            for (o in listOf(partly, unsent)) {
                val r = inner.ride(o)!!
                if (r.status != RideStatus.DELETED) bad += "$fuse: ride $o ended ${r.status.wire}"
                if (r.deletePending) bad += "$fuse: ride $o still owes its delete"
            }
            if (partly in w.held) bad += "$fuse: the server still holds the partly sent ride"
            if (w.wire.drop(before).count { it.first == IngestCall.DELETE } != 1) bad += "$fuse: delete calls ${w.wire.drop(before)}"
        }
        println("OBSERVED kill inside a withdrawal: $points points, ${bad.size} bad")
        bad.forEach { println("OBSERVED kill inside a withdrawal: $it") }
        assertTrue(bad.joinToString("\n"), bad.isEmpty())
    }

    // ---- the list on the consent screen --------------------------------------------------------

    /**
     * Through every answer the queue knows, a ride the small server holds is on the list
     * of the consent screen ([QueuedRide.mayBeOnServer]). One ride of two chunks per case.
     */
    @Test
    fun everyRideTheServerHoldsIsOnTheConsentScreensList() = runBlocking {
        val codes = listOf(200, 400, 404, 410, 426, 429, 500, 503, -1)
        val bad = mutableListOf<String>()
        var cases = 0
        for (c0 in codes) for (c1 in codes) for (fin in codes) for (del in listOf(200, 404, 410, 426, 429, 500, 403, -1)) {
            for (rider in listOf("none", "delete", "withdraw")) {
                cases++
                now = 1_000_000L
                val store = InMemoryQueueStore()
                var held = false
                fun answer(code: Int) = if (code == -1) TransportResult.NoAnswer else TransportResult.Answer(code, null)
                val q = UploadQueue(store, { _, call, seq, _ ->
                    when (call) {
                        IngestCall.CHUNK -> {
                            val code = if (seq == 0) c0 else c1
                            if (code == 200) held = true
                            // 404 and 410 say the server has no such ride (any more).
                            if (code == 404 || code == 410) held = false
                            answer(code)
                        }
                        IngestCall.FINISH -> {
                            if (fin == 404 || fin == 410) held = false
                            answer(fin)
                        }
                        IngestCall.DELETE -> {
                            if (del == 200 || del == 404 || del == 410) held = false
                            answer(del)
                        }
                    }
                }, clock, params)
                val o = q.enqueue(ride(0), null)
                suspend fun check(at: String) {
                    val r = store.ride(o)!!
                    if (held && !r.mayBeOnServer) bad += "chunk0 $c0, chunk1 $c1, finish $fin, delete $del, rider $rider, $at: held by the server, not listed (${r.status.wire}/${r.reason}, owed ${r.deletePending})"
                }
                q.run()
                check("after run 1")
                when (rider) {
                    "delete" -> q.userDelete(o)
                    "withdraw" -> q.withdraw()
                }
                check("after the rider")
                now += 3 * 86_400
                q.run()
                check("after run 2")
                now += 31 * 86_400
                q.run()
                q.run()
                check("after 31 days")
            }
        }
        println("OBSERVED consent screen list: $cases cases, ${bad.size} bad")
        bad.take(20).forEach { println("OBSERVED consent screen list: $it") }
        assertTrue("${bad.size} of $cases:\n" + bad.take(20).joinToString("\n"), bad.isEmpty())
    }
}
