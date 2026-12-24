package com.rzailabs.receptionmonitor.recorder.radio

import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.DisplayOverride
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.Transport
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class RadioReadingBuilderTest {

    private val now = 10_000_000L
    private val connectedLte = DataConnectionSnapshot(DataState.CONNECTED, Rat.LTE, now - 50_000)
    private val inService = ServiceSnapshot(inService = true, dataRat = Rat.LTE, receivedAtMs = now - 60_000)

    private fun build(
        cells: List<CellSnapshot>?,
        listeners: ListenerState = ListenerState(service = inService, data = connectedLte),
        transport: Transport = Transport.CELLULAR,
    ) = RadioReadingBuilder.build(cells?.let { CellSet(it, now - 100) }, listeners, transport, now)

    @Test
    fun lteServingCellGivesItsValuesAndAge() {
        val r = build(listOf(Cells.lte(now - 900), Cells.neighbour(now - 900), Cells.neighbour(now - 900, 301)))!!
        assertEquals(Rat.LTE, r.rat)
        assertTrue(r.inService)
        assertEquals(DataState.CONNECTED, r.dataState)
        assertEquals(Transport.CELLULAR, r.transport)
        assertEquals(-104, r.rsrp)
        assertEquals(-13, r.rsrq)
        assertEquals(-75, r.rssi)
        assertEquals(4, r.sinr)
        assertEquals(9, r.cqi)
        assertEquals(12, r.timingAdvance)
        assertEquals(211, r.pci)
        assertEquals(31042, r.tac)
        assertEquals(1850, r.arfcn)
        assertEquals(3, r.band)
        assertEquals(20000, r.bandwidthKhz)
        assertEquals(123456789L, r.cellId)
        assertEquals(2, r.neighbourCount)
        assertEquals(900, r.cellInfoAgeMs)
        assertNull(r.nrSsRsrp)
        assertNull(r.displayOverride)
    }

    @Test
    fun nsaIsNrWithLteAnchorValuesAndNrLegValues() {
        val listeners = ListenerState(
            service = inService, data = connectedLte,
            display = DisplaySnapshot(DisplayOverride.NR_NSA, now - 1_000),
        )
        val r = build(listOf(Cells.lte(now - 500), Cells.nr(now - 500)), listeners)!!
        assertEquals(Rat.NR, r.rat)
        assertEquals(DisplayOverride.NR_NSA, r.displayOverride)
        assertEquals(-104, r.rsrp)
        assertEquals(211, r.pci)
        assertEquals(-98, r.nrSsRsrp)
        assertEquals(-11, r.nrSsRsrq)
        assertEquals(7, r.nrSsSinr)
        assertEquals("anchor TA, not the NR leg", 12, r.timingAdvance)
        assertEquals(0, r.neighbourCount)
    }

    @Test
    fun nrDisplayOverrideAloneMakesNrAndUsesListenerNrValues() {
        val listeners = ListenerState(
            service = inService, data = connectedLte,
            display = DisplaySnapshot(DisplayOverride.NR_ADVANCED, now),
            signal = SignalSnapshot(nrSsRsrp = -90, nrSsRsrq = -10, nrSsSinr = 12, measuredAtMs = now - 10),
        )
        val r = build(listOf(Cells.lte(now - 500)), listeners)!!
        assertEquals(Rat.NR, r.rat)
        assertEquals(-90, r.nrSsRsrp)
        assertEquals(-104, r.rsrp)
    }

    @Test
    fun lteCaOverrideStaysLte() {
        val listeners = ListenerState(
            service = inService, data = connectedLte,
            display = DisplaySnapshot(DisplayOverride.LTE_CA, now),
            signal = SignalSnapshot(nrSsRsrp = -90, measuredAtMs = now),
        )
        val r = build(listOf(Cells.lte(now - 500)), listeners)!!
        assertEquals(Rat.LTE, r.rat)
        assertEquals(DisplayOverride.LTE_CA, r.displayOverride)
        assertNull("no NR values without an NR leg", r.nrSsRsrp)
    }

    @Test
    fun standaloneNrHasNoLteValues() {
        val listeners = ListenerState(
            service = ServiceSnapshot(true, Rat.NR, receivedAtMs = now),
            data = DataConnectionSnapshot(DataState.CONNECTED, Rat.NR, now),
            signal = SignalSnapshot(lteRsrp = -100, measuredAtMs = now - 100_000),
        )
        val r = build(listOf(Cells.nr(now - 300, CellRole.PRIMARY)), listeners)!!
        assertEquals(Rat.NR, r.rat)
        assertNull(r.rsrp)
        assertNull(r.rsrq)
        assertEquals(-98, r.nrSsRsrp)
        assertEquals(500, r.pci)
        assertEquals(636_666, r.arfcn)
        assertEquals(78, r.band)
        assertEquals(68_000_000_001L, r.cellId)
        assertEquals("NR timing advance", 40, r.timingAdvance)
    }

    @Test
    fun newerListenerSignalWinsOverOlderCell() {
        val listeners = ListenerState(
            service = inService, data = connectedLte,
            signal = SignalSnapshot(lteRsrp = -95, lteRsrq = -9, measuredAtMs = now - 100),
        )
        val r = build(listOf(Cells.lte(now - 4_000)), listeners)!!
        assertEquals(-95, r.rsrp)
        assertEquals(-9, r.rsrq)
        assertNull("whole group from one source", r.rssi)
        assertEquals("identity stays with the cell", 211, r.pci)
        assertEquals(4_000, r.cellInfoAgeMs)
    }

    @Test
    fun olderListenerSignalLosesToFresherCell() {
        val listeners = ListenerState(
            service = inService, data = connectedLte,
            signal = SignalSnapshot(lteRsrp = -95, measuredAtMs = now - 60_000),
        )
        assertEquals(-104, build(listOf(Cells.lte(now - 1_000)), listeners)!!.rsrp)
    }

    @Test
    fun listenerSignalAloneWhenCellsAreMissing() {
        val listeners = ListenerState(
            service = inService, data = connectedLte,
            signal = SignalSnapshot(lteRsrp = -95, lteSinr = 10, measuredAtMs = now),
        )
        val r = build(null, listeners)!!
        assertEquals(Rat.LTE, r.rat)
        assertEquals(-95, r.rsrp)
        assertEquals(10, r.sinr)
        assertNull(r.pci)
        assertNull(r.neighbourCount)
        assertEquals("age of the listener values sent", 0, r.cellInfoAgeMs)
    }

    @Test
    fun outOfServiceIsRatNone() {
        val listeners = ListenerState(
            service = ServiceSnapshot(false, receivedAtMs = now),
            data = DataConnectionSnapshot(DataState.DISCONNECTED, null, now),
        )
        val r = build(listOf(Cells.neighbour(now - 100)), listeners)!!
        assertEquals(Rat.NONE, r.rat)
        assertFalse(r.inService)
        assertEquals(DataState.DISCONNECTED, r.dataState)
        assertNull(r.rsrp)
        assertNull(r.pci)
        assertNull("no cell set out of service", r.neighbourCount)
        assertNull(r.cellInfoAgeMs)
    }

    @Test
    fun dataNotConnectedTakesRatFromServiceThenCell() {
        val disconnected = DataConnectionSnapshot(DataState.DISCONNECTED, Rat.G3, now)
        val viaService = build(listOf(Cells.lte(now)), ListenerState(service = inService, data = disconnected))!!
        assertEquals(Rat.LTE, viaService.rat)
        val noRat = ServiceSnapshot(true, null, receivedAtMs = now)
        val viaCell = build(listOf(Cells.lte(now)), ListenerState(service = noRat, data = disconnected))!!
        assertEquals(Rat.LTE, viaCell.rat)
        val gsm = CellSnapshot(CellRat.GSM, CellRole.PRIMARY, rssi = -80, timestampMs = now)
        val viaGsm = build(listOf(gsm), ListenerState(service = noRat))!!
        assertEquals(Rat.G2, viaGsm.rat)
        assertEquals(-80, viaGsm.rssi)
        assertEquals(DataState.UNKNOWN, viaGsm.dataState)
    }

    @Test
    fun withoutServiceStateAServingCellMeansInService() {
        val r = build(listOf(Cells.lte(now)), ListenerState())!!
        assertTrue(r.inService)
        assertEquals(Rat.LTE, r.rat)
    }

    /** Every row of the Android part of the table in docs/reports/T0027.md, "For the apps". */
    @Test
    fun aReadingExistsOnlyWhenServiceAndTypeAreKnown() {
        fun data(state: DataState, rat: Rat? = null) = DataConnectionSnapshot(state, rat, now)
        fun service(up: Boolean, rat: Rat? = null) = ServiceSnapshot(up, rat, receivedAtMs = now)
        val display = DisplaySnapshot(DisplayOverride.NR_NSA, now)
        val signal = SignalSnapshot(lteRsrp = -95, nrSsRsrp = -90, measuredAtMs = now)

        // Service state says no service: a real dropout, with the real data state.
        for (state in DataState.entries) {
            val r = build(null, ListenerState(service = service(false), data = data(state, Rat.LTE)), Transport.WIFI)!!
            assertEquals(Rat.NONE, r.rat)
            assertFalse(r.inService)
            assertEquals(state, r.dataState)
            assertEquals(Transport.WIFI, r.transport)
        }
        assertFalse("without a data state too", build(null, ListenerState(service = service(false)))!!.inService)

        // In service, type found.
        assertEquals(Rat.G3, build(null, ListenerState(service = service(true, Rat.G3)))!!.rat)
        // In service, no type found: nothing goes out, whatever else is known.
        assertNull(build(null, ListenerState(service = service(true))))
        for (state in DataState.entries) {
            assertNull("$state", build(null, ListenerState(0, signal, service(true), data(state), display)))
        }
        assertNull("a neighbour gives no type", build(listOf(Cells.neighbour(now)), ListenerState(service = service(true))))
        assertNull("nor does an old cell", build(listOf(Cells.lte(now - 30_001)), ListenerState(service = service(true))))
        assertNull(
            "NONE is not a type while in service",
            build(null, ListenerState(service = service(true, Rat.NONE), data = data(DataState.CONNECTED, Rat.NONE))),
        )

        // No service state: only a serving cell or connected data is proof of service.
        for (state in DataState.entries) {
            val r = build(listOf(Cells.lte(now)), ListenerState(data = data(state)))!!
            assertTrue("$state", r.inService)
            assertEquals(Rat.LTE, r.rat)
            assertEquals(state, r.dataState)
        }
        val connected = build(null, ListenerState(data = data(DataState.CONNECTED, Rat.LTE)))!!
        assertTrue(connected.inService)
        assertEquals(Rat.LTE, connected.rat)
        assertNull("connected, no type", build(null, ListenerState(data = data(DataState.CONNECTED), display = display)))
        for (state in DataState.entries - DataState.CONNECTED) {
            for (cells in listOf(null, emptyList(), listOf(Cells.neighbour(now)), listOf(Cells.lte(now - 30_001)))) {
                assertNull("$state, $cells", build(cells, ListenerState(0, signal, null, data(state, Rat.LTE), display)))
            }
        }
        assertNull("signal and display prove nothing", build(null, ListenerState(signal = signal, display = display)))
    }

    @Test
    fun nothingKnownGivesNoReading() {
        assertNull(build(null, ListenerState()))
        assertNull(build(emptyList(), ListenerState()))
        assertNull(build(listOf(Cells.neighbour(now)), ListenerState()))
    }

    @Test
    fun valuesOutsideTheSchemaAreDroppedNotClamped() {
        val junk = Cells.lte(now).copy(
            rsrp = Int.MAX_VALUE, rsrq = -50, rssi = 0, sinr = 300, cqi = 16, timingAdvance = 5000,
            pci = 2000, tac = -1, arfcn = 4_000_000, band = 0, bandwidthKhz = 500_000, cellId = 1L shl 40,
        )
        val r = build(listOf(junk))!!
        listOf(r.rsrp, r.rsrq, r.rssi, r.sinr, r.cqi, r.timingAdvance, r.pci, r.tac, r.arfcn, r.band, r.bandwidthKhz)
            .forEach { assertNull(it) }
        assertNull(r.cellId)
        assertEquals(Rat.LTE, r.rat)
    }

    @Test
    fun cellSetOlderThanTheLimitIsNotUsed() {
        val r = build(listOf(Cells.lte(now - 30_001), Cells.neighbour(now - 30_001)))!!
        assertNull(r.pci)
        assertNull(r.rsrp)
        assertNull(r.cellInfoAgeMs)
        assertNull(r.neighbourCount)
        val edge = build(listOf(Cells.lte(now - 30_000)))!!
        assertEquals(30_000, edge.cellInfoAgeMs)
        val longer = RadioReadingBuilder.build(
            CellSet(listOf(Cells.lte(now - 50_000)), now - 100),
            ListenerState(service = inService, data = connectedLte), Transport.CELLULAR, now,
            RadioSamplerConfig(maxCellSetAgeMs = 60_000),
        )!!
        assertEquals("the limit is a config value", 50_000, longer.cellInfoAgeMs)
    }

    @Test
    fun cellTimestampLaterThanItsArrivalIsOnAnotherClockSoTheArrivalCounts() {
        assertEquals(100, build(listOf(Cells.lte(now + 50)))!!.cellInfoAgeMs)
        val vendorClock = RadioReadingBuilder.build(
            CellSet(listOf(Cells.lte(now + 5_000_000)), now - 40_000),
            ListenerState(service = inService, data = connectedLte), Transport.CELLULAR, now,
        )!!
        assertNull("old set, not fresh", vendorClock.pci)
    }

    @Test
    fun missingCellTimestampUsesTheArrivalForAgeAndLimit() {
        val r = build(listOf(Cells.lte(null)))!!
        assertEquals(100, r.cellInfoAgeMs)
        assertEquals(211, r.pci)
        val old = RadioReadingBuilder.build(
            CellSet(listOf(Cells.lte(null), Cells.neighbour(null)), now - 30_001),
            ListenerState(service = inService, data = connectedLte), Transport.CELLULAR, now,
        )!!
        assertNull("a set without timestamps expires too", old.pci)
        assertNull(old.neighbourCount)
    }

    /** Review W10 blocker, case 1: NSA phone that lists no NR cell, screen off. */
    @Test
    fun staleListenerNrValuesAreNotSentBesideAFreshLteCell() {
        val stale = ListenerState(
            service = inService, data = connectedLte,
            display = DisplaySnapshot(DisplayOverride.NR_NSA, now - 200_000),
            signal = SignalSnapshot(nrSsRsrp = -90, nrSsRsrq = -10, nrSsSinr = 12, measuredAtMs = now - 180_000),
        )
        val r = build(listOf(Cells.lte(now - 500)), stale)!!
        assertEquals(Rat.NR, r.rat)
        assertNull(r.nrSsRsrp)
        assertNull(r.nrSsRsrq)
        assertNull(r.nrSsSinr)
        assertEquals(-104, r.rsrp)
        assertEquals(500, r.cellInfoAgeMs)

        val recent = stale.copy(signal = stale.signal!!.copy(measuredAtMs = now - 6_000))
        val fresh = build(listOf(Cells.lte(now - 500)), recent)!!
        assertEquals(-90, fresh.nrSsRsrp)
        assertEquals("age of the oldest value sent, the NR one", 6_000, fresh.cellInfoAgeMs)
        val edge = build(listOf(Cells.lte(now - 500)), stale.copy(signal = stale.signal!!.copy(measuredAtMs = now - 10_000)))!!
        assertEquals(-90, edge.nrSsRsrp)
        assertNull(build(listOf(Cells.lte(now - 500)), stale.copy(signal = stale.signal!!.copy(measuredAtMs = now - 10_001)))!!.nrSsRsrp)
    }

    /** Review W10 blocker, case 2: empty cell list (location off, modem reset). */
    @Test
    fun staleListenerLteValuesAreNotSentWithoutCells() {
        val stale = ListenerState(
            service = inService, data = connectedLte,
            signal = SignalSnapshot(lteRsrp = -95, lteRsrq = -9, lteSinr = 10, measuredAtMs = now - 60_000),
        )
        val r = build(emptyList(), stale)!!
        assertEquals(Rat.LTE, r.rat)
        assertNull(r.rsrp)
        assertNull(r.rsrq)
        assertNull(r.sinr)
        assertNull(r.cellInfoAgeMs)
        assertNull("empty list: neighbours unknown, not zero", r.neighbourCount)

        val recent = build(emptyList(), stale.copy(signal = stale.signal!!.copy(measuredAtMs = now - 2_000)))!!
        assertEquals(-95, recent.rsrp)
        assertEquals(2_000, recent.cellInfoAgeMs)
        val looser = RadioReadingBuilder.build(
            CellSet(emptyList(), now - 100), stale, Transport.CELLULAR, now, RadioSamplerConfig(maxSignalAgeMs = 60_000),
        )!!
        assertEquals("the limit is a config value", -95, looser.rsrp)
    }

    @Test
    fun outOfServiceSendsNoCellOrSignalValuesEvenWhenFresh() {
        val listeners = ListenerState(
            service = ServiceSnapshot(false, receivedAtMs = now),
            data = DataConnectionSnapshot(DataState.DISCONNECTED, null, now),
            display = DisplaySnapshot(DisplayOverride.NONE, now),
            signal = SignalSnapshot(lteRsrp = -120, nrSsRsrp = -130, legacyRssi = -100, measuredAtMs = now),
        )
        val r = build(listOf(Cells.lte(now - 200), Cells.nr(now - 200), Cells.neighbour(now - 200)), listeners)!!
        assertEquals(Rat.NONE, r.rat)
        assertFalse(r.inService)
        assertEquals(DisplayOverride.NONE, r.displayOverride)
        listOf(r.rsrp, r.rsrq, r.rssi, r.sinr, r.cqi, r.timingAdvance, r.nrSsRsrp, r.nrSsRsrq, r.nrSsSinr,
            r.pci, r.tac, r.arfcn, r.band, r.bandwidthKhz, r.neighbourCount, r.cellInfoAgeMs).forEach { assertNull(it) }
        assertNull(r.cellId)
    }

    @Test
    fun ageIsTheOldestOfTheCellsUsed() {
        val listeners = ListenerState(service = inService, data = connectedLte)
        val r = build(listOf(Cells.lte(now - 500), Cells.nr(now - 2_500)), listeners)!!
        assertEquals(Rat.NR, r.rat)
        assertEquals(-98, r.nrSsRsrp)
        assertEquals(2_500, r.cellInfoAgeMs)
    }

    @Test
    fun staleLegacyRssiFromTheListenerIsNotSent() {
        val gsm = CellSnapshot(CellRat.GSM, CellRole.PRIMARY, timestampMs = now - 200)
        val noRat = ServiceSnapshot(true, null, receivedAtMs = now)
        val stale = ListenerState(service = noRat, signal = SignalSnapshot(legacyRssi = -70, measuredAtMs = now - 20_000))
        assertNull(build(listOf(gsm), stale)!!.rssi)
        val fresh = stale.copy(signal = stale.signal!!.copy(measuredAtMs = now - 1_000))
        val r = build(listOf(gsm), fresh)!!
        assertEquals(-70, r.rssi)
        assertEquals(1_000, r.cellInfoAgeMs)
    }

    @Test
    fun bandwidthFallsBackToServiceStateForTheServingCell() {
        val service = inService.copy(primaryBandwidthKhz = 15_000)
        val r = build(listOf(Cells.lte(now).copy(bandwidthKhz = null)), ListenerState(service = service, data = connectedLte))!!
        assertEquals(15_000, r.bandwidthKhz)
        val none = build(null, ListenerState(service = service, data = connectedLte))!!
        assertNull("no serving cell, no bandwidth", none.bandwidthKhz)
    }

    @Test
    fun neighbourCountIsCapped() {
        val many = List(300) { Cells.neighbour(now, it) } + Cells.lte(now)
        assertEquals(255, build(many)!!.neighbourCount)
    }

    /**
     * Android 10: "out of service" is the voice registration only. Connected mobile data
     * shows that there is service; nothing else does.
     */
    @Test
    fun aVoiceOnlyLossIsServiceOnlyWithConnectedMobileData() {
        val voiceLost = ServiceSnapshot(inService = false, voiceOnly = true, receivedAtMs = now)
        val wholeLost = voiceLost.copy(voiceOnly = false)
        val cellSets = listOf(null, emptyList(), listOf(Cells.lte(now)), listOf(Cells.neighbour(now)))
        for (state in DataState.entries) {
            for (rat in listOf(null) + Rat.entries) {
                for (cells in cellSets) {
                    for (transport in Transport.entries) {
                        val case = "$state $rat $cells $transport"
                        val data = DataConnectionSnapshot(state, rat, now)
                        val r = build(cells, ListenerState(service = voiceLost, data = data), transport)!!
                        // No rat: unknown, or IWLAN, which is data over Wi-Fi.
                        val served = state == DataState.CONNECTED && rat != null && rat != Rat.NONE
                        assertEquals(case, served, r.inService)
                        assertEquals(case, if (served) rat else Rat.NONE, r.rat)
                        assertEquals(case, state, r.dataState)
                        assertEquals(case, transport, r.transport)
                        val whole = build(cells, ListenerState(service = wholeLost, data = data), transport)!!
                        assertFalse("$case, voice and data reported", whole.inService)
                    }
                }
            }
        }
        // No data state at all: only the voice loss is known, and it stands.
        for (cells in cellSets) assertFalse("$cells", build(cells, ListenerState(service = voiceLost))!!.inService)
        // In service the reading is a full one, with the values of the cell.
        val r = build(listOf(Cells.lte(now)), ListenerState(service = voiceLost, data = connectedLte))!!
        assertEquals(Rat.LTE, r.rat)
        assertEquals(211, r.pci)
        // Voice in service: the flag changes nothing.
        val voiceUp = inService.copy(voiceOnly = true)
        assertEquals(build(null), build(null, ListenerState(service = voiceUp, data = connectedLte)))
    }

    @Test
    fun vendorListingTwoPrimariesPrefersLteOrNr() {
        val gsm = CellSnapshot(CellRat.GSM, CellRole.PRIMARY, rssi = -80, timestampMs = now)
        val r = build(listOf(gsm, Cells.lte(now)))!!
        assertEquals(211, r.pci)
    }
}
