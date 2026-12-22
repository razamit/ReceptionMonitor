package com.rzailabs.receptionmonitor.upload

import com.rzailabs.receptionmonitor.model.ResponseStatus
import com.rzailabs.receptionmonitor.model.TickReadings
import com.rzailabs.receptionmonitor.privacy.RawRecordingAdapter
import com.rzailabs.receptionmonitor.upload.chunk.ChunkBuilder
import com.rzailabs.receptionmonitor.upload.chunk.PreparedRide
import com.rzailabs.receptionmonitor.upload.net.HttpTransport
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.InMemoryQueueStore
import com.rzailabs.receptionmonitor.upload.queue.QueueClock
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import com.rzailabs.receptionmonitor.upload.queue.TransportResult
import com.rzailabs.receptionmonitor.upload.queue.UploadQueue
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

/**
 * S3: end to end against a local Supabase stack running the ingest function. Runs only
 * when the `RM_E2E_INGEST_BASE` environment variable gives its address, such as
 * http://127.0.0.1:55321/functions/v1.
 *
 * A privacy fixture recording, moved to a recent hour, goes through the filter, the
 * builder, the queue and the HTTP transport; every ride is accepted; a rider delete
 * goes out; the deleted ride's ID is refused afterwards (410).
 */
class LocalStackE2eTest {
    private val base = System.getProperty("e2eBase").orEmpty()

    @Test
    fun uploadFinishDeleteAgainstTheLocalStack() = runBlocking {
        assumeTrue("RM_E2E_INGEST_BASE not set", base.isNotBlank())
        val (filter, plain) = TestRides.fromCase(CASE)
        // The radio sampler gave nothing on the first three samples of every leg: they are
        // sent all the same, so the server's C3 sees the true start.
        val silent = filter.filter(
            RawRecordingAdapter.toRecording(plain.ticks, plain.startElapsedMs, plain.startWallMs, 1, "2026-12-20.2"),
        ).rides.flatMap { r -> r.samples.take(3).map { it.tick } }.toSet()
        val (_, rec) = TestRides.fromCase(CASE) { i -> if (i in silent) TickReadings() else TestRides.readingsFor(i) }
        // The server takes started_hour from the last 30 days only: move the recording to
        // three hours ago. Offsets and positions do not change.
        val shift = System.currentTimeMillis() - 3 * 3_600_000L - rec.startWallMs
        val ticks = rec.ticks.map { t -> t.copy(wallMs = t.wallMs + shift, fix = t.fix?.copy(wallMs = t.fix!!.wallMs + shift)) }
        val kept = filter.keepForUpload(ticks, rec.startElapsedMs, rec.startWallMs + shift)
        assertTrue(kept.rides.isNotEmpty())
        assertTrue(kept.rides.all { r -> r.samples.take(3).all { it.readings.radio == null } })

        val transport = HttpTransport(base)
        val store = InMemoryQueueStore()
        val clock = QueueClock { System.currentTimeMillis() / 1000 }
        val queue = UploadQueue(store, transport, clock, TestRides.params)
        val builder = ChunkBuilder(TestRides.params)
        val manager = UploadManager(queue, store, builder, clock)

        // Built here too, so the test keeps the bodies the queue drops once a ride is final.
        val prepared: List<PreparedRide> = kept.rides.map { (builder.build(it, TestRides.ctx) as ChunkBuilder.Result.Built).ride }
        val orders = prepared.map { queue.enqueue(it, "e2e") }
        manager.run(uploads = true)

        for (o in orders) {
            val r = store.ride(o)!!
            assertEquals("ride ${r.legIndex}: reason ${r.reason}", RideStatus.UPLOADED, r.status)
            assertTrue(r.answer == "accepted" || r.answer == "quarantined")
            println("e2e ride ${r.legIndex} ${r.fromStation}-${r.toStation}: ${r.sampleCount} samples in ${r.chunkCount} chunks, ${r.answer}, release ${r.releaseNotBefore}")
        }

        // The same chunk again on a finished ride is an idempotent duplicate (a retry after
        // a lost answer must not fail the ride).
        val first = prepared.first()
        val again = transport.send(orders.first(), IngestCall.CHUNK, 0, first.chunks[0]) as TransportResult.Answer
        println("e2e resend chunk 0 after finish: ${again.http} ${again.body?.status}")
        assertEquals(200, again.http)
        assertEquals(ResponseStatus.DUPLICATE, again.body?.status)

        // A rider delete with the switch off: only the delete goes out.
        manager.delete(orders.first())
        assertTrue(store.ride(orders.first())!!.deletePending)
        manager.run(uploads = false)
        val deleted = store.ride(orders.first())!!
        assertEquals(RideStatus.DELETED, deleted.status)
        assertFalse("the delete was answered", deleted.deletePending)

        // The deleted ride's ID is refused for ever, also with its own secret.
        val after = transport.send(orders.first(), IngestCall.CHUNK, 0, first.chunks[0]) as TransportResult.Answer
        println("e2e chunk 0 after delete: ${after.http} ${after.body?.status}")
        assertEquals(410, after.http)
        val deleteAgain = transport.send(orders.first(), IngestCall.DELETE, null, first.delete) as TransportResult.Answer
        println("e2e delete again: ${deleteAgain.http}")
        assertTrue(deleteAgain.http == 200 || deleteAgain.http == 410)
    }

    private companion object {
        const val CASE = "e-grid-break-012"
    }
}
