package com.rzailabs.receptionmonitor.upload.net

import com.rzailabs.receptionmonitor.model.ResponseStatus
import com.rzailabs.receptionmonitor.upload.chunk.Gzip
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.TransportResult
import java.net.ServerSocket
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.OkHttpClient
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/** S3: the HTTP transport against a local fake server. */
class HttpTransportTest {
    private lateinit var server: MockWebServer
    private val body = Gzip.compress("""{"ride_id":"x"}""".encodeToByteArray())

    @Before fun start() {
        server = MockWebServer()
        server.start()
    }

    @After fun stop() = server.close()

    private fun transport(client: OkHttpClient = HttpTransport.defaultClient()) =
        HttpTransport(server.url("/functions/v1/").toString(), client)

    @Test
    fun postsGzipBodyToTheCallPathAndReadsTheAnswer() = runBlocking {
        server.enqueue(MockResponse.Builder().code(200).body("""{"status":"stored"}""").build())
        val res = transport().send(1, IngestCall.CHUNK, 0, body) as TransportResult.Answer
        assertEquals(200, res.http)
        assertEquals(ResponseStatus.STORED, res.body?.status)
        val req = server.takeRequest(5, TimeUnit.SECONDS)!!
        assertEquals("/functions/v1/ingest/v1/chunk", req.url.encodedPath)
        assertEquals("POST", req.method)
        assertEquals("gzip", req.headers["Content-Encoding"])
        assertEquals("application/json", req.headers["Content-Type"]?.substringBefore(';'))
        assertNull("no identifiers in the URL", req.url.query)
        assertNull(req.headers["Cookie"])
        assertArrayEquals(body, req.body!!.toByteArray())
    }

    @Test
    fun retryAfterIsTheLargerOfHeaderAndBodyCappedAtADay() = runBlocking {
        server.enqueue(MockResponse.Builder().code(429).addHeader("Retry-After", "120").body("""{"status":"rate_limited","retry_after_s":30}""").build())
        server.enqueue(MockResponse.Builder().code(503).addHeader("Retry-After", "10").body("""{"status":"unavailable","retry_after_s":300}""").build())
        server.enqueue(MockResponse.Builder().code(429).addHeader("Retry-After", "999999999").build())
        server.enqueue(MockResponse.Builder().code(503).addHeader("Retry-After", "Wed, 21 Oct 2026 07:28:00 GMT").build())
        val t = transport()
        assertEquals(120L, (t.send(1, IngestCall.CHUNK, 0, body) as TransportResult.Answer).retryAfterS)
        assertEquals(300L, (t.send(1, IngestCall.CHUNK, 0, body) as TransportResult.Answer).retryAfterS)
        assertEquals(HttpTransport.MAX_RETRY_AFTER_S, (t.send(1, IngestCall.FINISH, null, body) as TransportResult.Answer).retryAfterS)
        // A date is not read; the queue's own backoff step applies.
        assertEquals(0L, (t.send(1, IngestCall.DELETE, null, body) as TransportResult.Answer).retryAfterS)
    }

    @Test
    fun noRedirectIsFollowed() = runBlocking {
        server.enqueue(MockResponse.Builder().code(307).addHeader("Location", server.url("/elsewhere").toString()).build())
        val res = transport().send(1, IngestCall.CHUNK, 0, body) as TransportResult.Answer
        assertEquals(307, res.http)
        assertEquals(1, server.requestCount)
    }

    @Test
    fun aTimeoutIsNoAnswer() = runBlocking {
        server.enqueue(MockResponse.Builder().code(200).headersDelay(3, TimeUnit.SECONDS).body("{}").build())
        val client = HttpTransport.defaultClient().newBuilder().readTimeout(300, TimeUnit.MILLISECONDS).build()
        assertEquals(TransportResult.NoAnswer, transport(client).send(1, IngestCall.CHUNK, 0, body))
    }

    @Test
    fun aClosedPortIsNoAnswer() = runBlocking {
        val port = ServerSocket(0).use { it.localPort }
        val t = HttpTransport("http://127.0.0.1:$port/functions/v1")
        assertEquals(TransportResult.NoAnswer, t.send(1, IngestCall.CHUNK, 0, body))
    }

    @Test
    fun aBodyThatIsNotAResponseIsNull() = runBlocking {
        server.enqueue(MockResponse.Builder().code(502).body("<html>bad gateway</html>").build())
        val res = transport().send(1, IngestCall.CHUNK, 0, body) as TransportResult.Answer
        assertEquals(502, res.http)
        assertNull(res.body)
    }

    @Test
    fun cancellingTheCallerCancelsTheRequest() = runBlocking {
        server.enqueue(MockResponse.Builder().code(200).headersDelay(20, TimeUnit.SECONDS).body("{}").build())
        val t = transport()
        val job = async(Dispatchers.IO) { t.send(1, IngestCall.CHUNK, 0, body) }
        server.takeRequest(5, TimeUnit.SECONDS)!!
        delay(100)
        job.cancel()
        val cancelled = withTimeout(3_000) {
            try {
                job.await()
                false
            } catch (e: CancellationException) {
                true
            }
        }
        assertTrue("the send ends at once with a cancellation", cancelled)
    }
}
