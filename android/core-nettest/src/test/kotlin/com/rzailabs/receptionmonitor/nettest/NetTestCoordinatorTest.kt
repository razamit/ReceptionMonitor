package com.rzailabs.receptionmonitor.nettest

import com.rzailabs.receptionmonitor.model.ProbeErr
import com.rzailabs.receptionmonitor.nettest.budget.BudgetParams
import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.nettest.budget.BudgetManager
import com.rzailabs.receptionmonitor.nettest.schedule.ThroughputPolicy
import com.rzailabs.receptionmonitor.recorder.readings.NetTestResults
import java.util.concurrent.CountDownLatch
import java.util.concurrent.atomic.AtomicInteger
import kotlin.concurrent.thread
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.ExperimentalCoroutinesApi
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

@OptIn(ExperimentalCoroutinesApi::class)
class NetTestCoordinatorTest {

    private class Rig(
        scope: CoroutineScope,
        val now: () -> Long,
        params: BudgetParams = BudgetParams.LIGHT,
        battery: Int? = 80,
        allowRoaming: Boolean = false,
        roaming: Boolean = false,
        throughputMs: Long = 6_000,
    ) {
        val binding = FakeBinding(FakeNetwork(roaming = roaming))
        val prober = FakeProber(now)
        val tp = FakeThroughput(now, durationMs = throughputMs)
        var battery: Int? = battery
        var charging: Boolean? = false
        var stops = 0
        val coordinator = NetTestCoordinator(
            scope = scope,
            elapsedMs = now,
            params = params,
            binding = binding,
            prober = prober,
            throughput = tp,
            policy = ThroughputPolicy(20, allowRoaming),
            device = { DeviceReading(batteryPct = this.battery, charging = this.charging) },
            onStop = { stops++ },
        )
    }

    private fun TestScope.rig(
        params: BudgetParams = BudgetParams.LIGHT,
        battery: Int? = 80,
        allowRoaming: Boolean = false,
        roaming: Boolean = false,
        throughputMs: Long = 6_000,
    ) = Rig(backgroundScope, { testScheduler.currentTime }, params, battery, allowRoaming, roaming, throughputMs)

    /** Calls takeFinished every 5 s, like the tick loop, for [ticks] ticks. */
    private fun TestScope.tick(rig: Rig, ticks: Int): List<NetTestResults> = (0 until ticks).map {
        val r = rig.coordinator.takeFinished()
        runCurrent()
        advanceTimeBy(5_000)
        r
    }

    @Test
    fun nothingRunsBeforeTheFirstTick() = runTest {
        val r = rig()
        advanceTimeBy(60_000)
        assertEquals(0, r.binding.acquired.get())
        assertTrue(r.prober.starts.isEmpty())
    }

    @Test
    fun tenMinutesOfLightRunOnScheduleAndEachResultIsHandedOutOnce() = runTest {
        val r = rig()
        val results = tick(r, 120)
        assertEquals(1, r.binding.acquired.get())
        assertEquals((0 until 40).map { it * 15_000L }, r.prober.starts.toList())
        assertEquals(listOf(100L, 300_100L), r.tp.starts.toList())
        assertEquals(40, results.count { it.probe != null })
        assertEquals(2, results.count { it.throughput != null })
        // Each probe reading is distinct (latency = its sequence number), so none was
        // handed out twice.
        assertEquals(40, results.mapNotNull { it.probe?.latencyMs }.toSet().size)
        val stats = r.coordinator.stats()
        assertEquals(40, stats.probes)
        assertEquals(2, stats.throughputTests)
        assertEquals(40 * 400L + 2 * 1_000L, stats.bytesUsed)
        r.coordinator.stop()
    }

    @Test
    fun stopCancelsARunningTestAndReleasesTheNetworkOnce() = runTest {
        val r = rig(throughputMs = 60_000)
        tick(r, 8) // the throughput test started at 0.1 s and is still running
        assertEquals(1, r.tp.starts.size)
        r.coordinator.stop()
        r.coordinator.stop()
        runCurrent()
        assertEquals(0, r.tp.finished.get())
        assertEquals(1, r.binding.released.get())
        assertEquals(1, r.stops)
        val probes = r.prober.starts.size
        tick(r, 10)
        assertEquals(probes, r.prober.starts.size)
        assertEquals(1, r.binding.acquired.get())
        // The cancelled test is counted at its planned size.
        assertTrue(r.coordinator.stats().bytesUsed >= BudgetManager.plannedThroughputBytes(BudgetParams.LIGHT))
    }

    @Test
    fun stopBeforeTheFirstTickMeansTheTestsNeverStart() = runTest {
        val r = rig()
        r.coordinator.stop()
        tick(r, 5)
        assertEquals(0, r.binding.acquired.get())
        assertTrue(r.prober.starts.isEmpty())
        assertEquals(1, r.stops)
    }

    @Test
    fun theWatchdogStopsTheTestsWhenTicksStop() = runTest {
        val r = rig()
        tick(r, 4)
        val probes = r.prober.starts.size
        // No more ticks: the recording ended without telling us.
        advanceTimeBy(NetTestCoordinator.DEFAULT_IDLE_STOP_MS + 5_000)
        runCurrent()
        assertEquals(1, r.binding.released.get())
        assertEquals(1, r.stops)
        val after = r.prober.starts.size
        assertTrue("probes ran after the watchdog: $probes then $after", after <= probes + 1)
        advanceTimeBy(120_000)
        assertEquals(after, r.prober.starts.size)
        assertEquals(listOf(100L), r.tp.starts.toList())
        // A late tick does not start the tests again.
        r.coordinator.takeFinished()
        runCurrent()
        assertEquals(1, r.binding.acquired.get())
    }

    @Test
    fun lowBatterySkipsThroughputButNotProbes() = runTest {
        val r = rig(battery = 15)
        tick(r, 120)
        assertTrue(r.tp.starts.isEmpty())
        assertEquals(40, r.prober.starts.size)
        assertEquals(2, r.coordinator.stats().skippedBattery)
        // Charging lifts the limit: the next slot runs.
        r.charging = true
        tick(r, 60)
        assertEquals(listOf(600_100L), r.tp.starts.toList())
        r.coordinator.stop()
    }

    @Test
    fun roamingSkipsThroughputUnlessAllowed() = runTest {
        val strict = rig(roaming = true)
        tick(strict, 70)
        assertTrue(strict.tp.starts.isEmpty())
        assertEquals(2, strict.coordinator.stats().skippedRoaming)
        strict.coordinator.stop()

        val allowed = rig(roaming = true, allowRoaming = true)
        tick(allowed, 70)
        assertEquals(2, allowed.tp.starts.size)
        allowed.coordinator.stop()
    }

    @Test
    fun atTheCapThroughputStopsUntilTheWindowMovesOnAndProbesGoOn() = runTest {
        // Room for two planned tests plus an hour of probes.
        val planned = BudgetManager.plannedThroughputBytes(BudgetParams.LIGHT)
        val small = BudgetParams.LIGHT.copy(hardCapBytesPerHour = 2 * planned + 120_000)
        val r = Rig(backgroundScope, { testScheduler.currentTime }, params = small)
        val heavy = NetTestCoordinator(
            scope = backgroundScope,
            elapsedMs = { testScheduler.currentTime },
            params = small,
            binding = r.binding,
            prober = r.prober,
            throughput = FakeThroughput({ testScheduler.currentTime }, wireBytes = planned),
            policy = ThroughputPolicy(20, false),
            device = { DeviceReading(batteryPct = 80) },
        )
        fun ticks(n: Int) = repeat(n) {
            heavy.takeFinished()
            runCurrent()
            advanceTimeBy(5_000)
        }
        ticks(3_600 / 5)
        val stats = heavy.stats()
        assertEquals(2, stats.throughputTests)
        assertEquals(10, stats.skippedBudget)
        assertEquals(240, stats.probes)
        // The first test ended at 6.1 s, so the slot at 3,600.1 s still sees it in the
        // rolling hour and skips; the slot at 3,900.1 s has room again.
        ticks(70)
        assertEquals(11, heavy.stats().skippedBudget)
        assertEquals(3, heavy.stats().throughputTests)
        heavy.stop()
    }

    @Test
    fun aProberThatThrowsGivesAnOtherFailureAndTheLoopGoesOn() = runTest {
        val r = rig()
        r.prober.fail = IllegalStateException("bug")
        val results = tick(r, 10)
        val probes = results.mapNotNull { it.probe }
        assertTrue(probes.size >= 3)
        probes.forEach {
            assertFalse(it.probeOk)
            assertEquals(ProbeErr.OTHER, it.probeErr)
            assertNull(it.latencyMs)
        }
        r.prober.fail = null
        val later = tick(r, 6).mapNotNull { it.probe }
        assertNotNull(later.lastOrNull { it.probeOk })
        r.coordinator.stop()
    }

    @Test
    fun detailedProfileRunsItsOwnIntervals() = runTest {
        val r = rig(params = BudgetParams.DETAILED, throughputMs = 17_000)
        tick(r, 120)
        assertEquals(listOf(100L, 240_100L, 480_100L), r.tp.starts.toList())
        // Probes every 10 s; a probe that fell inside a test runs right after it, and
        // the next one is back on the grid.
        assertTrue(r.prober.starts.contains(17_100L))
        assertTrue(r.prober.starts.contains(20_000L))
        assertEquals(60, r.prober.starts.size)
        r.coordinator.stop()
    }

    @Test
    fun racingTicksAndStopsStartAtMostOnceAndFinishExactlyOnce() {
        val now = { System.nanoTime() / 1_000_000 }
        repeat(300) { round ->
            val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
            val binding = FakeBinding()
            val stops = AtomicInteger()
            val c = NetTestCoordinator(
                scope = scope, elapsedMs = now, params = BudgetParams.LIGHT, binding = binding,
                prober = FakeProber(now, durationMs = 1), throughput = FakeThroughput(now, durationMs = 1),
                policy = ThroughputPolicy(20, false), device = { DeviceReading(batteryPct = 80) },
                onStop = { stops.incrementAndGet() },
            )
            val gate = CountDownLatch(1)
            val threads = (0 until 6).map { i ->
                thread {
                    gate.await()
                    if (i == round % 6) c.stop() else repeat(20) { c.takeFinished() }
                }
            }
            gate.countDown()
            threads.forEach { it.join() }
            c.stop()
            val deadline = System.nanoTime() + 2_000_000_000L
            while (stops.get() == 0 && System.nanoTime() < deadline) Thread.sleep(1)
            Thread.sleep(2)
            assertEquals("round $round onStop", 1, stops.get())
            assertEquals("round $round release", 1, binding.released.get())
            assertTrue("round $round acquire", binding.acquired.get() <= 1)
            scope.cancel()
        }
    }
}
