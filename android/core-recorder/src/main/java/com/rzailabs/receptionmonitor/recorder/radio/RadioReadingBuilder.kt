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
 * A null result means the radio was not read at this tick. It is never the same as no
 * service (ticket 0027; the rules are in docs/reports/T0027.md, "For the apps").
 *
 * - Service: the service state listener. Out of service comes from there only. Without a
 *   service state, a serving cell or a connected data state proves service; with neither
 *   there is no reading. On Android 10 the listener's "out of service" is about voice
 *   only ([ServiceSnapshot.voiceOnly]): a connected data connection of a mobile network
 *   type then counts as in service. A serving cell does not, since a phone limited to
 *   emergency calls may list one. Data over Wi-Fi (IWLAN) has no mobile network type.
 * - In service with no known network type there is no reading either. So rat is NONE
 *   exactly when the reading is out of service.
 * - Out of service the reading has no cell values and no signal values: only the
 *   states (rat NONE, data state, transport, display override).
 * - rat in service: the network type of a connected data connection, then the packet
 *   data registration of the service state, then the serving cell's technology, then the
 *   network type of a data connection that is not connected. LTE with an NR leg (5G NSA) is NR; see the note at [build].
 * - Cell values come from the serving (primary) cell of the data SIM's cell list. The
 *   NR values come from an NR primary cell (SA) or the NR secondary cell (NSA).
 * - Age limits ([RadioSamplerConfig]): a cell set older than maxCellSetAgeMs and
 *   signal listener values older than maxSignalAgeMs are not used. A cell's time is its
 *   own timestamp; without one, or with one later than the set's arrival (a vendor
 *   clock other than the monotonic one), the arrival time of the set stands in.
 * - Signal values come per group (LTE, NR) from one source, whichever was measured
 *   later: the serving cell entry or the signal strength listener. With the screen off
 *   Android slows signal reports, while a cell info request makes the modem measure.
 * - cell_info_age_ms is the age of the oldest measurement behind the radio values in
 *   the reading: the serving cell (its identity is always sent with it), the NR cell
 *   and the listener values, whichever of them were used. So a fresh LTE cell never
 *   hides an older NR value from the listener.
 * - Every value outside the schema bounds is dropped ([RadioBounds]).
 */
object RadioReadingBuilder {

    /** The reading of this tick, or null when the radio counts as not read. */
    fun build(
        cells: CellSet?,
        listeners: ListenerState,
        transport: Transport,
        nowMs: Long,
        limits: RadioSamplerConfig = RadioSamplerConfig(),
    ): RadioReading? {
        val usable = cells?.takeIf { ageMs(setStamp(it), nowMs) <= limits.maxCellSetAgeMs }
        val service = listeners.service
        val data = listeners.data
        val anyPrimary = usable?.let { pickPrimary(it.cells) }
        val provenService = anyPrimary != null || data?.state == DataState.CONNECTED
        if (service == null && !provenService) return null
        val mobileData = data?.state == DataState.CONNECTED && data.rat != null && data.rat != Rat.NONE
        val inService = service == null || service.inService || (service.voiceOnly && mobileData)

        // Out of service nothing measured is sent; the cell set may be from before a tunnel.
        val inUse = usable?.takeIf { inService }
        val list = inUse?.cells.orEmpty()
        val primary = anyPrimary?.takeIf { inService }
        val nrCell = primary?.takeIf { it.rat == CellRat.NR }
            ?: list.firstOrNull { it.rat == CellRat.NR && it.role == CellRole.SECONDARY }
        val signal = listeners.signal?.takeIf { inService && ageMs(it.measuredAtMs, nowMs) <= limits.maxSignalAgeMs }

        val foundRat = data?.rat?.takeIf { data.state == DataState.CONNECTED }
            ?: service?.dataRat
            ?: primary?.rat?.toRat()
            ?: data?.rat
        val baseRat = when {
            !inService -> Rat.NONE
            foundRat == null || foundRat == Rat.NONE -> return null
            else -> foundRat
        }
        // 5G NSA: Android reports LTE; the NR leg shows as an NR secondary cell or as the
        // NR display override. The sample says NR, as iOS does for NR NSA, so "5G
        // including NSA" (plan section 2, statistics) reads the same on both platforms.
        // display_override keeps NSA apart from SA on Android.
        val nrUp = nrCell != null || listeners.display?.override in NR_OVERRIDES
        val rat = if (baseRat == Rat.LTE && nrUp) Rat.NR else baseRat

        val primaryStamp = if (primary != null && inUse != null) stampOf(primary, inUse) else null
        val nrStamp = if (nrCell != null && inUse != null) stampOf(nrCell, inUse) else null
        val lteContext = primary?.rat == CellRat.LTE || (primary == null && baseRat == Rat.LTE)
        val lte = if (lteContext) lteGroup(primary?.takeIf { it.rat == CellRat.LTE }, primaryStamp, signal) else null
        val nr = if (rat == Rat.NR) nrGroup(nrCell, nrStamp, signal) else null
        val legacy = if (primary != null && primary.rat !in MODERN) {
            choose(
                sourced(primary.rssi?.let { Group(rssi = it) }, primaryStamp),
                sourced(signal?.legacyRssi?.let { Group(rssi = it) }, signal?.measuredAtMs),
            )
        } else {
            null
        }

        val oldest = listOfNotNull(primaryStamp, lte?.stampMs, nr?.stampMs, legacy?.stampMs).minOrNull()
        val timingAdvance = if (primary?.rat == CellRat.NR) primary.timingAdvance else lte?.group?.timingAdvance
        return RadioReading(
            rat = rat,
            inService = inService,
            dataState = data?.state ?: DataState.UNKNOWN,
            transport = transport,
            displayOverride = listeners.display?.override,
            rsrp = lte?.group?.rsrp.within(RadioBounds.RSRP),
            rsrq = lte?.group?.rsrq.within(RadioBounds.RSRQ),
            rssi = (lte?.group?.rssi ?: legacy?.group?.rssi).within(RadioBounds.RSSI),
            sinr = lte?.group?.sinr.within(RadioBounds.SINR),
            cqi = lte?.group?.cqi.within(RadioBounds.CQI),
            timingAdvance = timingAdvance.within(RadioBounds.TIMING_ADVANCE),
            nrSsRsrp = nr?.group?.rsrp.within(RadioBounds.RSRP),
            nrSsRsrq = nr?.group?.rsrq.within(RadioBounds.RSRQ),
            nrSsSinr = nr?.group?.sinr.within(RadioBounds.SINR),
            pci = primary?.pci.within(RadioBounds.PCI),
            tac = primary?.tac.within(RadioBounds.TAC),
            arfcn = primary?.arfcn.within(RadioBounds.ARFCN),
            band = primary?.band.within(RadioBounds.BAND),
            bandwidthKhz = (primary?.bandwidthKhz ?: service?.primaryBandwidthKhz?.takeIf { primary != null })
                .within(RadioBounds.BANDWIDTH_KHZ),
            // An empty list (location off, vendor gaps) says nothing about neighbours.
            neighbourCount = list.takeIf { it.isNotEmpty() }
                ?.count { it.role == CellRole.NEIGHBOUR }
                ?.coerceAtMost(RadioBounds.NEIGHBOUR_COUNT.last),
            cellInfoAgeMs = oldest?.let { ageMs(it, nowMs) }.within(RadioBounds.CELL_INFO_AGE_MS)?.toInt(),
            cellId = primary?.cellId.within(RadioBounds.CELL_ID),
        )
    }

    private val MODERN = setOf(CellRat.LTE, CellRat.NR)
    private val NR_OVERRIDES = setOf(DisplayOverride.NR_NSA, DisplayOverride.NR_ADVANCED)

    private fun ageMs(stampMs: Long, nowMs: Long): Long = (nowMs - stampMs).coerceAtLeast(0)

    /**
     * When a cell was measured: its own timestamp, unless it is missing or later than the
     * set's arrival (then it is on another clock); in both cases the arrival time.
     */
    private fun stampOf(cell: CellSnapshot, set: CellSet): Long =
        cell.timestampMs?.takeIf { it <= set.receivedAtMs } ?: set.receivedAtMs

    /** Time of a cell set: its serving cell's, else its newest cell's, else its arrival. */
    private fun setStamp(set: CellSet): Long {
        val primary = pickPrimary(set.cells)
        return primary?.let { stampOf(it, set) } ?: set.cells.maxOfOrNull { stampOf(it, set) } ?: set.receivedAtMs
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

    /** A group of values and when they were measured. */
    private data class Sourced(val group: Group, val stampMs: Long)

    private fun sourced(group: Group?, stampMs: Long?): Sourced? =
        if (group != null && stampMs != null) Sourced(group, stampMs) else null

    private fun lteGroup(cell: CellSnapshot?, cellStamp: Long?, signal: SignalSnapshot?): Sourced? = choose(
        sourced(cell?.let { Group(it.rsrp, it.rsrq, it.rssi, it.sinr, it.cqi, it.timingAdvance) }, cellStamp),
        sourced(
            signal?.takeIf { it.hasLte }?.let {
                Group(it.lteRsrp, it.lteRsrq, it.lteRssi, it.lteSinr, it.lteCqi, it.lteTimingAdvance)
            },
            signal?.measuredAtMs,
        ),
    )

    private fun nrGroup(cell: CellSnapshot?, cellStamp: Long?, signal: SignalSnapshot?): Sourced? = choose(
        sourced(cell?.let { Group(rsrp = it.ssRsrp, rsrq = it.ssRsrq, sinr = it.ssSinr) }, cellStamp),
        sourced(
            signal?.takeIf { it.hasNr }?.let { Group(rsrp = it.nrSsRsrp, rsrq = it.nrSsRsrq, sinr = it.nrSsSinr) },
            signal?.measuredAtMs,
        ),
    )

    /** The later measured non-empty group; the cell wins a tie. */
    private fun choose(cell: Sourced?, signal: Sourced?): Sourced? {
        val c = cell?.takeUnless { it.group.isEmpty }
        val s = signal?.takeUnless { it.group.isEmpty }
        return when {
            c == null -> s
            s == null -> c
            s.stampMs > c.stampMs -> s
            else -> c
        }
    }
}
