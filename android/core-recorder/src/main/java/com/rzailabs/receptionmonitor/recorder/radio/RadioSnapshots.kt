package com.rzailabs.receptionmonitor.recorder.radio

import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.DisplayOverride
import com.rzailabs.receptionmonitor.model.Rat

/*
 * Platform-free values the telephony layer hands to the radio sampler. The Android
 * adapter ([AndroidTelephonyPort]) builds them from TelephonyManager, NetMonster Core and
 * the TelephonyCallback listeners; tests build them by hand. Every time is on the
 * monotonic clock (SystemClock.elapsedRealtime), in milliseconds. Values are raw: the
 * sampler checks them against the schema bounds before they reach a sample.
 */

/** Radio technology of one cell as the cell list reports it. */
enum class CellRat { GSM, CDMA, WCDMA, TDSCDMA, LTE, NR }

/**
 * A cell's part in the connection. [PRIMARY] is the serving cell, [SECONDARY] a carrier
 * aggregation cell or the NR leg of a 5G NSA connection, [NEIGHBOUR] any other cell.
 */
enum class CellRole { PRIMARY, SECONDARY, NEIGHBOUR }

/** One cell from requestCellInfoUpdate, after NetMonster's validation. */
data class CellSnapshot(
    val rat: CellRat,
    val role: CellRole,
    /** LTE ECI or NR NCI. */
    val cellId: Long? = null,
    val pci: Int? = null,
    val tac: Int? = null,
    /** EARFCN for LTE, NR-ARFCN for NR. */
    val arfcn: Int? = null,
    val band: Int? = null,
    val bandwidthKhz: Int? = null,
    val rsrp: Int? = null,
    val rsrq: Int? = null,
    val rssi: Int? = null,
    /** LTE SINR in whole dB, as NetMonster gives it (same rule as [LteSinrUnit]). */
    val sinr: Int? = null,
    val cqi: Int? = null,
    val timingAdvance: Int? = null,
    val ssRsrp: Int? = null,
    val ssRsrq: Int? = null,
    val ssSinr: Int? = null,
    /** When the modem measured the cell. Null when the platform gave none. */
    val timestampMs: Long? = null,
)

/** One answer to a cell info request, as received. */
data class CellSet(
    val cells: List<CellSnapshot>,
    val receivedAtMs: Long,
)

/** Result of one cell info request. */
sealed interface CellResult {
    data class Cells(val cells: List<CellSnapshot>) : CellResult
    data class Failed(val reason: String) : CellResult
}

/** Signal values from the SignalStrengths listener. */
data class SignalSnapshot(
    val lteRsrp: Int? = null,
    val lteRsrq: Int? = null,
    val lteRssi: Int? = null,
    /** In whole dB after [LteSinrUnit]. */
    val lteSinr: Int? = null,
    val lteCqi: Int? = null,
    val lteTimingAdvance: Int? = null,
    val nrSsRsrp: Int? = null,
    val nrSsRsrq: Int? = null,
    val nrSsSinr: Int? = null,
    /** RSSI of a GSM connection, the only value the schema has for it (WCDMA is not read). */
    val legacyRssi: Int? = null,
    /** When the modem measured it (Android 11 and up), else when it was received. */
    val measuredAtMs: Long,
) {
    val hasLte: Boolean get() = lteRsrp != null || lteRsrq != null || lteRssi != null || lteSinr != null
    val hasNr: Boolean get() = nrSsRsrp != null || nrSsRsrq != null || nrSsSinr != null
}

/** Service state from the ServiceState listener. */
data class ServiceSnapshot(
    val inService: Boolean,
    /** Radio technology of the packet data registration, when the platform tells it. */
    val dataRat: Rat? = null,
    /** Bandwidth of the primary serving carrier, from ServiceState.getCellBandwidths. */
    val primaryBandwidthKhz: Int? = null,
    val receivedAtMs: Long,
    /**
     * [inService] is the voice registration only: below Android 11 the platform gives no
     * packet data registration. False then does not say that there is no data service.
     */
    val voiceOnly: Boolean = false,
)

/** Data connection state from the DataConnectionState listener. */
data class DataConnectionSnapshot(
    val state: DataState,
    /** Network type of the data connection, mapped; null when unknown. */
    val rat: Rat? = null,
    val receivedAtMs: Long,
)

/** Display info from the DisplayInfo listener (the 4G+, 5G and 5G+ icon state). */
data class DisplaySnapshot(
    val override: DisplayOverride,
    val receivedAtMs: Long,
)

/**
 * The newest value of each listener for one registration. [generation] ties the values
 * to the data SIM they were registered for; see [ListenerStateHolder].
 */
data class ListenerState(
    val generation: Int = 0,
    val signal: SignalSnapshot? = null,
    val service: ServiceSnapshot? = null,
    val data: DataConnectionSnapshot? = null,
    val display: DisplaySnapshot? = null,
)

/** Raw network identity of the data SIM, before cleaning. */
data class NetworkIdentityRaw(
    /** MCC and MNC of the registered network, empty or null when not registered. */
    val operatorNumeric: String? = null,
    val operatorName: String? = null,
    val simOperator: String? = null,
    val roaming: Boolean? = null,
    /** SIM slots in the ready state. Null when the platform gave no answer. */
    val readySimCount: Int? = null,
)

/** Receiver of listener events. Called on the listener executor's thread. */
interface TelephonyEventSink {
    fun onSignal(signal: SignalSnapshot)
    fun onService(service: ServiceSnapshot)
    fun onDataConnection(data: DataConnectionSnapshot)
    fun onDisplay(display: DisplaySnapshot)
}
