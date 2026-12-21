package com.rzailabs.receptionmonitor.recorder.radio

import android.annotation.SuppressLint
import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Build
import android.telephony.CellInfo
import android.telephony.SubscriptionManager
import android.telephony.TelephonyManager
import com.rzailabs.receptionmonitor.model.Transport
import com.rzailabs.receptionmonitor.recorder.clock.RecorderClock
import cz.mroczis.netmonster.core.telephony.mapper.CellInfoMapper
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit

/**
 * [TelephonyPort] on a real phone. Uses only calls that need no READ_PHONE_STATE (plan
 * section 3): the data SIM from SubscriptionManager.getDefaultDataSubscriptionId, a
 * TelephonyManager bound to that SIM, cell info from requestCellInfoUpdate on that SIM
 * with NetMonster Core's validating mapper, the SIM count from
 * getSimState per slot, and the default network from ConnectivityManager
 * (ACCESS_NETWORK_STATE, a normal permission).
 *
 * Listener callbacks run on one background thread of this port, in order. Call
 * [close] when the port is no longer needed.
 */
class AndroidTelephonyPort(
    context: Context,
    private val clock: RecorderClock,
) : TelephonyPort, AutoCloseable {

    private val appContext = context.applicationContext
    private val telephony = appContext.getSystemService(TelephonyManager::class.java)
    private val connectivity = appContext.getSystemService(ConnectivityManager::class.java)
    // One thread, so callbacks keep their order; it ends after a minute without work.
    private val listenerThread = ThreadPoolExecutor(1, 1, 60, TimeUnit.SECONDS, LinkedBlockingQueue()) { r ->
        Thread(r, "radio-listeners").apply { isDaemon = true }
    }.apply { allowCoreThreadTimeOut(true) }

    override fun dataSubscriptionId(): Int {
        val id = SubscriptionManager.getDefaultDataSubscriptionId()
        return if (id == SubscriptionManager.INVALID_SUBSCRIPTION_ID) TelephonyPort.DEFAULT_SUBSCRIPTION else id
    }

    override fun networkIdentity(subId: Int): NetworkIdentityRaw {
        val tm = forSub(subId) ?: return NetworkIdentityRaw()
        return NetworkIdentityRaw(
            operatorNumeric = attempt { tm.networkOperator },
            operatorName = attempt { tm.networkOperatorName },
            simOperator = attempt { tm.simOperator },
            roaming = attempt { tm.isNetworkRoaming },
            readySimCount = attempt { readySims() },
        )
    }

    /**
     * requestCellInfoUpdate on the data SIM's manager, mapped by NetMonster's CellInfoMapper.
     * Not NetMonster's own getAllCellInfo: its error path calls the platform's default
     * onError, which first answers with an empty cell list, so a modem error would look
     * like a fresh "no cells" answer and wipe the last good cell set.
     */
    @SuppressLint("MissingPermission") // The recorder service starts only with fine location.
    override fun requestCellInfo(subId: Int, onResult: (CellResult) -> Unit) {
        val tm = forSub(subId) ?: return onResult(CellResult.Failed("NO_TELEPHONY"))
        val mapper = CellInfoMapper(subId)
        tm.requestCellInfoUpdate(Runnable::run, object : TelephonyManager.CellInfoCallback() {
            override fun onCellInfo(cellInfo: MutableList<CellInfo>) {
                val cells = try {
                    CellResult.Cells(NetMonsterCellMapper.map(mapper.map(cellInfo)))
                } catch (e: RuntimeException) {
                    CellResult.Failed("MAPPING_${e.javaClass.simpleName}")
                }
                onResult(cells)
            }

            override fun onError(errorCode: Int, detail: Throwable?) = onResult(
                CellResult.Failed(
                    when (errorCode) {
                        ERROR_TIMEOUT -> "TIMEOUT"
                        ERROR_MODEM_ERROR -> "MODEM_ERROR"
                        else -> "ERROR_$errorCode"
                    },
                ),
            )
        })
    }

    override fun listen(subId: Int, sink: TelephonyEventSink): AutoCloseable {
        val tm = forSub(subId) ?: return AutoCloseable {}
        return try {
            TelephonyListenerRegistration.register(tm, listenerThread, clock, sink)
        } catch (_: SecurityException) {
            AutoCloseable {}
        } catch (_: IllegalStateException) {
            AutoCloseable {}
        }
    }

    @SuppressLint("MissingPermission") // ACCESS_NETWORK_STATE is in the manifest.
    override fun defaultTransport(): Transport {
        val cm = connectivity ?: return Transport.NONE
        val caps = attempt { cm.activeNetwork?.let(cm::getNetworkCapabilities) } ?: return Transport.NONE
        return when {
            caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> Transport.CELLULAR
            caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> Transport.WIFI
            else -> Transport.OTHER
        }
    }

    override fun close() {
        listenerThread.shutdown()
    }

    private fun forSub(subId: Int): TelephonyManager? =
        attempt { if (subId == TelephonyPort.DEFAULT_SUBSCRIPTION) telephony else telephony?.createForSubscriptionId(subId) }

    private fun readySims(): Int {
        val tm = telephony ?: return 0
        @Suppress("DEPRECATION")
        val slots = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) tm.activeModemCount else tm.phoneCount
        return (0 until slots).count { tm.getSimState(it) == TelephonyManager.SIM_STATE_READY }
    }

    private inline fun <T> attempt(block: () -> T): T? = try {
        block()
    } catch (_: RuntimeException) {
        null
    }
}
