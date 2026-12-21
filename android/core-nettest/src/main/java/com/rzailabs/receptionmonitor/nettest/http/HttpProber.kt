package com.rzailabs.receptionmonitor.nettest.http

import com.rzailabs.receptionmonitor.model.ProbeReading
import com.rzailabs.receptionmonitor.nettest.net.NetworkBinding
import okhttp3.Request

/** A finished probe and the bytes it cost, for the Budget Manager. */
data class ProbeOutcome(val reading: ProbeReading, val wireBytes: Long)

/** Runs one latency probe. */
fun interface Prober {
    suspend fun probe(timeoutMs: Long): ProbeOutcome
}

/**
 * The latency probe (plan section 3): an HTTPS GET of `/ping` on the bound network,
 * timed from request to response on a kept-alive connection. After a reconnect,
 * `connect_ms` holds the handshake time and `conn_reused` is false.
 *
 * The time limit covers everything, waiting for the network included. No network
 * within the limit is `no_network`. A 2xx answer is a success; 429 and 5xx are
 * `endpoint`; any other status is `http`.
 */
class HttpProber(
    private val binding: NetworkBinding,
    private val clients: HttpClients,
    private val endpoint: Endpoint,
) : Prober {

    override suspend fun probe(timeoutMs: Long): ProbeOutcome {
        val startNs = System.nanoTime()
        val network = binding.await(timeoutMs) ?: return failed(Failure.NO_NETWORK, null)
        val remainingMs = timeoutMs - (System.nanoTime() - startNs) / 1_000_000
        if (remainingMs <= 0) return failed(Failure.TIMEOUT, null)

        val timings = CallTimings()
        val request = Request.Builder()
            .url(endpoint.ping())
            .header("Cache-Control", "no-cache")
            .tag(CallTimings::class.java, timings)
            .build()
        val call = clients.forNetwork(network).newCall(request)
        val result = runCall(call, remainingMs) { response ->
            Answer(response.code, response.header("X-Colo"), response.header("X-Asn-Group"))
        }
        return when (result) {
            is CallResult.Failed -> {
                val failure = if (result.timedOut) Failure.TIMEOUT else FailureClassifier.of(result.error)
                failed(failure, timings)
            }
            is CallResult.Done -> {
                val answer = result.value
                val statusFailure = FailureClassifier.ofStatus(answer.code)
                val latency = timings.latencyMs()
                when {
                    statusFailure != null -> failed(statusFailure, timings)
                    latency == null -> failed(Failure.OTHER, timings)
                    else -> ProbeOutcome(
                        ProbeReading(
                            probeOk = true,
                            latencyMs = latency,
                            connReused = !timings.newConnection,
                            connectMs = timings.connectMs(),
                            colo = ProbeHeaders.colo(answer.colo),
                            asnGroup = ProbeHeaders.asnGroup(answer.asnGroup),
                        ),
                        wireBytes(timings),
                    )
                }
            }
        }
    }

    private data class Answer(val code: Int, val colo: String?, val asnGroup: String?)

    private fun failed(failure: Failure, timings: CallTimings?): ProbeOutcome {
        val connected = timings?.connectionAcquired == true
        return ProbeOutcome(
            ProbeReading(
                probeOk = false,
                probeErr = failure.asProbeErr(),
                connReused = if (connected) !timings.newConnection else null,
                connectMs = timings?.connectMs(),
            ),
            wireBytes(timings),
        )
    }

    /** Heads only: a probe has no body. */
    private fun wireBytes(timings: CallTimings?): Long = timings?.headBytes() ?: 0
}

/** Checks the probe's response headers against the sample schema. */
object ProbeHeaders {
    /** `network_group` in schema/v1/common.schema.json; a test keeps the two equal. */
    val NETWORK_GROUPS: Set<String> = setOf("partner_hot", "cellcom", "pelephone", "jawwal", "ooredoo_ps", "other")

    private val COLO = Regex("^[A-Z]{3}$")

    /** The Worker sends `unknown` when it has no site code; the sample then omits colo. */
    fun colo(value: String?): String? = value?.takeIf { COLO.matches(it) }

    fun asnGroup(value: String?): String? = value?.takeIf { it in NETWORK_GROUPS }
}
