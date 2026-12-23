package com.rzailabs.receptionmonitor.recorder.radio

import android.os.Build
import android.telephony.AccessNetworkConstants
import android.telephony.CellInfo
import android.telephony.CellSignalStrengthGsm
import android.telephony.CellSignalStrengthLte
import android.telephony.CellSignalStrengthNr
import android.telephony.NetworkRegistrationInfo
import android.telephony.ServiceState
import android.telephony.SignalStrength
import android.telephony.TelephonyDisplayInfo
import android.telephony.TelephonyManager
import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.DisplayOverride
import com.rzailabs.receptionmonitor.model.Rat

/**
 * Maps platform telephony objects and constants to the sampler's snapshots. Values the
 * platform marks unavailable (CellInfo.UNAVAILABLE) become null; range checks against
 * the schema happen later, in [RadioReadingBuilder].
 */
object PlatformTelephonyMapper {

    /** TelephonyManager.NETWORK_TYPE_* to the schema's rat; null for unknown and IWLAN. */
    @Suppress("DEPRECATION") // CDMA and EVDO types: still reported by old modems.
    fun rat(networkType: Int): Rat? = when (networkType) {
        TelephonyManager.NETWORK_TYPE_GPRS, TelephonyManager.NETWORK_TYPE_EDGE,
        TelephonyManager.NETWORK_TYPE_CDMA, TelephonyManager.NETWORK_TYPE_1xRTT,
        TelephonyManager.NETWORK_TYPE_IDEN, TelephonyManager.NETWORK_TYPE_GSM -> Rat.G2
        TelephonyManager.NETWORK_TYPE_UMTS, TelephonyManager.NETWORK_TYPE_EVDO_0,
        TelephonyManager.NETWORK_TYPE_EVDO_A, TelephonyManager.NETWORK_TYPE_EVDO_B,
        TelephonyManager.NETWORK_TYPE_HSDPA, TelephonyManager.NETWORK_TYPE_HSUPA,
        TelephonyManager.NETWORK_TYPE_HSPA, TelephonyManager.NETWORK_TYPE_EHRPD,
        TelephonyManager.NETWORK_TYPE_HSPAP, TelephonyManager.NETWORK_TYPE_TD_SCDMA -> Rat.G3
        TelephonyManager.NETWORK_TYPE_LTE, NETWORK_TYPE_LTE_CA -> Rat.LTE
        TelephonyManager.NETWORK_TYPE_NR -> Rat.NR
        else -> null
    }

    /** TelephonyManager.DATA_* to the schema's data_state. */
    fun dataState(state: Int): DataState = when (state) {
        TelephonyManager.DATA_CONNECTED -> DataState.CONNECTED
        TelephonyManager.DATA_CONNECTING -> DataState.CONNECTING
        TelephonyManager.DATA_DISCONNECTED, DATA_DISCONNECTING -> DataState.DISCONNECTED
        TelephonyManager.DATA_SUSPENDED -> DataState.SUSPENDED
        // A handover between transports keeps the connection.
        DATA_HANDOVER_IN_PROGRESS -> DataState.CONNECTED
        else -> DataState.UNKNOWN
    }

    /**
     * TelephonyDisplayInfo override types. NR_NSA_MMWAVE is deprecated in favour of
     * NR_ADVANCED and the schema has no value of its own for it.
     */
    fun displayOverride(overrideType: Int): DisplayOverride? = when (overrideType) {
        TelephonyDisplayInfo.OVERRIDE_NETWORK_TYPE_NONE -> DisplayOverride.NONE
        TelephonyDisplayInfo.OVERRIDE_NETWORK_TYPE_LTE_CA -> DisplayOverride.LTE_CA
        TelephonyDisplayInfo.OVERRIDE_NETWORK_TYPE_LTE_ADVANCED_PRO -> DisplayOverride.LTE_ADVANCED_PRO
        TelephonyDisplayInfo.OVERRIDE_NETWORK_TYPE_NR_NSA -> DisplayOverride.NR_NSA
        @Suppress("DEPRECATION")
        TelephonyDisplayInfo.OVERRIDE_NETWORK_TYPE_NR_NSA_MMWAVE,
        TelephonyDisplayInfo.OVERRIDE_NETWORK_TYPE_NR_ADVANCED -> DisplayOverride.NR_ADVANCED
        else -> null
    }

    fun display(info: TelephonyDisplayInfo, nowMs: Long): DisplaySnapshot? =
        displayOverride(info.overrideNetworkType)?.let { DisplaySnapshot(it, nowMs) }

    /**
     * In service when the voice registration is in service or the packet data
     * registration on the mobile network is registered (a data-only phone). Android 10
     * tells apps only the voice registration, so there the answer is marked voice only.
     */
    @Suppress("DEPRECATION") // isRegistered: its replacement is not on minSdk 29.
    fun service(state: ServiceState, nowMs: Long): ServiceSnapshot {
        val ps = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            state.networkRegistrationInfoList.firstOrNull {
                it.domain and NetworkRegistrationInfo.DOMAIN_PS != 0 &&
                    it.transportType == AccessNetworkConstants.TRANSPORT_TYPE_WWAN
            }
        } else {
            null
        }
        val psRegistered = ps?.isRegistered == true
        return ServiceSnapshot(
            inService = state.state == ServiceState.STATE_IN_SERVICE || psRegistered,
            dataRat = ps?.takeIf { psRegistered }?.let { rat(it.accessNetworkTechnology) },
            primaryBandwidthKhz = state.cellBandwidths.firstOrNull()?.takeIf { it > 0 },
            receivedAtMs = nowMs,
            voiceOnly = Build.VERSION.SDK_INT < Build.VERSION_CODES.R,
        )
    }

    fun signal(strength: SignalStrength, nowMs: Long): SignalSnapshot {
        val parts = strength.cellSignalStrengths
        val lte = parts.filterIsInstance<CellSignalStrengthLte>().firstOrNull()
        val nr = parts.filterIsInstance<CellSignalStrengthNr>().firstOrNull()
        val gsm = parts.filterIsInstance<CellSignalStrengthGsm>().firstOrNull()
        val measured = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            strength.timestampMillis.takeIf { it > 0 && it <= nowMs }
        } else {
            null
        }
        return SignalSnapshot(
            lteRsrp = lte?.rsrp?.available(),
            lteRsrq = lte?.rsrq?.available(),
            lteRssi = lte?.rssi?.available(),
            lteSinr = lte?.rssnr?.available()?.let(LteSinrUnit::toDb),
            lteCqi = lte?.cqi?.available(),
            lteTimingAdvance = lte?.timingAdvance?.available(),
            nrSsRsrp = nr?.ssRsrp?.available(),
            nrSsRsrq = nr?.ssRsrq?.available(),
            nrSsSinr = nr?.ssSinr?.available(),
            legacyRssi = gsm?.let {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) it.rssi.available() else it.dbm.available()
            },
            measuredAtMs = measured ?: nowMs,
        )
    }

    private fun Int.available(): Int? = takeIf { it != CellInfo.UNAVAILABLE }

    // Hidden or newer constants, by value, so the mapping does not depend on the SDK level.
    private const val NETWORK_TYPE_LTE_CA = 19
    private const val DATA_DISCONNECTING = 4
    private const val DATA_HANDOVER_IN_PROGRESS = 5
}
