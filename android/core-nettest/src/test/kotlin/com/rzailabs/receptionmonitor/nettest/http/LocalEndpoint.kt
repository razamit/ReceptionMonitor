package com.rzailabs.receptionmonitor.nettest.http

import com.rzailabs.receptionmonitor.nettest.net.BoundNetwork
import com.rzailabs.receptionmonitor.nettest.net.NetworkBinding
import com.sun.net.httpserver.HttpExchange
import com.sun.net.httpserver.HttpServer
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.net.UnknownHostException
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicInteger
import javax.net.SocketFactory

/**
 * A stand-in for the Worker on 127.0.0.1, built on the JDK's HTTP server, whose
 * answers each test can change to inject faults: slow or missing answers, error
 * statuses, bodies that stall half way.
 */
class LocalEndpoint : AutoCloseable {
    enum class Mode { OK, SLOW_HEADERS, STALL_BODY, STATUS }

    @Volatile var mode = Mode.OK
    @Volatile var status = 503
    @Volatile var colo = "TLV"
    @Volatile var asnGroup = "cellcom"
    @Volatile var slowMs = 4_000L
    val uploadsReceived = AtomicInteger()

    /** Upload: read the whole body, then never answer (ticket 0011's failure case). */
    @Volatile var swallowUpload = false

    /** Download: send this many body bytes instead of the requested size; -1 is endless. */
    @Volatile var downBodyBytes: Long? = null

    /** Download: chunked (no Content-Length) instead of a fixed length. */
    @Volatile var downChunked = false

    private val server = HttpServer.create(InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0).apply {
        executor = Executors.newCachedThreadPool()
        createContext("/ping") { ex -> ping(ex) }
        createContext("/down-1m.bin") { ex -> download(ex, 1_048_576) }
        createContext("/down-4m.bin") { ex -> download(ex, 4_194_304) }
        createContext("/up") { ex -> upload(ex) }
        start()
    }

    val port: Int get() = server.address.port

    /** Base URL with a host name, so lookups go through the binding's resolver. */
    val baseUrl: String get() = "http://$HOST:$port"

    private fun ping(ex: HttpExchange) {
        try {
            handlePing(ex)
        } finally {
            ex.close()
        }
    }

    private fun handlePing(ex: HttpExchange) {
        when (mode) {
            Mode.SLOW_HEADERS -> Thread.sleep(slowMs)
            Mode.STATUS -> {
                ex.sendResponseHeaders(status, -1)
                return
            }
            else -> Unit
        }
        ex.responseHeaders.add("X-Colo", colo)
        ex.responseHeaders.add("X-Asn-Group", asnGroup)
        ex.sendResponseHeaders(204, -1)
    }

    private fun download(ex: HttpExchange, size: Int) {
        try {
            handleDownload(ex, size)
        } finally {
            ex.close()
        }
    }

    private fun handleDownload(ex: HttpExchange, size: Int) {
        when (mode) {
            Mode.SLOW_HEADERS -> Thread.sleep(slowMs)
            Mode.STATUS -> {
                ex.sendResponseHeaders(status, -1)
                return
            }
            else -> Unit
        }
        val body = downBodyBytes ?: size.toLong()
        val total = if (body < 0) Long.MAX_VALUE else body
        ex.sendResponseHeaders(200, if (downChunked || body < 0) 0 else body)
        val chunk = ByteArray(64 * 1024) { it.toByte() }
        var sent = 0L
        try {
            while (sent < total) {
                val n = minOf(chunk.size.toLong(), total - sent).toInt()
                ex.responseBody.write(chunk, 0, n)
                ex.responseBody.flush()
                sent += n
                if (mode == Mode.STALL_BODY && sent >= 128 * 1024) Thread.sleep(slowMs)
            }
        } catch (e: java.io.IOException) {
            // The client cut the test.
        }
    }

    private fun upload(ex: HttpExchange) {
        try {
            handleUpload(ex)
        } finally {
            ex.close()
        }
    }

    private fun handleUpload(ex: HttpExchange) {
        if (mode == Mode.SLOW_HEADERS) Thread.sleep(slowMs)
        var received = 0L
        val buf = ByteArray(64 * 1024)
        try {
            while (true) {
                val n = ex.requestBody.read(buf)
                if (n < 0) break
                received += n
                if (mode == Mode.STALL_BODY && received >= 64 * 1024) Thread.sleep(slowMs)
            }
        } catch (e: java.io.IOException) {
            return
        }
        uploadsReceived.incrementAndGet()
        if (swallowUpload) {
            Thread.sleep(slowMs)
            return
        }
        if (mode == Mode.STATUS) {
            ex.sendResponseHeaders(status, -1)
            return
        }
        ex.responseHeaders.add("X-Received-Bytes", received.toString())
        ex.sendResponseHeaders(204, -1)
    }

    override fun close() {
        server.stop(0)
        (server.executor as java.util.concurrent.ExecutorService).shutdownNow()
    }

    companion object {
        const val HOST = "probe.test"
    }
}

/** A socket factory that counts the sockets it makes. */
class CountingSocketFactory : SocketFactory() {
    val created = AtomicInteger()
    private val inner = getDefault()
    override fun createSocket(): Socket = inner.createSocket().also { created.incrementAndGet() }
    override fun createSocket(host: String?, port: Int) = inner.createSocket(host, port).also { created.incrementAndGet() }
    override fun createSocket(host: String?, port: Int, localHost: InetAddress?, localPort: Int) =
        inner.createSocket(host, port, localHost, localPort).also { created.incrementAndGet() }
    override fun createSocket(host: InetAddress?, port: Int) = inner.createSocket(host, port).also { created.incrementAndGet() }
    override fun createSocket(address: InetAddress?, port: Int, localAddress: InetAddress?, localPort: Int) =
        inner.createSocket(address, port, localAddress, localPort).also { created.incrementAndGet() }
}

/** A network whose resolver knows only [LocalEndpoint.HOST], or nothing when [dnsFails]. */
class LoopbackNetwork(var dnsFails: Boolean = false, override val roaming: Boolean? = false) : BoundNetwork {
    /** A lookup that blocks like a dead resolver; neither cancel nor interrupts end it. */
    @Volatile var lookupDelayMs = 0L
    override val key: Any = Any()
    val sockets = CountingSocketFactory()
    val lookups = AtomicInteger()
    override val socketFactory: SocketFactory get() = sockets
    override fun lookup(host: String): List<InetAddress> {
        lookups.incrementAndGet()
        if (lookupDelayMs > 0) {
            val until = System.nanoTime() + lookupDelayMs * 1_000_000
            while (System.nanoTime() < until) {
                try {
                    Thread.sleep(10)
                } catch (e: InterruptedException) {
                    // A native lookup ignores interrupts too.
                }
            }
        }
        if (dnsFails || host != LocalEndpoint.HOST) throw UnknownHostException(host)
        return listOf(InetAddress.getLoopbackAddress())
    }
}

class StaticBinding(@Volatile var network: BoundNetwork?) : NetworkBinding {
    override fun acquire() = Unit
    override fun release() = Unit
    override fun current(): BoundNetwork? = network
    override suspend fun await(timeoutMs: Long): BoundNetwork? = network
}
