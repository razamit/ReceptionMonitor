package com.rzailabs.receptionmonitor.nettest

import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.model.ProbeErr
import com.rzailabs.receptionmonitor.model.ProbeReading
import com.rzailabs.receptionmonitor.model.TestErr
import com.rzailabs.receptionmonitor.model.ThroughputReading
import com.rzailabs.receptionmonitor.nettest.budget.BudgetManager
import com.rzailabs.receptionmonitor.nettest.budget.BudgetParams
import com.rzailabs.receptionmonitor.nettest.http.ProbeOutcome
import com.rzailabs.receptionmonitor.nettest.http.Prober
import com.rzailabs.receptionmonitor.nettest.http.ThroughputOutcome
import com.rzailabs.receptionmonitor.nettest.http.ThroughputTester
import com.rzailabs.receptionmonitor.nettest.net.NetworkBinding
import com.rzailabs.receptionmonitor.nettest.schedule.TestKind
import com.rzailabs.receptionmonitor.nettest.schedule.TestScheduler
import com.rzailabs.receptionmonitor.nettest.schedule.ThroughputDecision
import com.rzailabs.receptionmonitor.nettest.schedule.ThroughputPolicy
import com.rzailabs.receptionmonitor.recorder.readings.NetTestFeed
import com.rzailabs.receptionmonitor.recorder.readings.NetTestResults
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

/** Counts for the recording screen and the field report. */
data class NetTestStats(
    val probes: Int = 0,
    val throughputTests: Int = 0,
    val skippedBudget: Int = 0,
    val skippedBattery: Int = 0,
    val skippedRoaming: Int = 0,
    val bytesUsed: Long = 0,
)

/**
 * Runs the active tests of one recording and hands their results to the tick loop
 * through [NetTestFeed] (plan section 3).
 *
 * Lifecycle: the recorder makes one coordinator per recording (TickSources), calls
 * [start] before the first tick, [takeFinished] at every tick and [close] when the
 * recording ends. [close] cancels the running test (its call is cancelled too), lets the
 * cellular network go and returns once the test job is over, so no test runs after the
 * ride. [stop] does the same without waiting.
 *
 * The schedule starts when the cellular network is up, or after [networkGraceMs] when
 * none came (review W13 should-fix 5): the request's own start-up is not a coverage
 * failure. From then on `no_network` is a real result.
 *
 * One test runs at a time, in the order [TestScheduler] gives. Each tick takes the
 * newest probe and the newest throughput result that finished since the last tick;
 * with the default intervals at most one of each finishes per 5 s tick.
 *
 * Throughput tests are skipped (not run, nothing recorded) under the battery limit
 * unless charging, while roaming unless allowed, and when the Budget Manager's rolling
 * hour has no room. Probes always run. Bad coverage never skips a test. The rules match
 * the iPhone app (W20). [budget] outlives the recording (the factory keeps it), so the
 * hourly cap holds across stops and starts.
 *
 * Until one probe of this ride has passed, a throughput test lost to `dns` or
 * `no_network` carries no kbps (review W13 should-fix 4): an endpoint that does not
 * exist yet must not read as 0.0 kbps of coverage.
 */
class NetTestCoordinator(
    private val scope: CoroutineScope,
    private val elapsedMs: () -> Long,
    private val params: BudgetParams,
    private val binding: NetworkBinding,
    private val prober: Prober,
    private val throughput: ThroughputTester,
    private val policy: ThroughputPolicy,
    private val device: () -> DeviceReading?,
    private val budget: BudgetManager = BudgetManager(params.hardCapBytesPerHour),
    private val firstThroughputDelayMs: Long = 0,
    private val networkGraceMs: Long = DEFAULT_NETWORK_GRACE_MS,
    private val onStop: () -> Unit = {},
) : NetTestFeed {

    private val started = AtomicBoolean(false)
    private val stopped = AtomicBoolean(false)
    private val finished = AtomicBoolean(false)
    private val probePassed = AtomicBoolean(false)
    private val probeSlot = AtomicReference<ProbeReading?>(null)
    private val throughputSlot = AtomicReference<ThroughputReading?>(null)
    private val statsRef = AtomicReference(NetTestStats())
    private val startBytes = budget.totalBytes()
    private var job: Job? = null

    val profile get() = params.profile

    /** Counts of this recording; [NetTestStats.bytesUsed] is its own bytes only. */
    fun stats(): NetTestStats = statsRef.get().copy(bytesUsed = budget.totalBytes() - startBytes)

    override suspend fun start() {
        if (!stopped.get() && started.compareAndSet(false, true)) launchTests()
    }

    override fun takeFinished(): NetTestResults =
        NetTestResults(probe = probeSlot.getAndSet(null), throughput = throughputSlot.getAndSet(null))

    /** Stops the tests now without waiting. Safe to call more than once and before [start]. */
    fun stop() {
        stopped.set(true)
        synchronized(this) {
            val running = job
            if (running == null) finish() else running.cancel()
        }
    }

    /** Stops the tests and returns once the test job is over and the network released. */
    override suspend fun close() {
        stop()
        synchronized(this) { job }?.join()
    }

    private fun launchTests() = synchronized(this) {
        if (stopped.get()) return@synchronized
        budget.capBytesPerHour = params.hardCapBytesPerHour
        val run = scope.launch {
            binding.acquire()
            binding.await(networkGraceMs)
            val startMs = elapsedMs()
            loop(TestScheduler(params, startMs, firstThroughputDelayMs))
        }
        // Runs however the job ends, also when it was cancelled before its body began.
        run.invokeOnCompletion { finish() }
        job = run
    }

    /** Lets the network go and reports the end, exactly once. Never throws. */
    private fun finish() {
        if (!finished.compareAndSet(false, true)) return
        try {
            binding.release()
        } finally {
            try {
                onStop()
            } catch (e: Exception) {
                // Closing connections failed; nothing more to do.
            }
        }
    }

    private suspend fun loop(scheduler: TestScheduler) {
        while (currentCoroutineContext().isActive && !stopped.get()) {
            val wait = scheduler.nextDueAt() - elapsedMs()
            if (wait > 0) delay(wait)
            val now = elapsedMs()
            val kind = scheduler.due(now) ?: continue
            // Bytes are recorded at the test's start: a probe at its start, a throughput
            // test at its slot on the grid. So the test of slot 0 has left the rolling
            // hour when the slot at 3,600 s is judged, whatever the test lengths.
            val slotAt = scheduler.slotStart(kind, now)
            scheduler.started(kind, now)
            when (kind) {
                TestKind.PROBE -> runProbe(now)
                TestKind.THROUGHPUT -> runThroughput(now, slotAt)
            }
        }
    }

    private suspend fun runProbe(startedAt: Long) {
        val outcome = try {
            prober.probe(params.probeTimeoutMs)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            // A bug or a platform refusal (such as a SecurityException) must not end
            // the recording; it is recorded as an unexplained failure.
            ProbeOutcome(ProbeReading(probeOk = false, probeErr = ProbeErr.OTHER), 0)
        }
        budget.record(startedAt, outcome.wireBytes)
        if (outcome.reading.probeOk) probePassed.set(true)
        probeSlot.set(outcome.reading)
        statsRef.getAndUpdate { it.copy(probes = it.probes + 1) }
    }

    private suspend fun runThroughput(now: Long, slotAt: Long) {
        val planned = BudgetManager.plannedThroughputBytes(params)
        val state = try {
            device()
        } catch (e: Exception) {
            null // unknown battery does not skip
        }
        val decision = policy.decide(
            batteryPct = state?.batteryPct,
            charging = state?.charging,
            roaming = binding.current()?.roaming,
            budgetAllows = budget.allows(planned, now),
        )
        when (decision) {
            ThroughputDecision.SKIP_BATTERY -> statsRef.getAndUpdate { it.copy(skippedBattery = it.skippedBattery + 1) }
            ThroughputDecision.SKIP_ROAMING -> statsRef.getAndUpdate { it.copy(skippedRoaming = it.skippedRoaming + 1) }
            ThroughputDecision.SKIP_BUDGET -> statsRef.getAndUpdate { it.copy(skippedBudget = it.skippedBudget + 1) }
            ThroughputDecision.RUN -> {
                var used = planned
                try {
                    val outcome = try {
                        throughput.run(params)
                    } catch (e: CancellationException) {
                        throw e
                    } catch (e: Exception) {
                        ThroughputOutcome(ThroughputReading(testErr = TestErr.OTHER), planned)
                    }
                    used = outcome.wireBytes
                    throughputSlot.set(beforeFirstPass(outcome.reading))
                    statsRef.getAndUpdate { it.copy(throughputTests = it.throughputTests + 1) }
                } finally {
                    // A test cancelled half way is counted at its planned size.
                    budget.record(slotAt, used)
                }
            }
        }
    }

    private fun beforeFirstPass(reading: ThroughputReading): ThroughputReading {
        if (probePassed.get() || reading.testErr !in UNREACHED) return reading
        return reading.copy(
            downKbps = reading.downKbps.takeUnless { it == 0.0 },
            upKbps = reading.upKbps.takeUnless { it == 0.0 },
        )
    }

    companion object {
        /** How long the tests wait for the cellular network before the schedule starts. */
        const val DEFAULT_NETWORK_GRACE_MS = 10_000L

        private val UNREACHED = setOf(TestErr.DNS, TestErr.NO_NETWORK)
    }
}
