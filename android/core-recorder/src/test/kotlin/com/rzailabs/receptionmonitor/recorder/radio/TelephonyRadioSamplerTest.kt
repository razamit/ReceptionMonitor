package com.rzailabs.receptionmonitor.recorder.radio

import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.Transport
import com.rzailabs.receptionmonitor.recorder.FakeClock
import com.rzailabs.receptionmonitor.recorder.FakeDevice
import com.rzailabs.receptionmonitor.recorder.FakeLocationSource
import com.rzailabs.receptionmonitor.recorder.FakeRideStore
import com.rzailabs.receptionmonitor.recorder.ManualClock
import com.rzailabs.receptionmonitor.recorder.session.RecordingSession
import com.rzailabs.receptionmonitor.recorder.session.TickSources
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import kotlin.concurrent.thread
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TelephonyRadioSamplerTest {

    private val port = FakeTelephonyPort()

    private fun TestScope.sampler() =
        TelephonyRadioSampler(port, FakeClock(testScheduler), io = StandardTestDispatcher(testScheduler))

    private fun TestScope.now() = FakeClock(testScheduler).elapsedMs()

    private fun TelephonyEventSink.connected(at: Long, rsrp: Int = -100) {
        onService(ServiceSnapshot(true, Rat.LTE, receivedAtMs = at))
        onDataConnection(DataConnectionSnapshot(DataState.CONNECTED, Rat.LTE, at))
        onSignal(SignalSnapshot(lteRsrp = rsrp, measuredAtMs = at))
    }

    @Test
    fun startRegistersOnTheDataSimAndStopUnregisters() = runTest {
        port.dataSub = 4
        val sampler = sampler()
        sampler.start()
        assertEquals(4, port.active.single().subId)
        sampler.stop()
        assertTrue(port.active.isEmpty())
    }

    @Test
    fun aTickGivesTheReadingAndTheDataSimIdentity() = runTest {
        port.identities[1] = NetworkIdentityRaw("42502", "Cellcom", "42502", false, 1)
        val sampler = sampler()
        sampler.start()
        port.sink().connected(now())
        port.immediate = CellResult.Cells(listOf(Cells.lte(now() - 300)))
        val sample = sampler.sample()!!
        assertEquals(Rat.LTE, sample.radio!!.rat)
        assertEquals(300, sample.radio.cellInfoAgeMs)
        assertEquals(211, sample.radio.pci)
        val net = sample.network!!
        assertEquals("42502", net.operatorMccmnc)
        assertEquals("Cellcom", net.operatorName)
        assertEquals("42502", net.simMccmnc)
        assertEquals(false, net.roaming)
        assertEquals(false, net.multiSim)
    }

    @Test
    fun operatorNamesAreCleanedPerTicket0004() = runTest {
        val sampler = sampler()
        sampler.start()
        port.sink().connected(now())
        val cases = mapOf(
            "Pelephone | Rami" to "Pelephone Rami",
            "AT&T" to "AT T",
            "סלקום" to "סלקום",
            "\u202Ecellcom\u202C" to "cellcom",
            "Golan Telecom 050-1234567" to null,
            "" to null,
            null to null,
        )
        for ((raw, cleaned) in cases) {
            port.identities[1] = NetworkIdentityRaw("42508", raw, "425080", true, 2)
            val net = sampler.sample()!!.network!!
            assertEquals("raw <$raw>", cleaned, net.operatorName)
            assertEquals("425080", net.simMccmnc)
            assertEquals(true, net.roaming)
            assertEquals(true, net.multiSim)
        }
    }

    @Test
    fun malformedMccMncIsLeftOut() = runTest {
        val sampler = sampler()
        sampler.start()
        port.sink().connected(now())
        port.identities[1] = NetworkIdentityRaw(" ", "x", "4250A", null, null)
        val net = sampler.sample()!!.network!!
        assertNull(net.operatorMccmnc)
        assertNull(net.simMccmnc)
        assertNull(net.roaming)
        assertNull(net.multiSim)
    }

    @Test
    fun aDataSimSwitchMovesTheListenersAndDropsOldValues() = runTest {
        val sampler = sampler()
        sampler.start()
        val first = port.sink()
        first.connected(now(), rsrp = -90)
        port.immediate = CellResult.Cells(listOf(Cells.lte(now() - 1_000)))
        assertEquals(-90, sampler.sample()!!.radio!!.rsrp)

        port.dataSub = 2
        port.immediate = null
        val afterSwitch = async { sampler.sample() }
        runCurrent()
        assertEquals(listOf(1, 2), port.registrations.map { it.subId })
        assertTrue(port.registrations[0].closed)
        first.connected(now(), rsrp = -80) // a late callback for the old SIM
        advanceTimeBy(2_000)
        assertNull("no values of the old SIM", afterSwitch.await()!!.radio)
        assertEquals(listOf(1, 2), port.requestSubs.toList())

        port.sink().connected(now(), rsrp = -70)
        advanceTimeBy(5_000)
        assertEquals(-70, sampler.sample()!!.radio!!.rsrp)
    }

    @Test
    fun failuresGiveATickWithoutRadioNotAnException() = runTest {
        val sampler = sampler()
        sampler.start()
        port.sink().connected(now())
        port.throwOnIdentity = IllegalStateException("binder died")
        assertNull(sampler.sample())
        port.throwOnIdentity = null
        port.throwOnRequest = SecurityException("no location")
        assertNotNull("cells fail, listeners still count", sampler.sample()!!.radio)
    }

    /** The operator is known by itself; without it a ride with an unread radio has no header. */
    @Test
    fun aTickWithoutARadioReadingKeepsTheNetworkIdentity() = runTest {
        port.refuse += ListenerKind.SERVICE
        port.immediate = CellResult.Cells(emptyList())
        port.identities[1] = NetworkIdentityRaw("42502", "Cellcom", "42502", false, 1)
        val sampler = sampler()
        sampler.start()
        port.sink().onDataConnection(DataConnectionSnapshot(DataState.DISCONNECTED, null, now()))
        val sample = sampler.sample()!!
        assertNull("no service state and no proof of service", sample.radio)
        assertEquals("42502", sample.network!!.operatorMccmnc)
    }

    @Test
    fun transportIsReadEachTick() = runTest {
        val sampler = sampler()
        sampler.start()
        port.sink().connected(now())
        port.immediate = CellResult.Cells(emptyList())
        port.transport = Transport.WIFI
        assertEquals(Transport.WIFI, sampler.sample()!!.radio!!.transport)
        port.transport = Transport.NONE
        assertEquals(Transport.NONE, sampler.sample()!!.radio!!.transport)
    }

    @Test
    fun withoutStartTheFirstTickBindsLazily() = runTest {
        val sampler = sampler()
        port.immediate = CellResult.Cells(listOf(Cells.lte(now())))
        assertNotNull(sampler.sample()!!.radio)
        assertEquals(1, port.active.size)
    }

    @Test
    fun theSessionStartsAndStopsTheSamplerAndStoresItsReadings() = runTest {
        val clock = FakeClock(testScheduler)
        val store = FakeRideStore()
        runBlocking { store.createRecording("r", clock.wallMs(), clock.elapsedMs()) }
        val sampler = TelephonyRadioSampler(port, clock, io = StandardTestDispatcher(testScheduler))
        port.identities[1] = NetworkIdentityRaw("42502", "Cellcom", "42502", false, 1)
        port.immediate = CellResult.Cells(listOf(Cells.lte(clock.elapsedMs())))
        val session = RecordingSession(
            "r", clock.elapsedMs(), clock.wallMs(), store, clock,
            TickSources(FakeLocationSource(), FakeDevice(), radio = sampler),
        )
        val run = async { session.run() }
        runCurrent()
        port.sink().connected(clock.elapsedMs())
        advanceTimeBy(15_000); runCurrent()
        run.cancel()
        runCurrent()
        val ticks = store.recs["r"]!!.ticks
        assertTrue(ticks.size >= 3)
        assertTrue(ticks.drop(1).all { it.readings.radio?.rat == Rat.LTE && it.readings.network?.operatorMccmnc == "42502" })
        assertTrue("stop unregistered the listeners", port.active.isEmpty())
    }

    @Test
    fun aRefusedListenerKeepsTheOthersIsCountedAndIsTriedAgain() = runTest {
        port.refuse += ListenerKind.DISPLAY
        port.immediate = CellResult.Cells(emptyList())
        val sampler = sampler()
        sampler.start()
        val first = port.active.single()
        assertEquals(setOf(ListenerKind.SIGNAL, ListenerKind.SERVICE, ListenerKind.DATA), first.kinds)
        assertEquals(1, sampler.listenerRefusals)
        assertEquals(setOf(ListenerKind.DISPLAY), sampler.refusedListeners)
        first.sink.connected(now(), rsrp = -91)
        assertEquals("the others work", -91, sampler.sample()!!.radio!!.rsrp)

        advanceTimeBy(30_000)
        sampler.sample()
        assertEquals("no retry before the interval", 1, port.registrations.size)
        advanceTimeBy(30_000)
        sampler.sample()
        assertEquals("refused again", 2, sampler.listenerRefusals)
        assertEquals(setOf(ListenerKind.DISPLAY), sampler.refusedListeners)

        port.refuse.clear()
        advanceTimeBy(60_000)
        sampler.sample()
        val retry = port.registrations.last()
        assertEquals(setOf(ListenerKind.DISPLAY), retry.kinds)
        assertTrue(sampler.refusedListeners.isEmpty())
        assertEquals(2, sampler.listenerRefusals)
        assertEquals("first registration kept", false, first.closed)
        retry.sink.onDisplay(DisplaySnapshot(com.rzailabs.receptionmonitor.model.DisplayOverride.NR_NSA, now()))
        assertEquals(Rat.NR, sampler.sample()!!.radio!!.rat)

        advanceTimeBy(120_000)
        sampler.sample()
        assertEquals("nothing left to retry (start, refused retry, good retry)", 3, port.registrations.size)
        sampler.stop()
        assertTrue("stop closes every registration", port.active.isEmpty())
    }

    @Test
    fun aSignalValueOlderThanTheLimitIsNotSent() = runTest {
        port.immediate = CellResult.Cells(emptyList())
        val sampler = sampler()
        sampler.start()
        port.sink().connected(now(), rsrp = -93)
        assertEquals(-93, sampler.sample()!!.radio!!.rsrp)
        advanceTimeBy(10_001)
        val later = sampler.sample()!!.radio!!
        assertEquals(Rat.LTE, later.rat)
        assertNull("stale listener value", later.rsrp)
        assertNull(later.cellInfoAgeMs)
    }

    /**
     * Listener events for the old SIM race the switch on another thread. After the
     * switch no tick may show a value tagged with the old SIM.
     */
    @Test
    fun listenerThreadsNeverLeakValuesAcrossASwitch() {
        val clock = ManualClock()
        // No signal age limit here: this test is about generations, not ages.
        val config = RadioSamplerConfig(cellWaitMs = 1, maxSignalAgeMs = Long.MAX_VALUE)
        val sampler = TelephonyRadioSampler(port, clock, config, Dispatchers.Default)
        var seen = 0
        port.immediate = CellResult.Cells(emptyList())
        val stop = AtomicBoolean(false)
        val failure = AtomicReference<Throwable?>(null)
        runBlocking { sampler.start() }
        // Tag: rsrp = -40 - subId, one listener thread per registration seen so far.
        val emitter = thread {
            try {
                var i = 0
                while (!stop.get()) {
                    val regs = port.registrations.toList()
                    val reg = regs[i++ % regs.size]
                    reg.sink.onService(ServiceSnapshot(true, Rat.LTE, receivedAtMs = 1))
                    reg.sink.onSignal(SignalSnapshot(lteRsrp = -40 - reg.subId, measuredAtMs = 1))
                }
            } catch (t: Throwable) {
                failure.set(t)
            }
        }
        runBlocking {
            for (sub in 1..40) {
                port.dataSub = sub
                repeat(25) {
                    clock.elapsed += 5_000
                    val rsrp = sampler.sample()?.radio?.rsrp
                    if (rsrp != null) assertEquals("tick on SIM $sub", -40 - sub, rsrp)
                    if (rsrp != null) seen++
                }
            }
        }
        stop.set(true)
        emitter.join()
        assertNull(failure.get())
        assertTrue("some ticks carried a value", seen > 0)
        assertEquals(40, port.registrations.size)
        assertEquals(1, port.active.size)
        runBlocking { sampler.stop() }
        assertFalse(port.registrations.any { !it.closed })
    }
}
