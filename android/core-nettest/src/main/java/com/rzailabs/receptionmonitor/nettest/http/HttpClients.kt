package com.rzailabs.receptionmonitor.nettest.http

import com.rzailabs.receptionmonitor.nettest.net.BoundNetwork
import java.util.concurrent.TimeUnit
import okhttp3.ConnectionPool
import okhttp3.Dns
import okhttp3.EventListener
import okhttp3.OkHttpClient

/**
 * One OkHttp client per network. All tests on the same network share its connection
 * pool, so a probe reuses the kept-alive connection when the endpoint and the path
 * allow it. When the bound network changes, the old pool is emptied and a new client
 * starts with no connections, so the next probe reports `conn_reused = false`.
 *
 * Measurement settings: no silent retries, no redirects, and each call reports its own
 * timings through the [CallTimings] tagged on the request.
 */
class HttpClients(private val base: OkHttpClient = defaultBase()) {
    private var key: Any? = null
    private var client: OkHttpClient? = null

    @Synchronized
    fun forNetwork(network: BoundNetwork): OkHttpClient {
        client?.let { if (key == network.key) return it }
        client?.connectionPool?.evictAll()
        val next = base.newBuilder()
            .socketFactory(network.socketFactory)
            .dns(Dns { host -> network.lookup(host) })
            .connectionPool(ConnectionPool(1, 5, TimeUnit.MINUTES))
            .build()
        key = network.key
        client = next
        return next
    }

    /** Closes the kept-alive connections. The next call builds a new client. */
    @Synchronized
    fun close() {
        client?.connectionPool?.evictAll()
        client = null
        key = null
    }

    companion object {
        fun defaultBase(): OkHttpClient = OkHttpClient.Builder()
            .retryOnConnectionFailure(false)
            .followRedirects(false)
            .followSslRedirects(false)
            // Our own timers end each test; these only stop a call that hangs past them.
            .connectTimeout(20, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .writeTimeout(20, TimeUnit.SECONDS)
            .eventListenerFactory { call -> call.request().tag(CallTimings::class.java) ?: EventListener.NONE }
            .build()
    }
}
