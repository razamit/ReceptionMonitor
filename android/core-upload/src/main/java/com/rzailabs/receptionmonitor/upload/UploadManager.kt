package com.rzailabs.receptionmonitor.upload

import com.rzailabs.receptionmonitor.privacy.KeptRide
import com.rzailabs.receptionmonitor.privacy.KeptRides
import com.rzailabs.receptionmonitor.upload.chunk.ChunkBuilder
import com.rzailabs.receptionmonitor.upload.chunk.HeaderContext
import com.rzailabs.receptionmonitor.upload.chunk.RideKeys
import com.rzailabs.receptionmonitor.upload.queue.QueueClock
import com.rzailabs.receptionmonitor.upload.queue.QueueStore
import com.rzailabs.receptionmonitor.upload.queue.QueuedRide
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import com.rzailabs.receptionmonitor.upload.queue.UploadQueue
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * Puts a recording's kept rides into the upload queue and runs the queue.
 *
 * [prepare] takes only [KeptRides], which only the privacy filter makes, so nothing but
 * filter output reaches the queue (plan section 4). Each recording is prepared once:
 * a leg already in the queue is skipped, so an app kill halfway through a recording
 * neither loses nor doubles a ride. A ride the builder refuses becomes a final
 * `rejected` entry with the builder's reason, shown in My rides and never sent.
 *
 * Runs never overlap: two at once could send the same chunk twice. A user delete does
 * not wait for a run; the queue cancels that ride's request in flight.
 */
class UploadManager(
    private val queue: UploadQueue,
    private val store: QueueStore,
    private val builder: ChunkBuilder,
    private val clock: QueueClock,
    private val keys: () -> RideKeys = RideKeys::random,
) {
    private val runLock = Mutex()
    private val prepareLock = Mutex()

    /** What [prepare] did with a recording. */
    data class Prepared(val queued: Int, val refused: Int, val alreadyDone: Boolean)

    suspend fun isPrepared(recordingId: String): Boolean = recordingId in store.preparedRecordings()

    suspend fun prepare(recordingId: String, kept: KeptRides, ctx: HeaderContext): Prepared = prepareLock.withLock {
        if (isPrepared(recordingId)) return@withLock Prepared(0, 0, alreadyDone = true)
        val inQueue = store.rides().filter { it.recordingId == recordingId }.map { it.legIndex }.toSet()
        var queued = 0
        var refused = 0
        for (ride in kept.rides) {
            if (ride.legIndex in inQueue) continue
            when (val r = builder.build(ride, ctx, keys())) {
                is ChunkBuilder.Result.Built -> {
                    queue.enqueue(r.ride, recordingId)
                    queued++
                }
                is ChunkBuilder.Result.Refused -> {
                    queue.enqueueFinal(refusedEntry(recordingId, ride, r.reason))
                    refused++
                }
            }
        }
        store.markPrepared(recordingId)
        Prepared(queued, refused, alreadyDone = false)
    }

    /** One pass over the queue; see [UploadQueue.run]. Returns the next due queue time. */
    suspend fun run(uploads: Boolean, mayUpload: () -> Boolean = { true }): Long? =
        runLock.withLock { queue.run(uploads, mayUpload) }

    /** A new app version runs: requests held back by a 426 answer may go out again. */
    suspend fun appUpdate() = queue.appUpdate()

    /** Seconds from now until [dueS] (a queue time), never negative. */
    fun delayUntil(dueS: Long): Long = maxOf(0L, dueS - clock.nowS())

    suspend fun delete(order: Long) = queue.userDelete(order)

    /**
     * The rider deleted a recording: every ride from it is deleted too, and the recording
     * counts as prepared, so a prepare running at the same time cannot queue it again.
     */
    suspend fun deleteRecording(recordingId: String) = prepareLock.withLock {
        store.markPrepared(recordingId)
        for (r in store.rides()) if (r.recordingId == recordingId) queue.userDelete(r.order)
    }

    /**
     * The rider withdrew consent. [recordingIds] are the recordings on the phone: they
     * count as prepared, so none of them is queued later, also not by a prepare running at
     * the same time or after the rider agreed again. Then [UploadQueue.withdraw].
     */
    suspend fun withdraw(recordingIds: Collection<String>) = prepareLock.withLock {
        recordingIds.forEach { store.markPrepared(it) }
        queue.withdraw()
    }

    suspend fun rides(): List<QueuedRide> = queue.rides()

    private fun refusedEntry(recordingId: String, ride: KeptRide, reason: String): QueuedRide {
        val now = clock.nowS()
        // Never sent, so it gets no ride ID or secret.
        return QueuedRide(
            order = 0, rideId = "", rideSecret = "", recordingId = recordingId, legIndex = ride.legIndex,
            chunkCount = 0, sampleCount = ride.sampleCount, status = RideStatus.REJECTED, reason = reason,
            queuedAt = now, nextAt = now, fromStation = ride.fromStation, toStation = ride.toStation,
            startedHour = ride.startedHour, durationS = ride.durationS,
        )
    }
}
