package com.rzailabs.receptionmonitor.nettest.http

import java.net.InetSocketAddress
import java.net.Proxy
import okhttp3.Call
import okhttp3.Connection
import okhttp3.EventListener
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.Response

/**
 * The moments of one call, on [System.nanoTime]. OkHttp reports
 * `responseHeadersStart` once the headers have been read, so
 * [responseHeadersNs] minus [requestHeadersNs] is the request to response time
 * on the connection, without the TCP and TLS handshake.
 */
class CallTimings : EventListener() {
    @Volatile var connectStartNs = -1L
        private set
    @Volatile var connectEndNs = -1L
        private set
    @Volatile var requestHeadersNs = -1L
        private set
    @Volatile var requestBodyStartNs = -1L
        private set
    @Volatile var responseHeadersNs = -1L
        private set

    @Volatile private var requestHeadBytes = 0L
    @Volatile private var responseHeadBytes = 0L

    /** True when this call opened its own connection, false when it reused one. */
    @Volatile var newConnection = false
        private set

    /** True once the call holds a connection, new or reused. */
    @Volatile var connectionAcquired = false
        private set

    override fun connectStart(call: Call, inetSocketAddress: InetSocketAddress, proxy: Proxy) {
        newConnection = true
        connectStartNs = System.nanoTime()
        connectEndNs = -1L
    }

    override fun connectEnd(call: Call, inetSocketAddress: InetSocketAddress, proxy: Proxy, protocol: Protocol?) {
        connectEndNs = System.nanoTime()
    }

    override fun connectionAcquired(call: Call, connection: Connection) {
        connectionAcquired = true
    }

    override fun requestHeadersStart(call: Call) {
        requestHeadersNs = System.nanoTime()
    }

    override fun requestHeadersEnd(call: Call, request: Request) {
        // Request line plus headers as HTTP/1.1 would write them. On HTTP/2 the
        // compressed head is smaller, so this is an upper bound there.
        val target = request.url.encodedPath.length + (request.url.encodedQuery?.let { it.length + 1 } ?: 0)
        requestHeadBytes = request.method.length + 1 + target + " HTTP/1.1\r\n".length +
            request.headers.byteCount() + 2
    }

    override fun requestBodyStart(call: Call) {
        requestBodyStartNs = System.nanoTime()
    }

    override fun responseHeadersStart(call: Call) {
        responseHeadersNs = System.nanoTime()
    }

    override fun responseHeadersEnd(call: Call, response: Response) {
        if (responseHeadersNs < 0) responseHeadersNs = System.nanoTime()
        responseHeadBytes = "HTTP/1.1 ".length + 3 + 1 + response.message.length + 2 +
            response.headers.byteCount() + 2
    }

    /** Wire bytes of both heads that crossed so far. Bodies are counted by the caller. */
    fun headBytes(): Long = requestHeadBytes + responseHeadBytes

    /** TCP and TLS handshake time when this call made a new connection. */
    fun connectMs(): Double? =
        if (newConnection && connectStartNs >= 0 && connectEndNs >= connectStartNs) nsToMs(connectEndNs - connectStartNs) else null

    /** Request headers sent to response headers read. */
    fun latencyMs(): Double? =
        if (requestHeadersNs >= 0 && responseHeadersNs >= requestHeadersNs) nsToMs(responseHeadersNs - requestHeadersNs) else null

    companion object {
        fun nsToMs(ns: Long): Double = Math.round(ns / 100_000.0) / 10.0
    }
}
