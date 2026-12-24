package com.rzailabs.receptionmonitor.recorder.session

import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.ProbeReading
import com.rzailabs.receptionmonitor.model.RadioReading
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.Transport
import com.rzailabs.receptionmonitor.recorder.FakeClock
import com.rzailabs.receptionmonitor.recorder.FakeDevice
import com.rzailabs.receptionmonitor.recorder.FakeLocationSource
import com.rzailabs.receptionmonitor.recorder.FakeRideStore
import com.rzailabs.receptionmonitor.recorder.fix
import com.rzailabs.receptionmonitor.recorder.readings.NetTestFeed
import com.rzailabs.receptionmonitor.recorder.readings.NetTestResults
import com.rzailabs.receptionmonitor.recorder.readings.RadioSample
import com.rzailabs.receptionmonitor.recorder.readings.RadioSampler
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.delay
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

class RecordingSessionTest {

    private class Rig(
        scope: TestScope,
        radio: RadioSampler = RadioSampler.NONE,
        netTests: NetTestFeed = NetTestFeed.NONE,
        appendDelayMs: Long = 0,
    ) {
        val clock = FakeClock(scope.testScheduler)
        val store = FakeRideStore(appendDelayMs)
        val location = FakeLocationSource()
        val device = FakeDevice()
        val statuses = mutableListOf<RecorderStatus.Recording>()
        val id = "rec-1"
        val session: RecordingSession

        init {
            kotlinx.coroutines.runBlocking { store.createRecording(id, clock.wallMs(), clock.elapsedMs()) }
            session = RecordingSession(
                recordingId = id,
                startElapsedMs = clock.elapsedMs(),
                startWallMs = clock.wallMs(),
                store = store,
                clock = clock,
                sources = TickSources(location, device, radio, netTests),
                onStatus = { statuses += it },
            )
        }

        val ticks get() = store.recs[id]!!.ticks

        /** The stored times, from the start of the recording. */
        val times get() = ticks.map { it.elapsedMs - store.recs[id]!!.startedElapsedMs }
    }

    @Test
    fun ticksEveryFiveSecondsOnTheMonotonicClock() = runTest {
        val rig = Rig(this)
        val run = async { rig.session.run() }
        runCurrent()
        assertEquals(1, rig.ticks.size)
        advanceTimeBy(5_000); runCurrent()
        advanceTimeBy(5_000); runCurrent()
        assertEquals(3, rig.ticks.size)
        val starts = rig.ticks.map { it.elapsedMs - rig.ticks[0].elapsedMs }
        assertEquals(listOf(0L, 5_000L, 10_000L), starts)
        assertEquals(listOf(0, 1, 2), rig.ticks.map { it.index })
        run.cancel()
    }

    @Test
    fun storesTheNewestFixAndCountsFreshOnes() = runTest {
        val rig = Rig(this)
        val run = async { rig.session.run() }
        runCurrent()
        assertNull(rig.ticks[0].fix)
        advanceTimeBy(4_000); runCurrent()
        rig.location.emit(fix(rig.clock, accuracy = 30f))
        advanceTimeBy(500); runCurrent()
        rig.location.emit(fix(rig.clock, accuracy = 6f))
        advanceTimeBy(500); runCurrent()  // tick 1 at 5 s
        assertEquals(6f, rig.ticks[1].fix!!.accuracyM)
        advanceTimeBy(5_000); runCurrent()  // tick 2: same fix, now 5.5 s old, not fresh
        assertEquals(rig.ticks[1].fix, rig.ticks[2].fix)
        assertEquals(1, rig.store.recs[rig.id]!!.fresh)
        assertEquals(GpsState.LOST, rig.statuses.last().gps)
        assertEquals(GpsState.FIX, rig.statuses[1].gps)
        assertEquals(GpsState.WAITING, rig.statuses[0].gps)
        run.cancel()
    }

    @Test
    fun endsAfter30MinWithoutAnyFix() = runTest {
        val rig = Rig(this)
        val run = async { rig.session.run() }
        advanceTimeBy(30 * 60_000L - 1); runCurrent()
        assertFalse(run.isCompleted)
        advanceTimeBy(1); runCurrent()
        assertEquals(EndReason.NO_FIX_FROM_START, run.await())
        assertEquals(361, rig.ticks.size)
        assertEquals(0, rig.location.collectors)
    }

    @Test
    fun inaccurateOrMockFixesDoNotCountAsOnTrack() = runTest {
        val rig = Rig(this)
        val run = async { rig.session.run() }
        runCurrent()
        rig.location.emit(fix(rig.clock, accuracy = 80f))
        advanceTimeBy(10 * 60_000L); runCurrent()
        rig.location.emit(fix(rig.clock, accuracy = 5f, mock = true))
        advanceTimeBy(20 * 60_000L); runCurrent()
        assertEquals(EndReason.NO_FIX_FROM_START, run.await())
    }

    @Test
    fun endsFifteenMinutesAfterTheLastOnTrackFix() = runTest {
        val rig = Rig(this)
        val run = async { rig.session.run() }
        runCurrent()
        advanceTimeBy(60_000); runCurrent()
        rig.location.emit(fix(rig.clock))
        val lastFixAt = testScheduler.currentTime
        // The same fix stays the newest one: it must not keep the recording alive.
        advanceTimeBy(15 * 60_000L - 1_000); runCurrent()
        assertFalse(run.isCompleted)
        advanceTimeBy(5_000); runCurrent()
        assertEquals(EndReason.NO_FIX_AFTER_FIX, run.await())
        val endTick = rig.ticks.last()
        assertTrue(endTick.elapsedMs - (1_000_000L + lastFixAt) >= 15 * 60_000L)
    }

    @Test
    fun endsAtFiveHours() = runTest {
        val rig = Rig(this)
        val run = async { rig.session.run() }
        runCurrent()
        // A fresh fix every minute keeps the GPS rules quiet.
        repeat(300) {
            rig.location.emit(fix(rig.clock))
            advanceTimeBy(60_000); runCurrent()
        }
        assertEquals(EndReason.MAX_DURATION, run.await())
        // Ticks 0 to 3,599: the tick due at 18,000 s is not stored (server limit 3,600).
        assertEquals(3_600, rig.ticks.size)
        assertEquals(3_599, rig.ticks.last().index)
    }

    /** A 5 hour recording whose clock moves on by [stallMs] inside the tick of 17,995 s. */
    private suspend fun TestScope.stalledInTheLastTick(stallMs: Long): Pair<EndReason, List<Long>> {
        var stall: () -> Unit = {}
        val radio = object : RadioSampler {
            var calls = 0
            override suspend fun sample(): RadioSample? {
                if (++calls == 3_600) stall()
                return null
            }
        }
        val rig = Rig(this, radio = radio)
        stall = { rig.clock.freeze(stallMs) }
        val run = async { rig.session.run() }
        runCurrent()
        repeat(300) {
            rig.location.emit(fix(rig.clock))
            advanceTimeBy(60_000); runCurrent()
        }
        return run.await() to rig.times
    }

    // The filter refuses a whole recording whose ticks span more than 18,000,000 ms.

    @Test
    fun aTickThatAStallCarriesTo5HoursIsNotStored() = runTest {
        for (stallMs in listOf(5_000L, 5_100L)) {
            val (reason, times) = stalledInTheLastTick(stallMs)
            assertEquals(EndReason.MAX_DURATION, reason)
            assertEquals(17_990_000L, times.last())
            assertEquals(3_599, times.size)
        }
    }

    @Test
    fun aTickOneMillisecondBefore5HoursIsStored() = runTest {
        val (reason, times) = stalledInTheLastTick(4_999)
        assertEquals(EndReason.MAX_DURATION, reason)
        assertEquals(17_999_999L, times.last())
        assertEquals(3_600, times.size)
    }

    @Test
    fun endsOnLowBattery() = runTest {
        val rig = Rig(this)
        val run = async { rig.session.run() }
        runCurrent()
        rig.device.reading = DeviceReading(batteryPct = 9, charging = false)
        advanceTimeBy(5_000); runCurrent()
        assertEquals(EndReason.LOW_BATTERY, run.await())
        assertEquals(9, rig.ticks.last().readings.device!!.batteryPct)
    }

    @Test
    fun aHangingRadioSamplerDoesNotStopTheTicks() = runTest {
        val radio = object : RadioSampler {
            var calls = 0
            override suspend fun sample(): RadioSample? {
                calls++
                if (calls == 2) awaitCancellation()
                return RadioSample(RadioReading(Rat.LTE, true, DataState.CONNECTED, Transport.CELLULAR, rsrp = -100))
            }
        }
        val rig = Rig(this, radio = radio)
        val run = async { rig.session.run() }
        runCurrent()
        advanceTimeBy(5_000); runCurrent()   // tick 1 waits for the 2 s radio limit
        advanceTimeBy(2_000); runCurrent()
        advanceTimeBy(3_000); runCurrent()   // tick 2 still on its 10 s slot
        assertEquals(3, rig.ticks.size)
        assertEquals(-100, rig.ticks[0].readings.radio!!.rsrp)
        assertNull(rig.ticks[1].readings.radio)
        assertNotNull(rig.ticks[2].readings.radio)
        assertEquals(10_000L, rig.ticks[2].elapsedMs - rig.ticks[0].elapsedMs)
        run.cancel()
    }

    @Test
    fun netTestResultsAreTakenOncePerTick() = runTest {
        val feed = object : NetTestFeed {
            var pending: ProbeReading? = ProbeReading(probeOk = true, latencyMs = 80.0, connReused = true)
            override fun takeFinished() = NetTestResults(probe = pending).also { pending = null }
        }
        val rig = Rig(this, netTests = feed)
        val run = async { rig.session.run() }
        runCurrent()
        advanceTimeBy(5_000); runCurrent()
        assertEquals(80.0, rig.ticks[0].readings.probe!!.latencyMs!!, 0.0)
        assertNull(rig.ticks[1].readings.probe)
        run.cancel()
    }

    @Test
    fun aSlowStoreSkipsMissedSlotsInsteadOfBursting() = runTest {
        val clock = FakeClock(testScheduler)
        val store = FakeRideStore(appendDelayMs = 12_000)
        store.createRecording("r", clock.wallMs(), clock.elapsedMs())
        val session = RecordingSession("r", clock.elapsedMs(), clock.wallMs(), store, clock,
            TickSources(FakeLocationSource(), FakeDevice()))
        val run = async { session.run() }
        advanceTimeBy(60_000); runCurrent()
        val times = store.recs["r"]!!.ticks.map { it.elapsedMs - 1_000_000L }
        // Ticks start on 5 s slots and never closer than a slot apart.
        assertTrue(times.zipWithNext().all { (a, b) -> b - a >= 5_000 })
        assertTrue(times.all { it % 5_000 == 0L })
        assertTrue(store.violations.isEmpty())
        run.cancel()
    }

    // Ticket 0041: two ticks in one whole second get the same t_offset_s, and the server
    // then refuses the ride.

    @Test
    fun aStallEnding200MsBeforeASlotSkipsThatSlot() = runTest {
        val rig = Rig(this)
        val run = async { rig.session.run() }
        runCurrent()
        rig.clock.freeze(4_800)
        advanceTimeBy(5_000); runCurrent()  // the tick of 5 s is taken at 9.8 s
        advanceTimeBy(10_200); runCurrent()  // up to 20 s
        assertEquals(listOf(0L, 9_800L, 15_000L, 20_000L), rig.times)
        assertEquals(listOf(0, 1, 2, 3), rig.ticks.map { it.index })
        run.cancel()
    }

    @Test
    fun aStallEndingExactlyOneSecondBeforeASlotKeepsThatSlot() = runTest {
        val rig = Rig(this)
        val run = async { rig.session.run() }
        runCurrent()
        rig.clock.freeze(4_000)
        advanceTimeBy(5_000); runCurrent()  // the tick of 5 s is taken at 9 s
        advanceTimeBy(6_000); runCurrent()  // up to 15 s
        assertEquals(listOf(0L, 9_000L, 10_000L, 15_000L), rig.times)
        run.cancel()
    }

    @Test
    fun aLateRadioSampleCountsFromTheStoredTime() = runTest {
        val radio = object : RadioSampler {
            var calls = 0
            override suspend fun sample(): RadioSample? {
                if (++calls == 2) delay(1_800)
                return null
            }
        }
        val rig = Rig(this, radio = radio)
        val run = async { rig.session.run() }
        runCurrent()
        rig.clock.freeze(3_000)
        // The tick of 5 s begins at 8 s, 2 s before the next slot, and is stored at 9.8 s.
        advanceTimeBy(5_000); runCurrent()
        advanceTimeBy(7_000); runCurrent()  // up to 15 s
        assertEquals(listOf(0L, 9_800L, 15_000L), rig.times)
        run.cancel()
    }

    @Test
    fun aStoreThatEndsJustBeforeASlotDoesNotSkipIt() = runTest {
        val rig = Rig(this, appendDelayMs = 4_800)
        val run = async { rig.session.run() }
        advanceTimeBy(14_800); runCurrent()
        assertEquals(listOf(0L, 5_000L, 10_000L), rig.times)
        run.cancel()
    }
}
