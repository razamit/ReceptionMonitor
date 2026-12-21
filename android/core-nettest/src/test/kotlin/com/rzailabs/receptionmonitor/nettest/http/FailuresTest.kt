package com.rzailabs.receptionmonitor.nettest.http

import com.rzailabs.receptionmonitor.model.ProbeErr
import com.rzailabs.receptionmonitor.model.TestErr
import java.io.IOException
import java.net.ConnectException
import java.net.NoRouteToHostException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import javax.net.ssl.SSLHandshakeException
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class FailuresTest {

    @Test
    fun exceptionsMapToTheirKind() {
        assertEquals(Failure.DNS, FailureClassifier.of(UnknownHostException("x")))
        assertEquals(Failure.TLS, FailureClassifier.of(SSLHandshakeException("x")))
        assertEquals(Failure.CONNECT, FailureClassifier.of(ConnectException("x")))
        assertEquals(Failure.CONNECT, FailureClassifier.of(NoRouteToHostException("x")))
        assertEquals(Failure.TIMEOUT, FailureClassifier.of(SocketTimeoutException("x")))
        assertEquals(Failure.OTHER, FailureClassifier.of(IOException("reset")))
    }

    @Test
    fun statusesMapToEndpointOrHttp() {
        assertNull(FailureClassifier.ofStatus(200))
        assertNull(FailureClassifier.ofStatus(204))
        assertEquals(Failure.ENDPOINT, FailureClassifier.ofStatus(429))
        assertEquals(Failure.ENDPOINT, FailureClassifier.ofStatus(500))
        assertEquals(Failure.ENDPOINT, FailureClassifier.ofStatus(503))
        assertEquals(Failure.HTTP, FailureClassifier.ofStatus(302))
        assertEquals(Failure.HTTP, FailureClassifier.ofStatus(404))
        assertEquals(Failure.HTTP, FailureClassifier.ofStatus(413))
    }

    @Test
    fun everyFailureHasAWireValueAndEndpointTroubleIsNotANetworkFailure() {
        Failure.entries.forEach { f ->
            assertEquals(f.name, f.asProbeErr().name)
            assertEquals(f.name, f.asTestErr().name)
        }
        assertFalse(Failure.ENDPOINT.isNetworkFailure)
        assertFalse(Failure.HTTP.isNetworkFailure)
        assertTrue(Failure.TIMEOUT.isNetworkFailure)
        assertEquals(ProbeErr.ENDPOINT, Failure.ENDPOINT.asProbeErr())
    }

    @Test
    fun aNetworkFailureIsZeroKbpsAndEndpointTroubleHasNone() {
        assertEquals(0.0, Transfer.failed(Failure.TIMEOUT).kbps!!, 0.0)
        assertEquals(0.0, Transfer.failed(Failure.NO_NETWORK).kbps!!, 0.0)
        assertNull(Transfer.failed(Failure.ENDPOINT).kbps)
        assertNull(Transfer.failed(Failure.HTTP).kbps)
    }

    @Test
    fun measuredKbpsIsBitsPerMillisecond() {
        val t = Transfer.measured(1_000_000, 0, 2_000_000_000, cut = false)
        assertEquals(2_000L, t.ms)
        assertEquals(4_000.0, t.kbps!!, 0.0)
        assertEquals(1L, Transfer.measured(10, 0, 10, cut = false).ms)
    }

    @Test
    fun aFailureWinsOverACutAndTheDownloadOverTheUpload() {
        val ok = Transfer.measured(100, 0, 1_000_000, cut = false)
        val cut = Transfer.measured(50, 0, 1_000_000, cut = true)
        val dns = Transfer.failed(Failure.DNS)
        val busy = Transfer.failed(Failure.ENDPOINT)
        assertEquals(TestErr.ENDPOINT, throughputReading(busy, dns).testErr)
        assertNull(throughputReading(ok, ok).testErr)
        assertEquals(TestErr.CUT, throughputReading(cut, ok).testErr)
        assertEquals(TestErr.CUT, throughputReading(ok, cut).testErr)
        assertEquals(TestErr.DNS, throughputReading(dns, cut).testErr)
        assertEquals(TestErr.DNS, throughputReading(cut, dns).testErr)
        val r = throughputReading(dns, ok)
        assertEquals(0, r.downBytes)
        assertEquals(0.0, r.downKbps!!, 0.0)
        assertNull(r.downMs)
        assertEquals(100, r.upBytes)
    }
}
