package com.rzailabs.receptionmonitor.recorder.radio

import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.DisplayOverride
import com.rzailabs.receptionmonitor.model.RadioReading
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.Transport
import com.rzailabs.receptionmonitor.recorder.radio.RadioBounds.within

/**
 * Turns the newest cell set and listener values into the tick's [RadioReading]. Pure:
 * no platform calls, no clock reads, so every rule below has a plain unit test.
 *
 * - Service: the service state listener; without one, a serving cell or a connected
 *   data state counts as in service. With none of the three the tick has no radio
 *   reading at all (null), rather than an invented "no service".
 * - rat: NONE out of service. Else the network type of a connected data connection,
 *   then the packet data registration of the service state, then the serving cell's
 *   technology. LTE with an NR leg (5G NSA) is NR; see the note at [build].
 * - Cell values come from the serving (primary) cell of the data SIM's cell list. The
 *   NR values come from an NR primary cell (SA) or the NR secondary cell (NSA).
 *   cell_info_age_ms is the age of that cell's own timestamp. A cell set older than the
 *   schema allows (1 hour) is not used.
 * - Signal values come per group (LTE, NR) from one source, whichever was measured
 *   later: the serving cell entry or the signal strength listener. With the screen off
 *   Android slows signal reports, while a cell info request makes the modem measure.
 * - Every value outside the schema bounds is dropped ([RadioBounds]).
 */
object RadioReadingBuilder {

    fun build(cells: CellSet?, listeners: ListenerState, transport: Transport, nowMs: Long): RadioReading? {
        val usable = cells?.takeIf { set -> ageOf(set, nowMs)?.let { it in RadioBounds.CELL_INFO_AGE_MS } ?: true }
        val list = usable?.cells.orEmpty()
        val primary = pickPrimary(list)
        val nrCell = primary?.takeIf { it.rat == CellRat.NR }
            ?: list.firstOrNull { it.rat == CellRat.NR && it.role == CellRole.SECONDARY }

        val service = listeners.service
        val data = listeners.data
        if (service == null && data == null && primary == null) return null
        val inService = service?.inService ?: (primary != null || data?.state == DataState.CONNECTED)

        val baseRat = when {
            !inService -> Rat.NONE
            else -> data?.rat?.takeIf { data.state == DataState.CONNECTED }
                ?: service?.dataRat
                ?: primary?.rat?.toRat()
                ?: data?.rat
                ?: Rat.NONE
        }
        // 5G NSA: Android reports LTE; the NR leg shows as an NR secondary cell or as the
        // NR display override. The sample says NR, as iOS does for NR NSA, so "5G
        // including NSA" (plan section 2, statistics) reads the same on both platforms.
        // display_override keeps NSA apart from SA on Android.
        val nrUp = nrCell != null || listeners.display?.override in NR_OVERRIDES
        val rat = if (baseRat == Rat.LTE && nrUp) Rat.NR else baseRat

        val signal = listeners.signal
        val lteContext = primary?.rat == CellRat.LTE || (primary == null && baseRat == Rat.LTE)
        val lte = if (lteContext) lteGroup(primary?.takeIf { it.rat == CellRat.LTE }, signal) else null
        val nrContext = rat == Rat.NR
        val nr = if (nrContext) nrGroup(nrCell, signal) else null
        val legacyRssi = if (primary != null && primary.rat !in MODERN) {
            newer(primary.rssi, primary.timestampMs, signal?.legacyRssi, signal?.measuredAtMs)
        } else {
            null
        }

        val ageMs = primary?.timestampMs?.let { (nowMs - it).coerceAtLeast(0) }
        val timingAdvance = if (primary?.rat == CellRat.NR) primary.timingAdvance else lte?.timingAdvance
        return RadioReading(
            rat = rat,
            inService = inService,
            dataState = data?.state ?: DataState.UNKNOWN,
            transport = transport,
            displayOverride = listeners.display?.override,
            rsrp = lte?.rsrp.within(RadioBounds.RSRP),
            rsrq = lte?.rsrq.within(RadioBounds.RSRQ),
            rssi = (lte?.rssi ?: legacyRssi).within(RadioBounds.RSSI),
            sinr = lte?.sinr.within(RadioBounds.SINR),
            cqi = lte?.cqi.within(RadioBounds.CQI),
            timingAdvance = timingAdvance.within(RadioBounds.TIMING_ADVANCE),
            nrSsRsrp = nr?.rsrp.within(RadioBounds.RSRP),
            nrSsRsrq = nr?.rsrq.within(RadioBounds.RSRQ),
            nrSsSinr = nr?.sinr.within(RadioBounds.SINR),
            pci = primary?.pci.within(RadioBounds.PCI),
            tac = primary?.tac.within(RadioBounds.TAC),
            arfcn = primary?.arfcn.within(RadioBounds.ARFCN),
            band = primary?.band.within(RadioBounds.BAND),
            bandwidthKhz = (primary?.bandwidthKhz ?: service?.primaryBandwidthKhz?.takeIf { primary != null })
                .within(RadioBounds.BANDWIDTH_KHZ),
            neighbourCount = usable?.let { set -> set.cells.count { it.role == CellRole.NEIGHBOUR } }
                ?.coerceAtMost(RadioBounds.NEIGHBOUR_COUNT.last),
            cellInfoAgeMs = ageMs.within(RadioBounds.CELL_INFO_AGE_MS)?.toInt(),
            cellId = primary?.cellId.within(RadioBounds.CELL_ID),
        )
    }

    private val MODERN = setOf(CellRat.LTE, CellRat.NR)
    private val NR_OVERRIDES = setOf(DisplayOverride.NR_NSA, DisplayOverride.NR_ADVANCED)

    /** Age of a cell set: its serving cell's timestamp, else its newest cell's. */
    private fun ageOf(set: CellSet, nowMs: Long): Long? {
        val stamp = pickPrimary(set.cells)?.timestampMs ?: set.cells.mapNotNull { it.timestampMs }.maxOrNull()
        return stamp?.let { (nowMs - it).coerceAtLeast(0) }
    }

    /** The serving cell; LTE or NR first when a vendor lists more than one. */
    private fun pickPrimary(cells: List<CellSnapshot>): CellSnapshot? {
        val primaries = cells.filter { it.role == CellRole.PRIMARY }
        return primaries.firstOrNull { it.rat in MODERN } ?: primaries.firstOrNull()
    }

    private fun CellRat.toRat(): Rat = when (this) {
        CellRat.GSM, CellRat.CDMA -> Rat.G2
        CellRat.WCDMA, CellRat.TDSCDMA -> Rat.G3
        CellRat.LTE -> Rat.LTE
        CellRat.NR -> Rat.NR
    }

    private data class Group(
        val rsrp: Int? = null,
        val rsrq: Int? = null,
        val rssi: Int? = null,
        val sinr: Int? = null,
        val cqi: Int? = null,
        val timingAdvance: Int? = null,
    ) {
        val isEmpty: Boolean get() = rsrp == null && rsrq == null && rssi == null && sinr == null
    }

    private fun lteGroup(cell: CellSnapshot?, signal: SignalSnapshot?): Group? {
        val fromCell = cell?.let { Group(it.rsrp, it.rsrq, it.rssi, it.sinr, it.cqi, it.timingAdvance) }
        val fromSignal = signal?.takeIf { it.hasLte }?.let {
            Group(it.lteRsrp, it.lteRsrq, it.lteRssi, it.lteSinr, it.lteCqi, it.lteTimingAdvance)
        }
        return choose(fromCell, cell?.timestampMs, fromSignal, signal?.measuredAtMs)
    }

    private fun nrGroup(cell: CellSnapshot?, signal: SignalSnapshot?): Group? {
        val fromCell = cell?.let { Group(rsrp = it.ssRsrp, rsrq = it.ssRsrq, sinr = it.ssSinr) }
        val fromSignal = signal?.takeIf { it.hasNr }?.let {
            Group(rsrp = it.nrSsRsrp, rsrq = it.nrSsRsrq, sinr = it.nrSsSinr)
        }
        return choose(fromCell, cell?.timestampMs, fromSignal, signal?.measuredAtMs)
    }

    /** The later measured non-empty group; the cell wins a tie or a missing time. */
    private fun choose(cell: Group?, cellMs: Long?, signal: Group?, signalMs: Long?): Group? {
        val c = cell?.takeUnless { it.isEmpty }
        val s = signal?.takeUnless { it.isEmpty }
        return when {
            c == null -> s
            s == null -> c
            cellMs != null && signalMs != null && signalMs > cellMs -> s
            else -> c
        }
    }

    private fun newer(cellValue: Int?, cellMs: Long?, signalValue: Int?, signalMs: Long?): Int? = when {
        cellValue == null -> signalValue
        signalValue == null -> cellValue
        cellMs != null && signalMs != null && signalMs > cellMs -> signalValue
        else -> cellValue
    }
}
