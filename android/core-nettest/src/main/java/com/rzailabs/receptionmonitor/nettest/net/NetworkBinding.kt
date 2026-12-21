package com.rzailabs.receptionmonitor.nettest.net

import java.net.InetAddress
import javax.net.SocketFactory

/**
 * A network the tests can send on. Sockets made by [socketFactory] and names looked up
 * with [lookup] go over this network only, whatever the phone's default network is.
 */
interface BoundNetwork {
    /** Identifies the network; a new value means new connections (no reuse). */
    val key: Any
    val socketFactory: SocketFactory

    /** True when the network says it is roaming, null when unknown. */
    val roaming: Boolean?

    fun lookup(host: String): List<InetAddress>
}

/**
 * Holds the network the tests run on for the length of one recording. On Android this
 * is the cellular network ([CellularNetworkBinding]); JVM tests use [DefaultNetworkBinding].
 */
interface NetworkBinding {
    /** Starts asking for the network. Called once when the tests start. */
    fun acquire()

    /** Stops asking and lets the network go. Safe to call more than once. */
    fun release()

    /** The network now, or null when there is none. */
    fun current(): BoundNetwork?

    /** Waits up to [timeoutMs] for a network. Returns null when none came. */
    suspend fun await(timeoutMs: Long): BoundNetwork?
}

/** The machine's default network. For JVM tests and local runs against `wrangler dev`. */
class DefaultNetworkBinding : NetworkBinding {
    private object Default : BoundNetwork {
        override val key: Any = "default"
        override val socketFactory: SocketFactory = SocketFactory.getDefault()
        override val roaming: Boolean? = null
        override fun lookup(host: String): List<InetAddress> = InetAddress.getAllByName(host).toList()
    }

    override fun acquire() = Unit
    override fun release() = Unit
    override fun current(): BoundNetwork = Default
    override suspend fun await(timeoutMs: Long): BoundNetwork = Default
}
