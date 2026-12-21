package com.rzailabs.receptionmonitor.nettest.net

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import java.net.InetAddress
import java.util.concurrent.atomic.AtomicBoolean
import javax.net.SocketFactory
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Keeps the cellular network up for the tests, even while the phone uses Wi-Fi
 * (plan section 3). [acquire] files a `requestNetwork` for TRANSPORT_CELLULAR with
 * INTERNET; Android then keeps mobile data up next to Wi-Fi until [release]. Sockets
 * come from [Network.getSocketFactory] and names resolve with [Network.getAllByName],
 * so test traffic never takes the default route.
 *
 * With mobile data off in the phone's settings the request is never met; every test
 * then records `no_network`. Not verified on a phone: behaviour with a VPN app on, and
 * how fast the network comes up after Wi-Fi joins.
 */
class CellularNetworkBinding(context: Context) : NetworkBinding {
    private val cm = context.applicationContext.getSystemService(ConnectivityManager::class.java)
    private val state = MutableStateFlow<BoundNetwork?>(null)
    private val requested = AtomicBoolean(false)

    private class Cellular(val network: Network, override val roaming: Boolean?) : BoundNetwork {
        override val key: Any get() = network
        override val socketFactory: SocketFactory get() = network.socketFactory
        override fun lookup(host: String): List<InetAddress> = network.getAllByName(host).toList()
    }

    private val callback = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(network: Network) {
            // onCapabilitiesChanged follows at once with the roaming state.
            if ((state.value as? Cellular)?.network != network) state.value = Cellular(network, null)
        }

        override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) {
            val roaming = !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_ROAMING)
            state.value = Cellular(network, roaming)
        }

        override fun onLinkPropertiesChanged(network: Network, lp: LinkProperties) = Unit

        override fun onLost(network: Network) {
            state.update { if ((it as? Cellular)?.network == network) null else it }
        }
    }

    override fun acquire() {
        if (!requested.compareAndSet(false, true)) return
        val request = NetworkRequest.Builder()
            .addTransportType(NetworkCapabilities.TRANSPORT_CELLULAR)
            .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            .build()
        try {
            cm.requestNetwork(request, callback)
        } catch (e: RuntimeException) {
            // SecurityException without CHANGE_NETWORK_STATE, or the per-app request
            // limit. The tests then record no_network; the recording goes on.
            requested.set(false)
        }
    }

    override fun release() {
        if (!requested.compareAndSet(true, false)) return
        try {
            cm.unregisterNetworkCallback(callback)
        } catch (e: IllegalArgumentException) {
            // Already unregistered.
        }
        state.value = null
    }

    override fun current(): BoundNetwork? = state.value

    override suspend fun await(timeoutMs: Long): BoundNetwork? =
        state.value ?: withTimeoutOrNull(timeoutMs) { state.filterNotNull().first() }
}
