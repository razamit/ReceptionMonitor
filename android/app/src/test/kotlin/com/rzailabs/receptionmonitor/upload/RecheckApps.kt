package com.rzailabs.receptionmonitor.upload

import androidx.work.WorkManager
import androidx.work.testing.WorkManagerTestInitHelper
import com.rzailabs.receptionmonitor.AppContainer
import com.rzailabs.receptionmonitor.ReceptionMonitorApp
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.QueuedRide
import com.rzailabs.receptionmonitor.upload.queue.RideBodies
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import com.rzailabs.receptionmonitor.upload.queue.Transport
import com.rzailabs.receptionmonitor.upload.queue.TransportResult
import com.rzailabs.receptionmonitor.upload.work.UploadWorker
import java.util.Collections
import kotlinx.coroutines.CompletableDeferred

// W12 re-check (docs/reviews/W12-recheck.md).

/** Notes every request that started. With [gate] set a request waits in it; [out] says one is out. */
class GateTransport : Transport {
    val started: MutableList<Pair<Long, IngestCall>> = Collections.synchronizedList(mutableListOf())
    @Volatile var gate: CompletableDeferred<Unit>? = null
    @Volatile var out: CompletableDeferred<Unit>? = null

    override suspend fun send(ride: Long, call: IngestCall, seq: Int?, body: ByteArray): TransportResult {
        started += ride to call
        out?.complete(Unit)
        gate?.await()
        return TransportResult.Answer(200, null)
    }
}

/** The real app on a [GateTransport]. */
open class RecheckApp : ReceptionMonitorApp() {
    val transport = GateTransport()
    lateinit var service: UploadService
        private set

    override fun onCreate() {
        WorkManagerTestInitHelper.initializeTestWorkManager(this)
        super.onCreate()
    }

    override fun createContainer() = AppContainer(this) { c -> UploadService.create(c, transport).also { service = it } }

    /** How many background runs were asked for. None of them runs by itself in a test. */
    fun runsAskedFor(): Int = WorkManager.getInstance(this).getWorkInfosForUniqueWork(UploadWorker.TAG_NOW).get().size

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

/**
 * The new build starting on a phone that had the field build 30e8b0f: its ride store
 * is in place before the app's first line runs. The field build had no upload queue. The
 * file is a test resource of core-recorder, see FieldBuildUpgradeTest there.
 */
class FieldBuildApp : RecheckApp() {
    override fun createContainer(): AppContainer {
        val target = getDatabasePath("recorder.db").apply { parentFile!!.mkdirs() }
        FieldBuildApp::class.java.getResourceAsStream("/field-build-30e8b0f/recorder.db")!!.use { from ->
            target.outputStream().use { from.copyTo(it) }
        }
        return super.createContainer()
    }
}
