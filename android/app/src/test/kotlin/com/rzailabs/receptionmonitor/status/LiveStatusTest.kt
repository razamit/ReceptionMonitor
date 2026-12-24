package com.rzailabs.receptionmonitor.status

import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.model.DisplayOverride
import com.rzailabs.receptionmonitor.model.NetworkIdentity
import com.rzailabs.receptionmonitor.model.ProbeErr
import com.rzailabs.receptionmonitor.model.ProbeReading
import com.rzailabs.receptionmonitor.model.RadioReading
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.ThroughputReading
import com.rzailabs.receptionmonitor.model.TickReadings
import com.rzailabs.receptionmonitor.model.Transport
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.session.GpsState
import com.rzailabs.receptionmonitor.recorder.session.RecorderStatus
import com.rzailabs.receptionmonitor.ui.CorridorCheck
import com.rzailabs.receptionmonitor.ui.RecorderViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class LiveStatusTest {

    @Before fun setUp() = Dispatchers.setMain(UnconfinedTestDispatcher())
    @After fun tearDown() = Dispatchers.resetMain()

    private val fix = RawFix(32.79, 34.99, accuracyM = 6f, elapsedMs = 0, wallMs = 0)

    private val radio = RadioReading(
        rat = Rat.NR, inService = true, dataState = DataState.CONNECTED, transport = Transport.CELLULAR,
        displayOverride = DisplayOverride.NR_NSA, rsrp = -95, rsrq = -11, sinr = 8,
        nrSsRsrp = -101, nrSsRsrq = -12, nrSsSinr = 3, pci = 211, band = 3, arfcn = 1650, cellId = 123456789L,
        cellInfoAgeMs = 1200,
    )

    private fun tick(id: String, runningS: Long, readings: TickReadings?) = RecorderStatus.Recording(
        recordingId = id, startedWallMs = 0, runningS = runningS, tickCount = (runningS / 5).toInt(), freshFixTicks = 1,
        lastFix = fix, lastFixAgeS = 1, gps = GpsState.FIX, readings = readings,
    )

    @Test
    fun mapsRadioNetworkAndDeviceValues() {
        val v = LiveValuesMapper.map(
            TickReadings(
                radio = radio,
                network = NetworkIdentity("42502", "Cellcom", "42502", roaming = false, multiSim = false),
                device = DeviceReading(batteryPct = 64, charging = true),
            ),
            probe = null, throughput = null, runningS = 10,
        )
        assertEquals("Cellcom", v.operatorName)
        assertEquals("42502", v.operatorMccmnc)
        assertEquals("NR", v.rat)
        assertEquals("NR_NSA", v.displayOverride)
        assertEquals("connected", v.dataState)
        assertEquals("cellular", v.transport)
        assertEquals(-95, v.rsrp)
        assertEquals(-101, v.nrRsrp)
        assertEquals(3, v.nrSinr)
        assertEquals(123456789L, v.cellId)
        assertEquals(3, v.band)
        assertEquals(64, v.batteryPct)
        assertNull(v.latency)
    }

    /** A row with null shows a dash, "no service" shows No. */
    @Test
    fun notReadIsShownApartFromNoService() {
        fun live(radio: RadioReading?) = LiveValuesMapper.map(TickReadings(radio = radio), null, null, 10)
        val unread = live(null)
        assertNull(unread.inService)
        assertNull(unread.rat)
        assertNull(unread.dataState)
        assertNull(unread.transport)
        val out = live(RadioReading(Rat.NONE, false, DataState.DISCONNECTED, Transport.NONE))
        assertEquals(false, out.inService)
        assertEquals("NONE", out.rat)
        assertEquals("disconnected", out.dataState)
        assertEquals("none", out.transport)
    }

    @Test
    fun corridorStates() {
        assertEquals(CorridorState.NO_GEOMETRY, RecorderViewModel.corridorState(fix, null))
        assertEquals(CorridorState.NO_FIX, RecorderViewModel.corridorState(null) { true })
        assertEquals(CorridorState.IN, RecorderViewModel.corridorState(fix) { true })
        assertEquals(CorridorState.OUT, RecorderViewModel.corridorState(fix) { false })
    }

    @Test
    fun lastTestsStayUntilTheNextAndResetWithANewRecording() = runTest {
        val status = MutableStateFlow<RecorderStatus>(RecorderStatus.Idle())
        val vm = RecorderViewModel(status, CorridorCheck { it.accuracyM!! < 10 })
        val job = launch(UnconfinedTestDispatcher(testScheduler)) { vm.uiState.collect {} }

        status.value = tick("a", 5, TickReadings(radio = radio, probe = ProbeReading(probeOk = true, latencyMs = 48.6, colo = "TLV")))
        var live = vm.uiState.value.live!!
        assertEquals(49L, live.latency!!.latencyMs)
        assertEquals(0L, live.latency!!.ageS)
        assertEquals(CorridorState.IN, vm.uiState.value.corridor)

        status.value = tick("a", 15, TickReadings(radio = radio, throughput = ThroughputReading(downKbps = 12_345.4, upKbps = 2_000.0)))
        live = vm.uiState.value.live!!
        assertEquals("probe kept, 10 s old", 10L, live.latency!!.ageS)
        assertEquals(12_345L, live.throughput!!.downKbps)

        status.value = tick("a", 20, TickReadings(radio = radio, probe = ProbeReading(probeOk = false, probeErr = ProbeErr.TIMEOUT)))
        live = vm.uiState.value.live!!
        assertEquals("timeout", live.latency!!.error)
        assertEquals(5L, live.throughput!!.ageS)

        status.value = RecorderStatus.Idle(EndReason.USER)
        status.value = tick("b", 5, TickReadings(radio = radio))
        live = vm.uiState.value.live!!
        assertNull("new recording forgets the last one's tests", live.latency)
        assertNull(live.throughput)
        job.cancel()
    }
}
