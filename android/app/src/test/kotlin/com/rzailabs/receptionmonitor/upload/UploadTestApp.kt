package com.rzailabs.receptionmonitor.upload

import androidx.work.testing.WorkManagerTestInitHelper
import com.rzailabs.receptionmonitor.AppContainer
import com.rzailabs.receptionmonitor.ReceptionMonitorApp
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.QueuedRide
import com.rzailabs.receptionmonitor.upload.queue.RideBodies
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import com.rzailabs.receptionmonitor.upload.queue.Transport
import com.rzailabs.receptionmonitor.upload.queue.TransportResult
import java.util.Collections

class MemoryUploadSettingsStore : UploadSettingsStore {
    var since: Long? = null
    var version: Int? = null
    var withdrawn = false
    override fun enabledSinceWallMs() = since
    override fun setEnabledSince(wallMs: Long?) { since = wallMs }
    override fun lastVersionCode() = version
    override fun setLastVersionCode(code: Int) { version = code }
    override fun withdrawalPending() = withdrawn
    override fun setWithdrawn() { since = null; withdrawn = true }
    override fun clearWithdrawal() { withdrawn = false }
}

/** Notes every request and answers it with [code]. */
class NotingTransport(@Volatile var code: Int = 200) : Transport {
    class Sent(val order: Long, val call: IngestCall, val body: ByteArray)

    val sent: MutableList<Sent> = Collections.synchronizedList(mutableListOf())
    val calls: List<Pair<Long, IngestCall>> get() = sent.map { it.order to it.call }

    override suspend fun send(ride: Long, call: IngestCall, seq: Int?, body: ByteArray): TransportResult {
        sent += Sent(ride, call, body)
        return TransportResult.Answer(code, null)
    }
}

/**
 * The real app with an upload queue that talks to [transport]. WorkManager runs nothing by
 * itself here (its network constraint is never met), so a test runs the cycle.
 */
class UploadTestApp : ReceptionMonitorApp() {
    val transport = NotingTransport()
    lateinit var service: UploadService
        private set

    override fun onCreate() {
        WorkManagerTestInitHelper.initializeTestWorkManager(this)
        super.onCreate()
    }

    override fun createContainer() = AppContainer(this) { c -> UploadService.create(c, transport).also { service = it } }

    /** Puts a ride into the queue as the server and the phone would have left it. */
    suspend fun addRide(n: Int, status: RideStatus, change: (QueuedRide) -> QueuedRide = { it }): QueuedRide {
        checkNotNull(container.upload)
        val ride = QueuedRide(
            order = 0, rideId = "00000000-0000-4000-8000-%012d".format(n), rideSecret = "$n".repeat(43).take(43),
            recordingId = "rec-$n", legIndex = 0, chunkCount = 2, sampleCount = 100, status = status,
            queuedAt = 0, nextAt = 0, fromStation = "FROM$n", toStation = "TO$n", startedHour = "2026-12-22T09:00:00+02:00",
            attempted = status == RideStatus.UPLOADED || status == RideStatus.UPLOADING,
        ).let(change)
        val body = byteArrayOf(1)
        return ride.copy(order = service.store.insert(ride, RideBodies(listOf(body, body), body, body)))
    }
}
