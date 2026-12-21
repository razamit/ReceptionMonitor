package com.rzailabs.receptionmonitor.nettest.http

import com.rzailabs.receptionmonitor.model.TestErr
import com.rzailabs.receptionmonitor.nettest.budget.BudgetParams
import com.rzailabs.receptionmonitor.nettest.budget.BudgetManager
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

/** The throughput test against a local stand-in endpoint with injected faults. */
class HttpThroughputTesterTest {
    private val server = LocalEndpoint()
    private val network = LoopbackNetwork()
    private val binding = StaticBinding(network)
    private val tester = HttpThroughputTester(binding, HttpClients(), Endpoint(server.baseUrl), networkWaitMs = 500)

    /** Light sizes with one second cuts, so the fault cases stay quick. */
    private val quick = BudgetParams.LIGHT.copy(downCutS = 1, upCutS = 1)

    @After
    fun tearDown() = server.close()

    @Test
    fun aFullTestMovesEveryByteInBothDirections() = runBlocking {
        for (p in listOf(BudgetParams.LIGHT, BudgetParams.DETAILED)) {
            val out = tester.run(p)
            val r = out.reading
            assertNull(r.testErr)
            assertEquals(p.downBytes, r.downBytes)
            assertEquals(p.upBytes, r.upBytes)
            assertTrue(r.downKbps!! > 0)
            assertTrue(r.upKbps!! > 0)
            assertTrue(r.downMs!! >= 1)
            assertTrue(r.upMs!! >= 1)
            assertTrue(out.wireBytes >= p.downBytes.toLong() + p.upBytes)
            assertTrue("wire ${out.wireBytes}", out.wireBytes <= BudgetManager.plannedThroughputBytes(p))
        }
        assertEquals(2, server.uploadsReceived.get())
    }

    @Test
    fun aStalledDownloadIsCutAndKeepsItsBytes() = runBlocking {
        server.mode = LocalEndpoint.Mode.STALL_BODY
        server.slowMs = 5_000
        val t0 = System.nanoTime()
        val r = tester.download(quick)
        val tookMs = (System.nanoTime() - t0) / 1_000_000
        assertTrue(r.cut)
        assertNull(r.failure)
        assertTrue("bytes ${r.bytes}", r.bytes in 128 * 1024L until 1_048_576L)
        assertTrue(r.kbps!! > 0)
        assertTrue("took $tookMs ms", tookMs < 1_800)
    }

    @Test
    fun noAnswerBeforeTheCutIsATimeoutOfZeroBytes() = runBlocking {
        server.mode = LocalEndpoint.Mode.SLOW_HEADERS
        server.slowMs = 3_000
        val out = tester.run(quick)
        val r = out.reading
        assertEquals(TestErr.TIMEOUT, r.testErr)
        assertEquals(0, r.downBytes)
        assertEquals(0.0, r.downKbps!!, 0.0)
        assertNull(r.downMs)
    }

    @Test
    fun aStalledUploadIsCutWithoutReportedBytes() = runBlocking {
        server.mode = LocalEndpoint.Mode.STALL_BODY
        server.slowMs = 5_000
        val r = tester.upload(quick)
        assertTrue(r.cut)
        assertNull(r.failure)
        assertEquals(0L, r.bytes)
        assertNull(r.kbps)
        assertTrue("handed ${r.wireBodyBytes}", r.wireBodyBytes > 0)
    }

    /** Ticket 0011: the body fits the send buffer, the answer never comes. */
    @Test
    fun anUnansweredUploadReportsNoBytesAndNoKbpsButCountsForTheBudget() = runBlocking {
        server.swallowUpload = true
        server.slowMs = 5_000
        val out = tester.run(quick)
        val r = out.reading
        assertEquals(TestErr.CUT, r.testErr)
        assertEquals(0, r.upBytes)
        assertNull(r.upKbps)
        assertTrue("up_ms ${r.upMs}", r.upMs!! in 900..2_500)
        assertEquals(quick.downBytes, r.downBytes)
        assertTrue("wire ${out.wireBytes}", out.wireBytes >= quick.downBytes.toLong() + quick.upBytes)
    }

    /** Review W13 should-fix 6: an upload answered 503 after the full body still counts its bytes. */
    @Test
    fun aRejectedUploadStillCountsItsBodyForTheBudget() = runBlocking {
        server.mode = LocalEndpoint.Mode.STATUS
        server.status = 503
        val r = tester.upload(BudgetParams.LIGHT)
        assertEquals(Failure.ENDPOINT, r.failure)
        assertEquals(0L, r.bytes)
        assertNull(r.kbps)
        assertEquals(BudgetParams.LIGHT.upBytes.toLong(), r.wireBodyBytes)
        val out = tester.run(BudgetParams.LIGHT)
        assertTrue("wire ${out.wireBytes}", out.wireBytes >= BudgetParams.LIGHT.upBytes)
    }

    /** Review W13 should-fix 3: a body of the wrong size is http, and never read past its size. */
    @Test
    fun aDownloadOfTheWrongDeclaredSizeIsHttpAndNotRead() = runBlocking {
        server.downBodyBytes = 300
        val r = tester.download(quick)
        assertEquals(Failure.HTTP, r.failure)
        assertEquals(0L, r.bytes)
        assertNull(r.kbps)
        assertEquals(0L, r.wireBodyBytes)
    }

    @Test
    fun aLongerOrEndlessBodyIsHttpAndStopsAtTheRequestedSize() = runBlocking {
        server.downChunked = true
        server.downBodyBytes = -1
        val t0 = System.nanoTime()
        val r = tester.download(BudgetParams.LIGHT)
        val tookMs = (System.nanoTime() - t0) / 1_000_000
        assertEquals(Failure.HTTP, r.failure)
        assertNull(r.kbps)
        assertEquals(BudgetParams.LIGHT.downBytes.toLong(), r.wireBodyBytes)
        assertTrue("took $tookMs ms", tookMs < 2_000)
    }

    @Test
    fun aShorterCompleteBodyIsHttpAndAnExactChunkedBodyPasses() = runBlocking {
        server.downChunked = true
        server.downBodyBytes = 1_000
        val short = tester.download(BudgetParams.LIGHT)
        assertEquals(Failure.HTTP, short.failure)
        assertEquals(1_000L, short.wireBodyBytes)
        server.downBodyBytes = null
        val exact = tester.download(BudgetParams.LIGHT)
        assertNull(exact.failure)
        assertEquals(BudgetParams.LIGHT.downBytes.toLong(), exact.bytes)
    }

    /** Review W13 should-fix 2: a lookup that hangs does not outlive the cut. */
    @Test
    fun aHangingLookupEndsAtTheCut() = runBlocking {
        network.lookupDelayMs = 10_000
        val t0 = System.nanoTime()
        val r = tester.download(quick)
        val tookMs = (System.nanoTime() - t0) / 1_000_000
        assertEquals(Failure.TIMEOUT, r.failure)
        assertTrue("took $tookMs ms", tookMs < 1_000 + CANCEL_GRACE_MS + 400)
    }

    @Test
    fun endpointErrorsCarryNoKbps() = runBlocking {
        server.mode = LocalEndpoint.Mode.STATUS
        server.status = 503
        val r = tester.run(BudgetParams.LIGHT).reading
        assertEquals(TestErr.ENDPOINT, r.testErr)
        assertNull(r.downKbps)
        assertNull(r.upKbps)
        assertEquals(0, r.downBytes)
    }

    @Test
    fun noNetworkIsAZeroResultWithoutTraffic() = runBlocking {
        binding.network = null
        val out = tester.run(BudgetParams.LIGHT)
        assertEquals(TestErr.NO_NETWORK, out.reading.testErr)
        assertEquals(0.0, out.reading.downKbps!!, 0.0)
        assertEquals(0.0, out.reading.upKbps!!, 0.0)
        assertEquals(0L, out.wireBytes)
    }

    @Test
    fun cancellingTheCoroutineEndsTheTestAtOnce() = runBlocking {
        server.mode = LocalEndpoint.Mode.STALL_BODY
        server.slowMs = 10_000
        val slow = BudgetParams.LIGHT.copy(downCutS = 30)
        val job = async { tester.run(slow) }
        delay(300)
        val t0 = System.nanoTime()
        job.cancel()
        try {
            job.await()
            fail("expected cancellation")
        } catch (e: CancellationException) {
            // expected
        }
        val tookMs = (System.nanoTime() - t0) / 1_000_000
        assertTrue("took $tookMs ms", tookMs < 1_000)
    }
}
