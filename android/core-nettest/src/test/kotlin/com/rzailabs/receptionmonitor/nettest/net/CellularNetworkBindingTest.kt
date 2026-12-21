package com.rzailabs.receptionmonitor.nettest.net

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.shadows.ShadowNetwork
import org.robolectric.shadows.ShadowNetworkCapabilities

@RunWith(RobolectricTestRunner::class)
class CellularNetworkBindingTest {
    private val context: Context = ApplicationProvider.getApplicationContext()
    private val cm = context.getSystemService(ConnectivityManager::class.java)

    private fun caps(roaming: Boolean): NetworkCapabilities {
        val c = ShadowNetworkCapabilities.newInstance()
        shadowOf(c).addTransportType(NetworkCapabilities.TRANSPORT_CELLULAR)
        shadowOf(c).addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
        if (!roaming) shadowOf(c).addCapability(NetworkCapabilities.NET_CAPABILITY_NOT_ROAMING)
        return c
    }

    @Test
    fun acquireRequestsANetworkAndReleaseLetsItGo() {
        val binding = CellularNetworkBinding(context)
        binding.acquire()
        binding.acquire()
        assertEquals(1, shadowOf(cm).networkCallbacks.size)
        binding.release()
        binding.release()
        assertEquals(0, shadowOf(cm).networkCallbacks.size)
    }

    @Test
    fun theCallbackTracksTheNetworkAndItsRoamingState() = runBlocking {
        val binding = CellularNetworkBinding(context)
        binding.acquire()
        assertNull(binding.current())
        assertNull(binding.await(50))
        val callback = shadowOf(cm).networkCallbacks.single()
        val net = ShadowNetwork.newInstance(101)
        callback.onAvailable(net)
        callback.onCapabilitiesChanged(net, caps(roaming = false))
        assertEquals(false, binding.current()!!.roaming)
        assertEquals(net, binding.await(50)!!.key)
        callback.onCapabilitiesChanged(net, caps(roaming = true))
        assertTrue(binding.current()!!.roaming!!)
        // Losing another network changes nothing; losing ours clears it.
        callback.onLost(ShadowNetwork.newInstance(102))
        assertEquals(net, binding.current()!!.key)
        callback.onLost(net)
        assertNull(binding.current())
        binding.release()
    }
}
