package com.rzailabs.receptionmonitor.nettest.http

import com.rzailabs.receptionmonitor.model.ProbeErr
import com.rzailabs.receptionmonitor.model.TestErr
import java.net.ConnectException
import java.net.NoRouteToHostException
import java.net.PortUnreachableException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import javax.net.ssl.SSLException

/** Why a test failed, before it is written as `probe_err` or `test_err`. */
enum class Failure {
    TIMEOUT, NO_NETWORK, DNS, CONNECT, TLS, HTTP, ENDPOINT, OTHER;

    fun asProbeErr(): ProbeErr = when (this) {
        TIMEOUT -> ProbeErr.TIMEOUT
        NO_NETWORK -> ProbeErr.NO_NETWORK
        DNS -> ProbeErr.DNS
        CONNECT -> ProbeErr.CONNECT
        TLS -> ProbeErr.TLS
        HTTP -> ProbeErr.HTTP
        ENDPOINT -> ProbeErr.ENDPOINT
        OTHER -> ProbeErr.OTHER
    }

    fun asTestErr(): TestErr = when (this) {
        TIMEOUT -> TestErr.TIMEOUT
        NO_NETWORK -> TestErr.NO_NETWORK
        DNS -> TestErr.DNS
        CONNECT -> TestErr.CONNECT
        TLS -> TestErr.TLS
        HTTP -> TestErr.HTTP
        ENDPOINT -> TestErr.ENDPOINT
        OTHER -> TestErr.OTHER
    }

    /** Endpoint trouble is never a network failure (plan section 3). */
    val isNetworkFailure: Boolean get() = this != ENDPOINT && this != HTTP
}

/** Maps exceptions and status codes to [Failure]. */
object FailureClassifier {

    /** A thrown error. A timeout set by our own timer is classified by the caller. */
    fun of(error: Throwable): Failure = when (error) {
        is UnknownHostException -> Failure.DNS
        is SSLException -> Failure.TLS
        is ConnectException, is NoRouteToHostException, is PortUnreachableException -> Failure.CONNECT
        is SocketTimeoutException -> Failure.TIMEOUT
        else -> Failure.OTHER
    }

    /**
     * A response status: null for 2xx. 429 and 5xx are the endpoint's trouble
     * (rate limit, Cloudflare error 1027, a Worker failure). Anything else, such as a
     * redirect from a captive portal, is `http`.
     */
    fun ofStatus(code: Int): Failure? = when (code) {
        in 200..299 -> null
        429, in 500..599 -> Failure.ENDPOINT
        else -> Failure.HTTP
    }
}
