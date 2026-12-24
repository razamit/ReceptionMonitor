package com.rzailabs.receptionmonitor.recorder.session

import com.rzailabs.receptionmonitor.recorder.FakeDevice
import com.rzailabs.receptionmonitor.recorder.FakeLocationSource
import com.rzailabs.receptionmonitor.recorder.FakeRideStore
import com.rzailabs.receptionmonitor.recorder.clock.RecorderClock
import com.rzailabs.receptionmonitor.recorder.fix
import com.rzailabs.receptionmonitor.recorder.readings.RadioSample
import com.rzailabs.receptionmonitor.recorder.readings.RadioSampler
import java.io.File
import kotlin.time.Duration.Companion.minutes
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.TestCoroutineScheduler
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Test

/**
 * Review probe (docs/reviews/W11-leg-port-tests, S2a): how far apart the first and the last
 * stored tick of a recording that ends by the 5 hour rule can be. It asserts nothing; it
 * writes one line per run to /tmp/w11rev/s2a/recorder.txt. The filter refuses a recording
 * whose ticks span more than 18,000,000 ms (F11, too_long_recording).
 *
 * The clock is the test scheduler's time plus `skew`. Raising `skew` is time that passes
 * while no coroutine runs: a call that blocks its thread, or a wake that comes late.
 */
class MaxDurationProbeTest {
    private class SkewClock(private val scheduler: TestCoroutineScheduler) : RecorderClock {
        var skew = 0L
        override fun elapsedMs(): Long = 1_000_000L + scheduler.currentTime + skew
        override fun wallMs(): Long = 1_800_000_000_000L + scheduler.currentTime + skew
    }

    private val out = File(System.getProperty("s2aOut") ?: "/tmp/w11rev/s2a").also { it.mkdirs() }.resolve("recorder.txt")

    /** [sample] gets the clock and the number of the tick it is called for. */
    private suspend fun TestScope.record(
        name: String,
        lateWake: Pair<Long, Long>? = null,
        sample: suspend (SkewClock, Int) -> Unit,
    ) {
        val clock = SkewClock(testScheduler)
        val store = FakeRideStore()
        val location = FakeLocationSource()
        var calls = 0
        val radio = object : RadioSampler {
            override suspend fun sample(): RadioSample? {
                sample(clock, calls++)
                return null
            }
        }
        store.createRecording("rec", clock.wallMs(), clock.elapsedMs())
        val start = clock.elapsedMs()
        val session = RecordingSession(
            recordingId = "rec", startElapsedMs = start, startWallMs = clock.wallMs(), store = store,
            clock = clock, sources = TickSources(location, FakeDevice(), radio),
        )
        lateWake?.let { (atMs, byMs) -> launch { delay(atMs); clock.skew += byMs } }
        val run = async { session.run() }
        runCurrent()
        // A fresh fix every minute keeps the GPS end rules quiet.
        repeat(301) {
            if (!run.isCompleted) {
                location.emit(fix(clock))
                advanceTimeBy(60_000); runCurrent()
            }
        }
        val reason = run.await()
        val ticks = store.recs["rec"]!!.ticks
        val first = ticks.first().elapsedMs - start
        val last = ticks.last().elapsedMs - start
        val span = last - first
        val verdict = if (span > 18_000_000L) "REFUSED by the filter (span > 18,000,000)" else "accepted"
        out.appendText("$name: end=$reason ticks=${ticks.size} first_t=$first last_t=$last span=$span $verdict\n")
    }

    @Test
    fun spanOfAFiveHourRecording() = runTest(timeout = 10.minutes) {
        out.delete()
        // 1. Every tick on time, the radio answers at once.
        record("on time, radio 0 ms") { _, _ -> }
        // 2. The radio never answers: every tick waits the full 2 s limit.
        record("radio hangs at every tick (2 s limit)") { _, _ -> delay(10_000) }
        // 3. The radio is slow only at the last tick, and suspends (the limit holds).
        record("radio hangs at the last tick only (2 s limit)") { _, n -> if (n == 3_599) delay(10_000) }
        // 4. A call inside the last tick blocks its thread for 5.1 s (a binder call does
        //    not suspend, so the 2 s limit cannot cut it).
        record("a blocking call of 5.1 s inside the last tick") { c, n -> if (n == 3_599) c.skew += 5_100 }
        // 5. The same with 4.9 s: still inside the limit.
        record("a blocking call of 4.9 s inside the last tick") { c, n -> if (n == 3_599) c.skew += 4_900 }
        // 6. The last tick wakes 4.95 s late (no free thread, a frozen process) and its
        //    radio call takes 200 ms; the first tick's took 100 ms.
        record("last tick wakes 4.95 s late, radio 200 ms (first tick 100 ms)", lateWake = 17_994_999L to 4_950L) { _, n ->
            delay(if (n == 0) 100 else if (n == 3_599) 200 else 0)
        }
        // 7. A stall of 10 minutes that ends 150 ms before the limit, radio 200 ms.
        record("a 10 min stall that ends 150 ms before 5 h, radio 200 ms", lateWake = 17_399_999L to 599_850L) { _, n ->
            delay(if (n == 0) 0 else 200)
        }
    }
}
