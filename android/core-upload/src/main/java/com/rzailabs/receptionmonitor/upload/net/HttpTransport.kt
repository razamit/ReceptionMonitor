package com.rzailabs.receptionmonitor.upload.net

import com.rzailabs.receptionmonitor.model.IngestResponse
import com.rzailabs.receptionmonitor.model.ModelJson
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.Transport
import com.rzailabs.receptionmonitor.upload.queue.TransportResult
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlinx.coroutines.suspendCancellableCoroutine
import okhttp3.Call
import okhttp3.Callback
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response

/**
 * Sends the queue's gzip bodies to the ingest function: POST <base>/ingest/v1/<call> with
 * `Content-Encoding: gzip` (plan section 2). Every identifier is in the body, none in the
 * URL. No cookies, no cache, no identifying headers beyond OkHttp's default user agent.
 * A network failure, a timeout or a cancelled call is [TransportResult.NoAnswer].
 */
class HttpTransport(
    baseUrl: String,
    private val client: OkHttpClient = defaultClient(),
) : Transport {
    private val base = baseUrl.trimEnd('/')

    init {
        require(base.startsWith("https://") || base.startsWith("http://")) { "ingest base must be http(s)" }
    }

    override suspend fun send(ride: Long, call: IngestCall, seq: Int?, body: ByteArray): TransportResult {
        val request = Request.Builder()
            .url("$base/ingest/v1/${call.path}")
            .header("Content-Encoding", "gzip")
            .header("Cache-Control", "no-store")
            .post(body.toRequestBody(JSON))
            .build()
        val c = client.newCall(request)
        return try {
            c.await().use { answer(it) }
        } catch (e: IOException) {
            TransportResult.NoAnswer
        }
    }

    private fun answer(res: Response): TransportResult {
        val text = res.body.byteStream().use { s -> s.readNBytes(MAX_BODY_BYTES).decodeToString() }
        val body = try {
            if (text.isBlank()) null else ModelJson.decodeFromString(IngestResponse.serializer(), text)
        } catch (e: Exception) {
            null
        }
        val header = res.header("Retry-After")?.trim()?.toLongOrNull()?.coerceIn(0, MAX_RETRY_AFTER_S) ?: 0L
        val fromBody = body?.retryAfterS?.toLong()?.coerceIn(0, MAX_RETRY_AFTER_S) ?: 0L
        return TransportResult.Answer(res.code, body, maxOf(header, fromBody))
    }

    private suspend fun Call.await(): Response = suspendCancellableCoroutine { cont ->
        cont.invokeOnCancellation { cancel() }
        enqueue(object : Callback {
            override fun onResponse(call: Call, response: Response) {
                cont.resume(response) { _, r, _ -> r.close() }
            }

            override fun onFailure(call: Call, e: IOException) {
                if (cont.isActive) cont.resumeWith(Result.failure(e))
            }
        })
    }

    companion object {
        private val JSON = "application/json".toMediaType()
        private const val MAX_BODY_BYTES = 16 * 1024
        /** A Retry-After longer than a day is read as a day; the queue retries daily anyway. */
        const val MAX_RETRY_AFTER_S = 86_400L

        fun defaultClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(20, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .callTimeout(90, TimeUnit.SECONDS)
            .retryOnConnectionFailure(false)
            .followRedirects(false)
            .cache(null)
            .build()
    }
}
