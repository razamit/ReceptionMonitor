package com.rzailabs.receptionmonitor.upload.queue

import java.util.Collections
import java.util.concurrent.ConcurrentHashMap

// The review's fault injection doubles (docs/reviews/W12-W21-review.md, S2), shared by
// ReviewFaultInjectionTest and WithdrawTest.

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
