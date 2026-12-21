package com.rzailabs.receptionmonitor.nettest.budget

import java.util.Random
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class BudgetManagerTest {
    private val window = BudgetManager.WINDOW_MS

    @Test
    fun plannedBytesAreBothBodiesAndTwoHeadAllowances() {
        assertEquals(1_048_576L + 262_144 + 2_048, BudgetManager.plannedThroughputBytes(BudgetParams.LIGHT))
        assertEquals(4_194_304L + 1_048_576 + 2_048, BudgetManager.plannedThroughputBytes(BudgetParams.DETAILED))
    }

    @Test
    fun probesAreCountedEvenPastTheCap() {
        val b = BudgetManager(capBytesPerHour = 1_000)
        repeat(5) { b.record(it * 1_000L, 400) }
        assertEquals(2_000, b.usedInWindow(5_000))
        assertEquals(2_000, b.totalBytes())
        assertFalse(b.allows(0, 5_000))
    }

    @Test
    fun aTestFitsExactlyAtTheCapAndNotOneByteMore() {
        val b = BudgetManager(capBytesPerHour = 1_000)
        b.record(0, 400)
        assertTrue(b.allows(600, 1))
        assertFalse(b.allows(601, 1))
    }

    @Test
    fun bytesLeaveTheWindowExactlyOneHourAfterTheTestEnded() {
        val b = BudgetManager(capBytesPerHour = 1_000)
        b.record(10_000, 900)
        assertFalse(b.allows(200, 10_000 + window - 1))
        assertTrue(b.allows(1_000, 10_000 + window))
        assertEquals(0, b.usedInWindow(10_000 + window))
        assertEquals(900, b.totalBytes())
    }

    @Test
    fun theWindowRollsInsteadOfResettingOnTheHour() {
        val b = BudgetManager(capBytesPerHour = 1_000)
        b.record(3_000_000, 600)
        b.record(3_500_000, 300)
        // At 3,700 s both are still inside the last hour.
        assertFalse(b.allows(200, 3_700_000))
        // At 6,600.001 s the first one has left.
        assertTrue(b.allows(600, 6_600_001))
        assertFalse(b.allows(701, 6_600_001))
    }

    @Test
    fun zeroAndNegativeCountsAreIgnored() {
        val b = BudgetManager(capBytesPerHour = 1_000)
        b.record(0, -50)
        b.record(1, 0)
        assertEquals(0, b.usedInWindow(2))
        assertEquals(0, b.totalBytes())
    }

    @Test
    fun threeHoursOfEachFullScheduleFit() {
        for (p in listOf(BudgetParams.LIGHT, BudgetParams.DETAILED)) {
            val b = BudgetManager(p.hardCapBytesPerHour)
            val planned = BudgetManager.plannedThroughputBytes(p)
            var probeAt = 0L
            var testAt = 0L
            var tests = 0
            val end = 3 * window
            while (probeAt < end || testAt < end) {
                if (probeAt <= testAt && probeAt < end) {
                    b.record(probeAt, 300)
                    probeAt += p.probeEveryMs
                } else {
                    // Instant tests, as in the iPhone app's check of the same rule.
                    assertTrue("${p.profile} test at ${testAt / 1000} s", b.allows(planned, testAt))
                    b.record(testAt, planned)
                    tests++
                    testAt += p.throughputEveryMs
                }
            }
            assertEquals(3 * 3_600 / p.throughputEveryS, tests)
        }
    }

    @Test
    fun equalsAPlainListModelOnRandomSteps() {
        for (seed in 1L..5L) {
            val rnd = Random(seed)
            val cap = 1L + rnd.nextInt(50_000)
            val b = BudgetManager(cap)
            val model = mutableListOf<Pair<Long, Long>>()
            var now = 0L
            repeat(10_000) {
                now += rnd.nextInt(600_000)
                if (rnd.nextBoolean()) {
                    val bytes = rnd.nextInt(20_000).toLong() - 1_000
                    b.record(now, bytes)
                    if (bytes > 0) model += now to bytes
                } else {
                    val planned = rnd.nextInt(30_000).toLong()
                    val used = model.filter { it.first > now - window && it.first <= now }.sumOf { it.second }
                    assertEquals("seed $seed", used, b.usedInWindow(now))
                    assertEquals("seed $seed", used + planned <= cap, b.allows(planned, now))
                }
            }
            assertEquals(model.sumOf { it.second }, b.totalBytes())
        }
    }
}
