package com.rzailabs.receptionmonitor.nettest.http

import com.rzailabs.receptionmonitor.model.ThroughputReading
import com.rzailabs.receptionmonitor.nettest.budget.BudgetParams
import com.rzailabs.receptionmonitor.nettest.net.NetworkBinding
import java.util.Random
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Request
import okhttp3.RequestBody
import okio.BufferedSink

/** A finished throughput test and the bytes it cost, for the Budget Manager. */
data class ThroughputOutcome(val reading: ThroughputReading, val wireBytes: Long)

/** Runs one throughput test: a download, then an upload. */
fun interface ThroughputTester {
    suspend fun run(params: BudgetParams): ThroughputOutcome
}

/**
 * The throughput test (plan section 3) on the bound network: GET of the static
 * download file, cut at down_cut_s, then POST of random bytes to `/up`, cut at
 * up_cut_s. Each cut counts from the start of its request. A cut test keeps the bytes
 * it moved and reports `test_err = cut`; a test with no answer before the cut is
 * `timeout`.
 *
 * Upload bytes are counted as they are handed to the socket. After a cut that is an
 * upper bound, since some may still sit in the send buffer. A finished upload uses
 * the Worker's `X-Received-Bytes` count.
 *
 * `Accept-Encoding: identity` keeps the body as sent, so the bytes counted are the
 * bytes that crossed the network.
 */
class HttpThroughputTester(
    private val binding: NetworkBinding,
    private val clients: HttpClients,
    private val endpoint: Endpoint,
    private val networkWaitMs: Long = 3_000,
) : ThroughputTester {

    private val payload: ByteArray by lazy { ByteArray(MAX_UPLOAD_BYTES).also { Random().nextBytes(it) } }

    override suspend fun run(params: BudgetParams): ThroughputOutcome {
        val down = downloadWithOverhead(params)
        val up = uploadWithOverhead(params)
        val wire = down.first.bytes + up.first.bytes + down.second + up.second
        return ThroughputOutcome(throughputReading(down.first, up.first), wire)
    }

    /** Returns the transfer and the wire bytes of its heads. */
    internal suspend fun download(params: BudgetParams): Transfer = downloadWithOverhead(params).first

    internal suspend fun upload(params: BudgetParams): Transfer = uploadWithOverhead(params).first

    private suspend fun downloadWithOverhead(params: BudgetParams): Pair<Transfer, Long> {
        val network = binding.await(networkWaitMs) ?: return Transfer.failed(Failure.NO_NETWORK) to 0L
        val timings = CallTimings()
        val progress = TransferProgress()
        val request = Request.Builder()
            .url(endpoint.download(params))
            .header("Accept-Encoding", "identity")
            .header("Cache-Control", "no-cache")
            .tag(CallTimings::class.java, timings)
            .build()
        val call = clients.forNetwork(network).newCall(request)
        val result = runCall(call, params.downCutMs) { response ->
            val failure = FailureClassifier.ofStatus(response.code)
            if (failure == null) {
                progress.markStart()
                val source = response.body.source()
                val buffer = ByteArray(BUFFER_BYTES)
                val stream = source.inputStream()
                while (true) {
                    val n = stream.read(buffer)
                    if (n < 0) break
                    progress.bytes.addAndGet(n.toLong())
                }
            }
            failure to System.nanoTime()
        }
        val transfer = when (result) {
            is CallResult.Done -> {
                val (failure, endNs) = result.value
                if (failure != null) Transfer.failed(failure) else Transfer.measured(progress.bytes.get(), progress.startNs.get(), endNs, cut = false)
            }
            is CallResult.Failed -> afterFailure(result, progress)
        }
        return transfer to overhead(timings)
    }

    private suspend fun uploadWithOverhead(params: BudgetParams): Pair<Transfer, Long> {
        val network = binding.await(networkWaitMs) ?: return Transfer.failed(Failure.NO_NETWORK) to 0L
        val timings = CallTimings()
        val progress = TransferProgress()
        val size = params.upBytes
        require(size <= MAX_UPLOAD_BYTES) { "upload of $size bytes is over the endpoint's limit" }
        val body = object : RequestBody() {
            override fun contentType() = OCTET
            override fun contentLength() = size.toLong()
            override fun writeTo(sink: BufferedSink) {
                progress.markStart()
                var written = 0
                while (written < size) {
                    val n = minOf(BUFFER_BYTES, size - written)
                    sink.write(payload, written, n)
                    sink.flush()
                    written += n
                    progress.bytes.addAndGet(n.toLong())
                }
            }
        }
        val request = Request.Builder()
            .url(endpoint.upload())
            .post(body)
            .tag(CallTimings::class.java, timings)
            .build()
        val call = clients.forNetwork(network).newCall(request)
        val result = runCall(call, params.upCutMs) { response ->
            Triple(FailureClassifier.ofStatus(response.code), response.header("X-Received-Bytes")?.toLongOrNull(), System.nanoTime())
        }
        val transfer = when (result) {
            is CallResult.Done -> {
                val (failure, received, endNs) = result.value
                val endAt = timings.responseHeadersNs.takeIf { it > 0 } ?: endNs
                if (failure != null) {
                    Transfer.failed(failure)
                } else {
                    Transfer.measured(received ?: progress.bytes.get(), progress.startNs.get(), endAt, cut = false)
                }
            }
            is CallResult.Failed -> afterFailure(result, progress)
        }
        return transfer to overhead(timings)
    }

    /** A cut keeps what moved; a failure before any body byte is a plain failure. */
    private fun afterFailure(result: CallResult.Failed, progress: TransferProgress): Transfer {
        val started = progress.startNs.get() >= 0
        return when {
            result.timedOut && started -> Transfer.measured(progress.bytes.get(), progress.startNs.get(), System.nanoTime(), cut = true)
            result.timedOut -> Transfer.failed(Failure.TIMEOUT)
            else -> {
                val failure = FailureClassifier.of(result.error)
                val bytes = progress.bytes.get()
                if (started && bytes > 0) {
                    Transfer.measured(bytes, progress.startNs.get(), System.nanoTime(), cut = false).copy(failure = failure)
                } else {
                    Transfer.failed(failure)
                }
            }
        }
    }

    /** Wire bytes of the heads; the body bytes are in the transfer. */
    private fun overhead(timings: CallTimings): Long = timings.headBytes()

    private companion object {
        /** The endpoint's `/up` limit (worker/src/upload.ts). */
        const val MAX_UPLOAD_BYTES = 1_048_576
        const val BUFFER_BYTES = 16 * 1024
        val OCTET = "application/octet-stream".toMediaType()
    }
}
