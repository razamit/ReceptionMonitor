package com.rzailabs.receptionmonitor.upload.queue

import com.rzailabs.receptionmonitor.model.ModelJson
import com.rzailabs.receptionmonitor.model.ResponseStatus
import com.rzailabs.receptionmonitor.upload.UploadParams
import com.rzailabs.receptionmonitor.upload.chunk.PreparedRide
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.isActive
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.json.jsonPrimitive

/**
 * The phone's upload queue (plan section 2, "Upload format"). Its rules are those of the
 * reference model (tools/ingest_ref/ingest_ref/client.py), which the tests replay:
 *
 * - One run first sends the owed delete calls in the order they became owed, then works
 *   through the rides in queue order. A ride sends its chunks in seq order, one request
 *   at a time, then finish. Every state change is stored before the next request, so
 *   after an app kill the queue resumes from the last handled answer.
 * - Backoff after the n-th failure in a row: max(retry step n (the last repeats),
 *   Retry-After). A success resets the count. 404 on a later chunk or on finish restarts
 *   from seq 0 at once; 404 on chunk 0 backs off. 410: deleted by the server. 426: wait
 *   for an app update. 429 and 5xx back off. Any other code is final (`rejected`).
 * - Give up (`rejected`, reason `expired`): older than 30 days since queued, or 14 days
 *   once it met a 5xx other than 503. A ride given up after a chunk was handed over owes
 *   a delete call.
 * - A user delete marks the ride deleted at once and cancels its request in flight; no
 *   chunk or finish of the ride starts after that. A delete call is owed when a chunk was
 *   ever handed over. Its answer decides: 200, 404 and 410 end it; 426 waits for an
 *   update; 429, 5xx and no answer retry and are never given up; any other code gives
 *   `delete_failed`.
 * - [withdraw] is not in the model: it does the same to every ride not yet final.
 *
 * The queue object holds no state of its own beyond the request in flight: a new object
 * on the same [QueueStore] is the app started again.
 */
class UploadQueue(
    private val store: QueueStore,
    private val transport: Transport,
    private val clock: QueueClock,
    private val params: UploadParams,
) {
    private val lock = Mutex()

    /** The request picked last, from the moment it is picked until its answer is in. */
    @Volatile private var inFlight: InFlight? = null

    private class InFlight(val order: Long, val call: IngestCall, val job: Deferred<TransportResult>)

    /** A request to send, chosen under [lock]. */
    private class Pick(val call: IngestCall, val seq: Int?, val body: ByteArray)

    /** [result] is null when a delete cancelled the request. */
    private class Exchange(val call: IngestCall, val seq: Int?, val result: TransportResult?)

    // ---- rider actions -----------------------------------------------------------------

    /** Adds a built ride. Returns its queue order. */
    suspend fun enqueue(ride: PreparedRide, recordingId: String?): Long = lock.withLock {
        val now = clock.nowS()
        store.insert(
            QueuedRide(
                order = 0, rideId = ride.rideId, rideSecret = ride.rideSecret, recordingId = recordingId,
                legIndex = ride.label.legIndex, chunkCount = ride.chunkCount, sampleCount = ride.sampleCount,
                status = RideStatus.QUEUED, queuedAt = now, nextAt = now,
                fromStation = ride.label.fromStation, toStation = ride.label.toStation,
                startedHour = ride.label.startedHour, durationS = ride.label.durationS,
            ),
            RideBodies(ride.chunks, ride.finish, ride.delete),
        )
    }

    /** A kept ride that will never be sent (`too_short`, or refused by the builder). */
    suspend fun enqueueFinal(ride: QueuedRide): Long = lock.withLock {
        require(ride.status.final && !ride.attempted)
        store.insert(ride, null)
    }

    /** Throws when the delete could not be stored; the ride is then unchanged. */
    suspend fun userDelete(order: Long) = lock.withLock {
        val r = store.ride(order) ?: return@withLock
        if (r.status == RideStatus.DELETED || r.status == RideStatus.DELETE_FAILED) return@withLock
        delete(r, REASON_USER)
    }

    /**
     * The rider withdrew consent (decision 28): every ride that is not fully uploaded is
     * dropped, and one that was partly sent owes a delete call. Uploaded rides stay until
     * the rider deletes them. Safe to call again after a failure halfway.
     */
    suspend fun withdraw() = lock.withLock {
        for (r in store.rides()) if (!r.status.final) delete(r, REASON_WITHDRAWN)
    }

    /** Called with [lock] held. Stores the end of the ride, then cancels its request in flight. */
    private suspend fun delete(r: QueuedRide, reason: String) {
        var n = r.copy(status = RideStatus.DELETED, reason = reason, waitingUpdate = false)
        if (n.attempted && !n.deletePending) n = owe(n)
        store.update(n)
        inFlight?.takeIf { it.order == r.order && it.call != IngestCall.DELETE }?.job?.cancel()
    }

    suspend fun appUpdate() = lock.withLock {
        val now = clock.nowS()
        for (r in store.rides()) {
            if (!r.waitingUpdate) continue
            store.update(r.copy(waitingUpdate = false, nextAt = now, deleteNextAt = if (r.deletePending) now else r.deleteNextAt))
        }
    }

    suspend fun rides(): List<QueuedRide> = store.rides()

    // ---- one run -----------------------------------------------------------------------

    /**
     * One pass over the queue. Returns the next time (queue seconds) a request is due, or
     * null. With [uploads] false only owed delete calls are sent (upload switched off).
     * [mayUpload] is asked again before every upload request, so a run stops after the
     * request in flight when the switch goes off or a recording starts.
     */
    suspend fun run(uploads: Boolean = true, mayUpload: () -> Boolean = { true }): Long? {
        val deletes = lock.withLock { store.rides().filter { it.deletePending }.sortedBy { it.deleteOrder } }
        for (d in deletes) sendDelete(d.order)
        if (!uploads) return nextDue(uploads)
        for (order in store.rides().map { it.order }) {
            if (!mayUpload()) return nextDue(uploads = false)
            val r = lock.withLock {
                val r = store.ride(order) ?: return@withLock null
                if (r.status.final || expire(r)) null else r
            } ?: continue
            if (!r.waitingUpdate && r.nextAt <= clock.nowS()) upload(order, mayUpload)
        }
        return nextDue(uploads = mayUpload())
    }

    suspend fun nextDue(uploads: Boolean = true): Long? = store.rides().flatMap { r ->
        listOfNotNull(
            r.deleteNextAt?.takeIf { r.deletePending && !r.waitingUpdate },
            r.nextAt.takeIf { uploads && !r.status.final && !r.waitingUpdate },
        )
    }.minOrNull()

    /** Gives a ride up when it is too old. True when it did. */
    private suspend fun expire(r: QueuedRide): Boolean {
        val days = if (r.other5xx) params.giveUpAfterOther5xxDays else params.keepIfOnly429503NetworkDays
        if (clock.nowS() - r.queuedAt <= days * DAY_S) return false
        var n = r.copy(status = RideStatus.REJECTED, reason = REASON_EXPIRED, waitingUpdate = false)
        if (n.attempted) n = owe(n)
        store.update(n)
        return true
    }

    private suspend fun owe(r: QueuedRide) =
        r.copy(deletePending = true, deleteNextAt = clock.nowS(), deleteFails = 0, deleteOrder = store.nextDeleteOrder())

    private suspend fun upload(order: Long, mayUpload: () -> Boolean) {
        repeat(MAX_STEPS) {
            if (!mayUpload()) return
            val x = exchange(order) { pickUpload(order) } ?: return
            val more = lock.withLock {
                val r = store.ride(order) ?: return
                // Deleted while the request was out: the answer no longer matters.
                if (r.status.final || x.result == null) return
                handle(r, x.call, x.seq, x.result)
            }
            if (!more) return
        }
    }

    /** The next chunk, or finish. Null when the ride ended. Called with [lock] held. */
    private suspend fun pickUpload(order: Long): Pick? {
        val r = store.ride(order) ?: return null
        if (r.status.final) return null
        val bodies = store.bodies(order) ?: return null
        val seq = (0 until r.chunkCount).firstOrNull { it !in r.acked } ?: return Pick(IngestCall.FINISH, null, bodies.finish)
        if (!r.attempted) store.update(r.copy(attempted = true))
        return Pick(IngestCall.CHUNK, seq, bodies.chunks[seq])
    }

    /** The owed delete call of a ride, when it is due. Called with [lock] held. */
    private suspend fun pickDelete(order: Long): Pick? {
        val r = store.ride(order) ?: return null
        if (!r.deletePending || r.waitingUpdate || (r.deleteNextAt ?: 0) > clock.nowS()) return null
        return store.bodies(order)?.let { Pick(IngestCall.DELETE, null, it.delete) }
    }

    /**
     * Sends the request [pick] chooses; null when it chooses none. The request is
     * registered as in flight under the same lock it was picked in and starts only after
     * that, so a delete either comes first and nothing is picked, or finds the request and
     * cancels it. There is no moment in between in which a chunk of a deleted ride leaves.
     */
    private suspend fun exchange(order: Long, pick: suspend () -> Pick?): Exchange? = coroutineScope {
        val (p, job) = lock.withLock {
            val p = pick() ?: return@coroutineScope null
            val job = async(start = CoroutineStart.LAZY) { transport.send(order, p.call, p.seq, p.body) }
            inFlight = InFlight(order, p.call, job)
            p to job
        }
        val result = try {
            job.await()
        } catch (e: CancellationException) {
            if (job.isCancelled && isActive) null else throw e
        } finally {
            inFlight = null
        }
        Exchange(p.call, p.seq, result)
    }

    /** Applies an answer to an upload call. True to send the next request of the ride now. */
    private suspend fun handle(r: QueuedRide, call: IngestCall, seq: Int?, res: TransportResult): Boolean {
        val a = res as? TransportResult.Answer
        if (a == null) {
            store.update(backoff(r, null))
            return false
        }
        val code = a.http
        when {
            code == 200 && call == IngestCall.CHUNK -> {
                store.update(r.copy(fails = 0, acked = r.acked + seq!!, status = RideStatus.UPLOADING))
                return true
            }
            code == 200 -> {
                store.update(
                    r.copy(fails = 0, status = RideStatus.UPLOADED, answer = a.body?.status?.let(::wire),
                        releaseNotBefore = a.body?.releaseNotBefore),
                )
            }
            code == 404 && call == IngestCall.CHUNK && seq == 0 -> store.update(backoff(r, a))
            code == 404 -> {
                store.update(r.copy(acked = emptySet(), status = RideStatus.QUEUED))
                return true
            }
            code == 410 -> store.update(r.copy(status = RideStatus.DELETED, reason = REASON_SERVER))
            code == 426 -> store.update(r.copy(waitingUpdate = true))
            code >= 500 || code == 429 -> {
                val other = r.other5xx || (code >= 500 && code != 503)
                store.update(backoff(r.copy(other5xx = other), a))
            }
            else -> store.update(r.copy(status = RideStatus.REJECTED, reason = code.toString()))
        }
        return false
    }

    private suspend fun sendDelete(order: Long) {
        val res = exchange(order) { pickDelete(order) }?.result ?: return
        lock.withLock {
            val r = store.ride(order) ?: return
            val code = (res as? TransportResult.Answer)?.http
            when {
                code == null || code == 429 || code >= 500 -> store.update(deleteBackoff(r, res as? TransportResult.Answer))
                code == 426 -> store.update(r.copy(waitingUpdate = true))
                code == 200 || code == 404 || code == 410 -> store.update(r.copy(deletePending = false, deleteOrder = null))
                else -> store.update(
                    r.copy(deletePending = false, deleteOrder = null, status = RideStatus.DELETE_FAILED, reason = code.toString()),
                )
            }
        }
    }

    private fun delay(fails: Int, a: TransportResult.Answer?): Long {
        val steps = params.retryBackoffS
        return maxOf(steps[minOf(fails, steps.size - 1)], a?.retryAfterS ?: 0L)
    }

    private fun backoff(r: QueuedRide, a: TransportResult.Answer?) =
        r.copy(fails = r.fails + 1, nextAt = clock.nowS() + delay(r.fails, a))

    private fun deleteBackoff(r: QueuedRide, a: TransportResult.Answer?) =
        r.copy(deleteFails = r.deleteFails + 1, deleteNextAt = clock.nowS() + delay(r.deleteFails, a))

    companion object {
        const val DAY_S = 86_400L
        /** A bound only; the model uses the same. */
        const val MAX_STEPS = 40
        const val REASON_USER = "user"
        const val REASON_SERVER = "server"
        const val REASON_WITHDRAWN = "withdrawn"
        const val REASON_EXPIRED = "expired"

        private fun wire(s: ResponseStatus): String =
            ModelJson.encodeToJsonElement(ResponseStatus.serializer(), s).jsonPrimitive.content
    }
}
