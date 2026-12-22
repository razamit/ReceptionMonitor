package com.rzailabs.receptionmonitor.upload.queue

import com.rzailabs.receptionmonitor.model.IngestResponse
import com.rzailabs.receptionmonitor.model.ResponseStatus
import com.rzailabs.receptionmonitor.upload.TestRides
import com.rzailabs.receptionmonitor.upload.UploadManager
import com.rzailabs.receptionmonitor.upload.chunk.ChunkBuilder
import com.rzailabs.receptionmonitor.upload.chunk.PreparedRide
import com.rzailabs.receptionmonitor.upload.chunk.RideLabel
import java.util.Collections
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import kotlin.coroutines.CoroutineContext
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Runnable
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

// Fault injection written by the W12 and W21 review (docs/reviews/W12-W21-review.md).
// Each test states the behaviour the review asks for. Every test prints lines that start
// with "OBSERVED" and say what the code did on main at fac8c5b.

/** The app died: every later store and transport call throws. */
class Dead : RuntimeException("dead")

class DiskFull : RuntimeException("disk full")

/** Counts effects (store writes and requests) and can end the process at one of them. */
class Fuse(val before: Int? = null, val after: Int? = null) {
    var count = 0
    var dead = false
    val log = mutableListOf<String>()

    fun alive() {
        if (dead) throw Dead()
    }

    inline fun <T> run(name: String, effect: () -> T): T {
        alive()
        count++
        log += name
        if (before == count) {
            dead = true
            throw Dead()
        }
        val v = effect()
        if (after == count) {
            dead = true
            throw Dead()
        }
        return v
    }

    override fun toString() = when {
        before != null -> "kill before effect $before"
        after != null -> "kill after effect $after"
        else -> "no kill"
    }
}

/** The in-memory store (it survives a new queue object) behind a fuse and a "disk full" switch. */
class FaultyStore(val inner: InMemoryQueueStore, val fuse: Fuse = Fuse()) : QueueStore {
    var writes = 0
    /** Every write from number k on (counted from 1) throws; null frees the disk. */
    var fullFromWrite: Int? = null

    private inline fun <T> write(name: String, effect: () -> T): T {
        writes++
        fullFromWrite?.let { if (writes >= it) throw DiskFull() }
        return fuse.run(name, effect)
    }

    override suspend fun rides(): List<QueuedRide> { fuse.alive(); return inner.rides() }
    override suspend fun ride(order: Long): QueuedRide? { fuse.alive(); return inner.ride(order) }
    override suspend fun insert(ride: QueuedRide, bodies: RideBodies?): Long = write("insert") { inner.insert(ride, bodies) }
    override suspend fun update(ride: QueuedRide) = write("update") { inner.update(ride) }
    override suspend fun bodies(order: Long): RideBodies? { fuse.alive(); return inner.bodies(order) }
    override suspend fun dropUploadBodies(order: Long) = write("dropUploadBodies") { inner.dropUploadBodies(order) }
    override suspend fun nextDeleteOrder(): Long { fuse.alive(); return inner.nextDeleteOrder() }
    override suspend fun preparedRecordings(): Set<String> { fuse.alive(); return inner.preparedRecordings() }
    override suspend fun markPrepared(recordingId: String) = write("markPrepared") { inner.markPrepared(recordingId) }
}

/**
 * The network and a small server: every request that left the phone ([wire]) and which
 * rides the server holds. A kill "after" a send: the server got it, the phone saw no answer.
 */
class Wire(private val script: (call: IngestCall, seq: Int?, attempt: Int) -> TransportResult? = { _, _, _ -> null }) : Transport {
    var fuse = Fuse()
    val wire: MutableList<Pair<IngestCall, Int?>> = Collections.synchronizedList(mutableListOf())
    val held: MutableSet<Long> = Collections.synchronizedSet(mutableSetOf())
    private val attempts = ConcurrentHashMap<String, Int>()

    override suspend fun send(ride: Long, call: IngestCall, seq: Int?, body: ByteArray): TransportResult =
        fuse.run("send ${call.path}${seq?.let { " $it" } ?: ""}") {
            wire += call to seq
            val attempt = attempts.merge("$ride ${call.path} $seq", 1, Int::plus)!!
            script(call, seq, attempt) ?: run {
                if (call == IngestCall.CHUNK) held += ride
                if (call == IngestCall.DELETE) held -= ride
                TransportResult.Answer(200, null)
            }
        }
}

class ReviewFaultInjectionTest {
    private var now = 1_000_000L
    private val clock = QueueClock { now }
    private val params = TestRides.params

    private sealed interface Step {
        data object Run : Step
        data object Delete : Step
        data class Advance(val s: Long) : Step
    }

    private class Script(val name: String, val lostChunk1Once: Boolean, val steps: List<Step>)

    /** The rider's story, one ride of two chunks. In every script the rider presses Delete. */
    private val scripts = listOf(
        Script("delete in the middle of an upload", true, listOf(Step.Run, Step.Delete, Step.Run)),
        Script("delete after the upload", false, listOf(Step.Run, Step.Delete, Step.Run)),
        Script("given up after 31 days, then delete", true,
            listOf(Step.Run, Step.Advance(31 * 86_400L), Step.Run, Step.Run, Step.Delete, Step.Run)),
    )

    private fun ride(i: Int = 0, chunks: Int = 2) = PreparedRide.of(
        rideId = "ride-$i", rideSecret = "secret-$i", chunks = (0 until chunks).map { byteArrayOf(1, it.toByte()) },
        finish = byteArrayOf(2), delete = byteArrayOf(3), sampleCount = 100 * chunks,
        label = RideLabel(i, "a", "b", "2027-01-05T09:00:00+02:00", 0),
    )

    private fun wire(s: Script) = Wire { call, seq, attempt ->
        if (s.lostChunk1Once && call == IngestCall.CHUNK && seq == 1 && attempt == 1) TransportResult.NoAnswer else null
    }

    private fun open(inner: InMemoryQueueStore, fuse: Fuse, wire: Wire): Pair<UploadQueue, FaultyStore> {
        wire.fuse = fuse
        val store = FaultyStore(inner, fuse)
        return UploadQueue(store, wire, clock, params) to store
    }

    private suspend fun attempt(block: suspend () -> Unit): Throwable? = try {
        block()
        null
    } catch (e: Dead) {
        e
    } catch (e: DiskFull) {
        e
    }

    /** Effects of a script without a fault, for choosing where to kill. */
    private fun effects(s: Script): List<String> = runBlocking {
        now = 1_000_000L
        val inner = InMemoryQueueStore()
        val w = wire(s)
        val order = open(inner, Fuse(), w).first.enqueue(ride(), null)
        val fuse = Fuse()
        val q = open(inner, fuse, w).first
        for (step in s.steps) when (step) {
            Step.Run -> q.run()
            Step.Delete -> q.userDelete(order)
            is Step.Advance -> now += step.s
        }
        fuse.log.toList()
    }

    private fun verdict(inner: InMemoryQueueStore, order: Long, w: Wire, shownAt: Int?, tailFrom: Int): List<String> = runBlocking {
        val bad = mutableListOf<String>()
        val end = inner.ride(order)!!
        if (end.status != RideStatus.DELETED) bad += "ends ${end.status.wire}, not deleted"
        if (end.deletePending) {
            val tried = w.wire.drop(tailFrom).count { it.first == IngestCall.DELETE }
            bad += "delete still owed after 8 days of daily runs ($tried delete calls sent in them)"
        }
        if (order in w.held) bad += "the server still holds the ride"
        if (shownAt != null) {
            val after = w.wire.drop(shownAt).filter { it.first != IngestCall.DELETE }
            if (after.isNotEmpty()) bad += "sent after it showed as deleted: $after"
        } else {
            bad += "never showed as deleted"
        }
        val left = inner.bodies(order)?.chunks?.size ?: 0
        if (left > 0) bad += "$left chunk bodies of the ended ride stay on the phone"
        bad
    }

    /**
     * Plays a script with the app dying at one effect. After a death the app starts again;
     * when the ride the rider deleted is still listed, the rider deletes it again. Then
     * eight more days pass with a run a day against a healthy server.
     */
    private fun playWithKill(s: Script, fuse0: Fuse): List<String> = runBlocking {
        now = 1_000_000L
        val inner = InMemoryQueueStore()
        val w = wire(s)
        val order = open(inner, Fuse(), w).first.enqueue(ride(), null)
        var fuse = fuse0
        var q = open(inner, fuse, w).first
        var asked = false
        var shownAt: Int? = null
        for (step in s.steps) {
            when (step) {
                Step.Run -> attempt { q.run() }
                Step.Delete -> {
                    asked = true
                    attempt { q.userDelete(order) }
                }
                is Step.Advance -> now += step.s
            }
            if (fuse.dead) {
                fuse = Fuse()
                q = open(inner, fuse, w).first
                if (asked && inner.ride(order)!!.status != RideStatus.DELETED) q.userDelete(order)
            }
            if (asked && shownAt == null && inner.ride(order)!!.status == RideStatus.DELETED) shownAt = w.wire.size
        }
        val tailFrom = w.wire.size
        repeat(8) {
            now += 86_400
            q.run()
        }
        verdict(inner, order, w, shownAt, tailFrom)
    }

    // ---- process death at every effect ---------------------------------------------------

    /**
     * The app is killed before and after every store write and every request of three
     * rider stories. Whatever the kill point: the ride ends deleted, the delete call is
     * not owed for good, the server does not hold the ride, nothing but the delete call
     * leaves the phone once My rides showed the ride as deleted, and no chunk body of the
     * ended ride stays on the phone.
     */
    @Test
    fun aKillAtAnyEffectStillEndsInACleanDelete() {
        val bad = mutableListOf<String>()
        var points = 0
        for (s in scripts) {
            val log = effects(s)
            for (n in 1..log.size) for (fuse in listOf(Fuse(before = n), Fuse(after = n))) {
                points++
                val found = playWithKill(s, fuse)
                if (found.isNotEmpty()) bad += "\"${s.name}\", $fuse (${log[n - 1]}): ${found.joinToString("; ")}"
            }
        }
        println("OBSERVED kill sweep: $points kill points, ${bad.size} end badly")
        bad.forEach { println("OBSERVED kill sweep: $it") }
        assertTrue("${bad.size} of $points kill points end badly:\n" + bad.joinToString("\n"), bad.isEmpty())
    }

    // ---- full disk -----------------------------------------------------------------------

    /**
     * The disk is full from one store write until the app is started again, for every
     * write of the three stories. What My rides showed as deleted must stay deleted, must
     * not be sent and must not stay on the server; a delete that threw is not shown as done.
     */
    @Test
    fun aFullDiskAtAnyWriteNeverShowsADeleteThatDoesNotHold() {
        val bad = mutableListOf<String>()
        var points = 0
        for (s in scripts) {
            val writes = effects(s).count { !it.startsWith("send") }
            for (n in 1..writes) {
                points++
                val found = runBlocking {
                    now = 1_000_000L
                    val inner = InMemoryQueueStore()
                    val w = wire(s)
                    val order = open(inner, Fuse(), w).first.enqueue(ride(), null)
                    val (q, store) = open(inner, Fuse(), w)
                    store.fullFromWrite = n
                    var threw = false
                    var asked = false
                    var shownAt: Int? = null
                    for (step in s.steps) {
                        when (step) {
                            Step.Run -> attempt { q.run() }
                            Step.Delete -> {
                                asked = true
                                threw = attempt { q.userDelete(order) } != null
                            }
                            is Step.Advance -> now += step.s
                        }
                        if (asked && shownAt == null && inner.ride(order)!!.status == RideStatus.DELETED) shownAt = w.wire.size
                    }
                    // Restart with room on the disk. A rider who saw the ride still listed deletes again.
                    val again = open(inner, Fuse(), w).first
                    val shownBeforeRestart = shownAt != null
                    if (shownAt == null) {
                        again.userDelete(order)
                        shownAt = w.wire.size
                    }
                    val tailFrom = w.wire.size
                    repeat(8) {
                        now += 86_400
                        again.run()
                    }
                    val out = verdict(inner, order, w, shownAt, tailFrom).toMutableList()
                    if (threw && shownBeforeRestart) out += "userDelete threw but the ride showed as deleted"
                    out
                }
                if (found.isNotEmpty()) bad += "\"${s.name}\", disk full from write $n of $writes: ${found.joinToString("; ")}"
            }
        }
        println("OBSERVED full disk sweep: $points points, ${bad.size} end badly")
        bad.forEach { println("OBSERVED full disk sweep: $it") }
        assertTrue("${bad.size} of $points points end badly:\n" + bad.joinToString("\n"), bad.isEmpty())
    }

    // ---- a delete between picking a body and registering the request (should-fix 2) -------

    /**
     * The rider's Delete runs on another thread right after the run picked chunk 0 and let
     * go of the lock, before the request is registered as in flight. After `userDelete`
     * returned, no chunk may leave the phone. The dispatcher forces that order: the first
     * dispatch after the body was read is the `async` in `UploadQueue.send`.
     */
    @Test
    fun noChunkLeavesAfterADeleteThatLandsBeforeTheRequestIsRegistered() {
        val inner = InMemoryQueueStore()
        val events = Collections.synchronizedList(mutableListOf<String>())
        val armed = AtomicBoolean(false)
        val armOnce = AtomicBoolean(true)
        val store = object : QueueStore by inner {
            override suspend fun bodies(order: Long): RideBodies? {
                if (armOnce.compareAndSet(true, false)) armed.set(true)
                return inner.bodies(order)
            }
        }
        val queue = UploadQueue(store, { _, call, seq, _ ->
            events += "sent ${call.path}${seq?.let { " $it" } ?: ""}"
            TransportResult.Answer(200, null)
        }, clock, params)
        val order = runBlocking { queue.enqueue(ride(), null) }
        val executor = Executors.newSingleThreadExecutor()
        val hook = object : CoroutineDispatcher() {
            override fun dispatch(context: CoroutineContext, block: Runnable) {
                if (armed.compareAndSet(true, false)) {
                    runBlocking { queue.userDelete(order) }
                    events += "userDelete returned"
                }
                executor.execute(block)
            }
        }
        try {
            runBlocking(hook) { queue.run() }
        } finally {
            executor.shutdown()
        }
        val r = runBlocking { inner.ride(order)!! }
        println("OBSERVED delete before the request was registered: $events; the ride is ${r.status.wire}, delete owed ${r.deletePending}")
        val at = events.indexOf("userDelete returned")
        assertTrue("the hook ran", at >= 0)
        assertEquals(RideStatus.DELETED, r.status)
        val after = events.drop(at + 1).filter { it != "sent delete" }
        assertTrue("left the phone after the delete returned: $after", after.isEmpty())
    }

    // ---- runs and deletes from many threads -----------------------------------------------

    /**
     * Six threads run the queue through the manager while another deletes every third
     * ride. Requests never overlap, no answered request is sent twice, every ride ends
     * uploaded or deleted, and the server holds no deleted ride.
     */
    @Test
    fun runsAndDeletesFromManyThreadsNeverOverlapOrRepeatARequest() = runBlocking {
        val store = InMemoryQueueStore()
        val active = AtomicInteger(0)
        val maxActive = AtomicInteger(0)
        val answered = ConcurrentHashMap<String, Int>()
        val held = ConcurrentHashMap.newKeySet<Long>()
        val deleteReturned = ConcurrentHashMap.newKeySet<Long>()
        val startedAfterDelete = Collections.synchronizedList(mutableListOf<String>())
        val transport = Transport { ride, call, seq, _ ->
            if (call != IngestCall.DELETE && ride in deleteReturned) startedAfterDelete += "$ride ${call.path} $seq"
            val n = active.incrementAndGet()
            maxActive.accumulateAndGet(n) { x, y -> maxOf(x, y) }
            try {
                delay(1)
                answered.merge("$ride ${call.path} $seq", 1, Int::plus)
                if (call == IngestCall.CHUNK) held += ride
                if (call == IngestCall.DELETE) held -= ride
                TransportResult.Answer(200, null)
            } finally {
                active.decrementAndGet()
            }
        }
        val queue = UploadQueue(store, transport, clock, params)
        val m = UploadManager(queue, store, ChunkBuilder(params), clock)
        val orders = (0 until 30).map { queue.enqueue(ride(it, chunks = 3), null) }
        val toDelete = orders.filterIndexed { i, _ -> i % 3 == 0 }
        withContext(Dispatchers.Default) {
            repeat(6) { launch { repeat(4) { m.run(uploads = true) } } }
            launch {
                for (o in toDelete) {
                    delay(3)
                    m.delete(o)
                    deleteReturned += o
                }
            }
        }
        m.run(uploads = true)
        val rides = store.rides()
        val twice = answered.filterValues { it > 1 }
        println(
            "OBSERVED many threads: most requests at once ${maxActive.get()}, answered twice ${twice.size}, " +
                "started after its delete returned ${startedAfterDelete.size}, " +
                "states ${rides.groupingBy { it.status.wire }.eachCount()}, delete owed ${rides.count { it.deletePending }}, " +
                "server holds a deleted ride: ${toDelete.any { it in held }}",
        )
        assertEquals("requests overlap", 1, maxActive.get())
        assertTrue("answered twice: $twice", twice.isEmpty())
        assertTrue(rides.all { it.status == (if (it.order in toDelete) RideStatus.DELETED else RideStatus.UPLOADED) })
        assertFalse(rides.any { it.deletePending })
        assertFalse(toDelete.any { it in held })
    }

    // ---- 429 and no network around a delete -----------------------------------------------

    /**
     * A delete call that meets 429, then no network, then 200: it waits the longer of the
     * backoff step and Retry-After, sends nothing else for the ride, and ends confirmed.
     */
    @Test
    fun aDeleteThrough429AndNoNetworkWaitsAndEndsConfirmed() = runBlocking {
        val inner = InMemoryQueueStore()
        val w = Wire { call, _, attempt ->
            when {
                call != IngestCall.DELETE -> null
                attempt == 1 -> TransportResult.Answer(429, IngestResponse(status = ResponseStatus.RATE_LIMITED, retryAfterS = 7200))
                attempt == 2 -> TransportResult.NoAnswer
                else -> null
            }
        }
        val q = UploadQueue(inner, w, clock, params)
        val order = q.enqueue(ride(), null)
        q.run()
        assertTrue(order in w.held)
        q.userDelete(order)
        val before = w.wire.size
        q.run() // 429, wait two hours
        now += 7199
        q.run()
        assertEquals("nothing before Retry-After is over", before + 1, w.wire.size)
        now += 1
        q.run() // no network
        now += params.retryBackoffS[minOf(1, params.retryBackoffS.size - 1)] - 1
        q.run()
        assertEquals("nothing before the second backoff step is over", before + 2, w.wire.size)
        assertTrue(inner.ride(order)!!.let { it.status == RideStatus.DELETED && it.deletePending })
        now += 1
        q.run()
        val end = inner.ride(order)!!
        println("OBSERVED delete through 429 and no network: sent ${w.wire.drop(before)}, ends ${end.status.wire}, owed ${end.deletePending}, server holds ${order in w.held}")
        assertTrue(w.wire.drop(before).all { it.first == IngestCall.DELETE })
        assertEquals(before + 3, w.wire.size)
        assertTrue(end.status == RideStatus.DELETED && !end.deletePending)
        assertFalse(order in w.held)
    }

    // ---- the wall clock and a reboot (note N2) --------------------------------------------

    /**
     * The wall clock is set 31 days ahead after the queue last ran, then the phone
     * reboots. The rides are a few minutes old and must not be given up.
     */
    @Test
    fun aWallClockSetAheadBeforeARebootDoesNotGiveUpFreshRides() = runBlocking {
        var elapsed = 500_000L
        var wall = 1_800_000_000_000L
        var boot = 7
        val real = MonotonicQueueClock(MonotonicQueueClock.InMemoryAnchors(), { elapsed }, { wall }, { boot })
        val inner = InMemoryQueueStore()
        val w = Wire { _, _, _ -> TransportResult.NoAnswer }
        val q = UploadQueue(inner, w, real, params)
        val a = q.enqueue(ride(0), null)
        val b = q.enqueue(ride(1), null)
        q.run() // no network: both wait, chunk 0 of each was handed over
        elapsed += 300_000
        wall += 300_000
        val before = real.nowS()

        // While the phone runs, a wall clock change moves nothing.
        wall += 31L * 86_400_000
        elapsed += 1_000
        wall += 1_000
        val afterJump = real.nowS()

        // Set ahead again with no queue activity before the reboot.
        wall += 31L * 86_400_000
        elapsed = 20_000
        boot = 8
        wall += 60_000
        val afterReboot = real.nowS()
        UploadQueue(inner, w, real, params).run()
        val ends = listOf(a, b).map { inner.ride(it)!! }
        println(
            "OBSERVED wall clock ahead then reboot: queue time moved ${afterJump - before} s over the change while running, " +
                "${afterReboot - afterJump} s over the reboot; rides ${ends.map { "${it.status.wire}/${it.reason}/owed ${it.deletePending}" }}",
        )
        assertEquals("a change while running moves nothing", 1L, afterJump - before)
        assertTrue("fresh rides were given up: ${ends.map { it.reason }}", ends.none { it.status == RideStatus.REJECTED })
    }
}
