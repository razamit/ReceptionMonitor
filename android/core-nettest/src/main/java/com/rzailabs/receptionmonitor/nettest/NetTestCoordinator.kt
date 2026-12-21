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
import java.util.concurrent.atomic.AtomicLong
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
 * Lifecycle: the recorder makes one coordinator per recording (TickSources) and calls
 * [takeFinished] at every tick. The first call starts the tests, so they begin with
 * the recording. The recorder has no stop hook for the feed, so the tests stop by
 * themselves once no tick has asked for results for [idleStopMs]: the watchdog then
 * cancels the running test (its call is cancelled too) and lets the cellular network
 * go. [stop] does the same at once, for a caller that knows the recording ended.
 *
 * One test runs at a time, in the order [TestScheduler] gives. Each tick takes the
 * newest probe and the newest throughput result that finished since the last tick;
 * with the default intervals at most one of each finishes per 5 s tick.
 *
 * Throughput tests are skipped (not run, nothing recorded) under the battery limit
 * unless charging, while roaming unless allowed, and when the Budget Manager's rolling
 * hour has no room. Probes always run. Bad coverage never skips a test. The rules match
 * the iPhone app (W20).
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
    private val idleStopMs: Long = DEFAULT_IDLE_STOP_MS,
    private val firstThroughputDelayMs: Long = 0,
    private val onStop: () -> Unit = {},
) : NetTestFeed {

    private val started = AtomicBoolean(false)
    private val stopped = AtomicBoolean(false)
    private val finished = AtomicBoolean(false)
    private val lastPollMs = AtomicLong(0)
    private val probeSlot = AtomicReference<ProbeReading?>(null)
    private val throughputSlot = AtomicReference<ThroughputReading?>(null)
    private val statsRef = AtomicReference(NetTestStats())
    private var job: Job? = null

    private val budget = BudgetManager(params.hardCapBytesPerHour)

    val profile get() = params.profile

    fun stats(): NetTestStats = statsRef.get().copy(bytesUsed = budget.totalBytes())

    override fun takeFinished(): NetTestResults {
        lastPollMs.set(elapsedMs())
        if (!stopped.get() && started.compareAndSet(false, true)) launchTests()
        return NetTestResults(probe = probeSlot.getAndSet(null), throughput = throughputSlot.getAndSet(null))
    }

    /** Stops the tests now. Safe to call more than once and before the first tick. */
    fun stop() {
        stopped.set(true)
        synchronized(this) {
            val running = job
            if (running == null) finish() else running.cancel()
        }
    }

    private fun launchTests() = synchronized(this) {
        if (stopped.get()) return@synchronized
        val startMs = elapsedMs()
        val scheduler = TestScheduler(params, startMs, firstThroughputDelayMs)
        val run = scope.launch {
            binding.acquire()
            loop(scheduler)
        }
        // Runs however the job ends, also when it was cancelled before its body began.
        run.invokeOnCompletion { finish() }
        job = run
        scope.launch { watchdog(run) }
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
            scheduler.started(kind, now)
            when (kind) {
                TestKind.PROBE -> runProbe()
                TestKind.THROUGHPUT -> runThroughput()
            }
        }
    }

    private suspend fun runProbe() {
        val outcome = try {
            prober.probe(params.probeTimeoutMs)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            // A bug or a platform refusal (such as a SecurityException) must not end
            // the recording; it is recorded as an unexplained failure.
            ProbeOutcome(ProbeReading(probeOk = false, probeErr = ProbeErr.OTHER), 0)
        }
        budget.record(elapsedMs(), outcome.wireBytes)
        probeSlot.set(outcome.reading)
        statsRef.getAndUpdate { it.copy(probes = it.probes + 1) }
    }

    private suspend fun runThroughput() {
        val planned = BudgetManager.plannedThroughputBytes(params)
        val state = device()
        val decision = policy.decide(
            batteryPct = state?.batteryPct,
            charging = state?.charging,
            roaming = binding.current()?.roaming,
            budgetAllows = budget.allows(planned, elapsedMs()),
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
                    throughputSlot.set(outcome.reading)
                    statsRef.getAndUpdate { it.copy(throughputTests = it.throughputTests + 1) }
                } finally {
                    // A test cancelled half way is counted at its planned size.
                    budget.record(elapsedMs(), used)
                }
            }
        }
    }

    /** Stops the tests when the tick loop has not asked for results for [idleStopMs]. */
    private suspend fun watchdog(run: Job) {
        val every = (idleStopMs / 4).coerceAtLeast(1)
        while (run.isActive) {
            delay(every)
            if (elapsedMs() - lastPollMs.get() > idleStopMs) {
                stopped.set(true)
                run.cancel()
                return
            }
        }
    }

    companion object {
        /** Two missed 5 s ticks and a margin. */
        const val DEFAULT_IDLE_STOP_MS = 12_000L
    }
}
