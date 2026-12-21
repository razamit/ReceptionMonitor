package com.rzailabs.receptionmonitor.nettest.http

import kotlinx.coroutines.delay

import kotlinx.coroutines.async

import com.rzailabs.receptionmonitor.model.ProbeErr
import java.net.ServerSocket
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The probe against a local stand-in endpoint with injected faults. */
class HttpProberTest {
    private val server = LocalEndpoint()
    private val network = LoopbackNetwork()
    private val binding = StaticBinding(network)
    private val prober = HttpProber(binding, HttpClients(), Endpoint(server.baseUrl))

    @After
    fun tearDown() = server.close()

    @Test
    fun aProbeReusesTheConnectionAndReportsTheHandshakeOnlyOnce() = runBlocking {
        val first = prober.probe(3_000).reading
        assertTrue(first.probeOk)
        assertEquals(false, first.connReused)
        assertNotNull(first.connectMs)
        assertNotNull(first.latencyMs)
        assertEquals("TLV", first.colo)
        assertEquals("cellcom", first.asnGroup)
        val second = prober.probe(3_000)
        assertTrue(second.reading.probeOk)
        assertEquals(true, second.reading.connReused)
        assertNull(second.reading.connectMs)
        // Traffic went through the bound network's resolver and socket factory.
        assertEquals(1, network.sockets.created.get())
        assertTrue(network.lookups.get() >= 1)
        assertTrue("wire ${second.wireBytes}", second.wireBytes in 100..1_000)
    }

    @Test
    fun unknownColoAndUnlistedGroupsAreLeftOut() = runBlocking {
        server.colo = "unknown"
        server.asnGroup = "AS1680"
        val r = prober.probe(3_000).reading
        assertTrue(r.probeOk)
        assertNull(r.colo)
        assertNull(r.asnGroup)
    }

    @Test
    fun aSlowAnswerIsATimeoutWithinTheLimit() = runBlocking {
        server.mode = LocalEndpoint.Mode.SLOW_HEADERS
        server.slowMs = 3_000
        val t0 = System.nanoTime()
        val r = prober.probe(800).reading
        val tookMs = (System.nanoTime() - t0) / 1_000_000
        assertFalse(r.probeOk)
        assertEquals(ProbeErr.TIMEOUT, r.probeErr)
        assertNull(r.latencyMs)
        assertTrue("took $tookMs ms", tookMs < 1_500)
    }

    @Test
    fun rateLimitsAndServerErrorsAreEndpointTrouble() = runBlocking {
        server.mode = LocalEndpoint.Mode.STATUS
        for (code in listOf(429, 500, 503)) {
            server.status = code
            val r = prober.probe(3_000).reading
            assertFalse(r.probeOk)
            assertEquals("status $code", ProbeErr.ENDPOINT, r.probeErr)
        }
        server.status = 404
        assertEquals(ProbeErr.HTTP, prober.probe(3_000).reading.probeErr)
        server.status = 302
        assertEquals(ProbeErr.HTTP, prober.probe(3_000).reading.probeErr)
    }

    @Test
    fun aFailedLookupIsDns() = runBlocking {
        network.dnsFails = true
        val r = prober.probe(3_000).reading
        assertEquals(ProbeErr.DNS, r.probeErr)
        assertNull(r.connReused)
    }

    @Test
    fun aRefusedConnectionIsConnect() = runBlocking {
        val closedPort = ServerSocket(0).use { it.localPort }
        val p = HttpProber(binding, HttpClients(), Endpoint("http://${LocalEndpoint.HOST}:$closedPort"))
        assertEquals(ProbeErr.CONNECT, p.probe(3_000).reading.probeErr)
    }

    @Test
    fun noBoundNetworkIsNoNetworkWithoutAnyTraffic() = runBlocking {
        binding.network = null
        val out = prober.probe(3_000)
        assertEquals(ProbeErr.NO_NETWORK, out.reading.probeErr)
        assertEquals(0L, out.wireBytes)
        assertEquals(0, network.sockets.created.get())
    }

    @Test
    fun aNewNetworkMeansANewConnection() = runBlocking {
        assertEquals(false, prober.probe(3_000).reading.connReused)
        assertEquals(true, prober.probe(3_000).reading.connReused)
        val other = LoopbackNetwork()
        binding.network = other
        val r = prober.probe(3_000).reading
        assertEquals(false, r.connReused)
        assertEquals(1, other.sockets.created.get())
    }

    /** Review W13 should-fix 2: a hung lookup gives timeout within the limit, and a cancel returns at once. */
    @Test
    fun aHangingLookupIsATimeoutWithinTheLimitAndCancelReturnsAtOnce() = runBlocking {
        val hung = LoopbackNetwork().apply { lookupDelayMs = 10_000 }
        val p = HttpProber(StaticBinding(hung), HttpClients(), Endpoint(server.baseUrl))
        val t0 = System.nanoTime()
        val r = p.probe(1_000).reading
        val tookMs = (System.nanoTime() - t0) / 1_000_000
        assertFalse(r.probeOk)
        assertEquals(ProbeErr.TIMEOUT, r.probeErr)
        assertTrue("took $tookMs ms", tookMs < 1_000 + CANCEL_GRACE_MS + 400)

        val job = async { p.probe(30_000) }
        delay(200)
        val t1 = System.nanoTime()
        job.cancel()
        try {
            job.await()
        } catch (e: kotlinx.coroutines.CancellationException) {
            // expected
        }
        val cancelMs = (System.nanoTime() - t1) / 1_000_000
        assertTrue("cancel took $cancelMs ms", cancelMs < 1_000)
    }
}
