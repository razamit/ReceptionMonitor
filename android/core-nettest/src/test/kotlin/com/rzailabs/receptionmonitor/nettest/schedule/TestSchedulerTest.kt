package com.rzailabs.receptionmonitor.nettest.schedule

import com.rzailabs.receptionmonitor.nettest.budget.BudgetParams
import java.util.Random
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TestSchedulerTest {

    @Test
    fun nextSlotIsTheFirstGridPointStrictlyAfter() {
        assertEquals(100L, TestScheduler.nextSlot(100, 10, 50))
        assertEquals(110L, TestScheduler.nextSlot(100, 10, 100))
        assertEquals(110L, TestScheduler.nextSlot(100, 10, 109))
        assertEquals(120L, TestScheduler.nextSlot(100, 10, 110))
    }

    @Test
    fun atTheStartTheProbeGoesFirstThenTheThroughputTest() {
        val s = TestScheduler(BudgetParams.LIGHT, startMs = 1_000)
        assertEquals(TestKind.PROBE, s.due(1_000))
        s.started(TestKind.PROBE, 1_000)
        assertEquals(TestKind.THROUGHPUT, s.due(1_100))
        s.started(TestKind.THROUGHPUT, 1_100)
        assertEquals(16_000L, s.nextDueAt())
        assertNull(s.due(15_999))
    }

    @Test
    fun instantTestsFollowTheGridExactly() {
        for ((p, probes, tests) in listOf(Triple(BudgetParams.LIGHT, 240, 12), Triple(BudgetParams.DETAILED, 360, 15))) {
            val log = simulate(p, 3_600_000) { 0 }
            assertEquals(probes, log.count { it.first == TestKind.PROBE })
            assertEquals(tests, log.count { it.first == TestKind.THROUGHPUT })
            log.forEach { (kind, at) ->
                val every = if (kind == TestKind.PROBE) p.probeEveryMs else p.throughputEveryMs
                assertEquals(0L, at % every)
            }
        }
    }

    @Test
    fun aLongTestDelaysTheProbeOnceAndTheNextIsOnTheGrid() {
        // Same case as the iPhone app: a 16 s test delays the 10 s probe to 16 s, and the
        // next probe is at 20 s.
        val s = TestScheduler(BudgetParams.DETAILED, startMs = 0)
        s.started(TestKind.PROBE, 0)
        s.started(TestKind.THROUGHPUT, 0)
        assertEquals(TestKind.PROBE, s.due(16_000))
        s.started(TestKind.PROBE, 16_000)
        assertEquals(20_000L, s.nextDueAt())
    }

    @Test
    fun aLateWakeRunsOneProbeAndDoesNotCatchUp() {
        val s = TestScheduler(BudgetParams.LIGHT, startMs = 0)
        s.started(TestKind.PROBE, 0)
        s.started(TestKind.THROUGHPUT, 0)
        // The process froze for ten minutes.
        assertEquals(TestKind.PROBE, s.due(600_500))
        s.started(TestKind.PROBE, 600_500)
        assertEquals(TestKind.THROUGHPUT, s.due(600_600))
        s.started(TestKind.THROUGHPUT, 600_600)
        assertEquals(615_000L, s.nextDueAt())
        assertNull(s.due(614_999))
        s.started(TestKind.PROBE, 615_000)
        assertEquals(630_000L, s.nextDueAt())
    }

    @Test
    fun aSkippedSlotIsNotRetried() {
        val s = TestScheduler(BudgetParams.LIGHT, startMs = 0)
        s.started(TestKind.PROBE, 0)
        s.started(TestKind.THROUGHPUT, 0) // skipped by the caller, slot used
        var now = 0L
        while (now < 299_999) {
            now = s.nextDueAt()
            if (now >= 300_000) break
            assertEquals(TestKind.PROBE, s.due(now))
            s.started(TestKind.PROBE, now)
        }
        assertEquals(TestKind.PROBE, s.due(300_000))
        s.started(TestKind.PROBE, 300_000)
        assertEquals(TestKind.THROUGHPUT, s.due(300_000))
    }

    @Test
    fun aFirstThroughputDelayShiftsTheThroughputGrid() {
        val s = TestScheduler(BudgetParams.LIGHT, startMs = 0, firstThroughputDelayMs = 30_000)
        s.started(TestKind.PROBE, 0)
        assertEquals(15_000L, s.nextDueAt())
        s.started(TestKind.PROBE, 15_000)
        s.started(TestKind.PROBE, 30_000)
        assertEquals(TestKind.THROUGHPUT, s.due(30_000))
        s.started(TestKind.THROUGHPUT, 30_100)
        assertEquals(330_000L, TestScheduler.nextSlot(30_000, 300_000, 30_100))
    }

    @Test
    fun equalsAGridModelOnRandomSteps() {
        for (seed in 1L..4L) {
            val rnd = Random(seed)
            val p = if (seed % 2 == 0L) BudgetParams.LIGHT else BudgetParams.DETAILED
            val start = rnd.nextInt(1_000_000).toLong()
            val s = TestScheduler(p, start)
            var probeAt = start
            var tpAt = start
            var now = start
            repeat(12_000) {
                now += rnd.nextInt(40_000)
                val expected = when {
                    probeAt <= now -> TestKind.PROBE
                    tpAt <= now -> TestKind.THROUGHPUT
                    else -> null
                }
                assertEquals("seed $seed", expected, s.due(now))
                assertEquals(minOf(probeAt, tpAt), s.nextDueAt())
                when (expected) {
                    TestKind.PROBE -> {
                        s.started(TestKind.PROBE, now)
                        probeAt = start + ((now - start) / p.probeEveryMs + 1) * p.probeEveryMs
                    }
                    TestKind.THROUGHPUT -> {
                        s.started(TestKind.THROUGHPUT, now)
                        tpAt = start + ((now - start) / p.throughputEveryMs + 1) * p.throughputEveryMs
                    }
                    null -> Unit
                }
                assertTrue(s.nextDueAt() > now || s.due(now) != null)
            }
        }
    }

    /** Runs the scheduler with test durations from [durationMs]; returns each test's start. */
    private fun simulate(p: BudgetParams, untilMs: Long, durationMs: (TestKind) -> Long): List<Pair<TestKind, Long>> {
        val s = TestScheduler(p, startMs = 0)
        val log = mutableListOf<Pair<TestKind, Long>>()
        var now = 0L
        while (true) {
            now = maxOf(now, s.nextDueAt())
            if (now >= untilMs) break
            val kind = s.due(now)!!
            log += kind to now
            s.started(kind, now)
            now += durationMs(kind)
        }
        return log
    }
}
