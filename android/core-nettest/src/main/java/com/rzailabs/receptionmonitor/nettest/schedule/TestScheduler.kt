package com.rzailabs.receptionmonitor.nettest.schedule

import com.rzailabs.receptionmonitor.nettest.budget.BudgetParams

enum class TestKind { PROBE, THROUGHPUT }

/**
 * When the next active test is due (plan section 3). Pure state on the monotonic clock.
 * Same rules as the iPhone app (W20, `ActiveTestSchedule.swift`):
 *
 * - Probes are due at start, start + every, start + 2 x every, ... (15 s light, 10 s
 *   detailed). Throughput slots on their own grid from start + [firstThroughputDelayMs]
 *   (0 by default, as on iOS), every 300 s light or 240 s detailed.
 * - One test runs at a time, so a throughput test never loads the line under a probe.
 *   When both are due, the probe goes first.
 * - A test that could not start on time (another one was running, or the process was
 *   frozen) runs once as soon as it can; missed slots are not caught up. The next one is
 *   due at the first grid point after the moment it started.
 * - A throughput slot whose test is not allowed (battery, roaming, budget) is skipped,
 *   not retried; the next chance is the next slot.
 */
class TestScheduler(
    private val params: BudgetParams,
    private val startMs: Long,
    private val firstThroughputDelayMs: Long = 0,
) {
    init {
        require(firstThroughputDelayMs >= 0) { "first throughput delay must not be negative" }
    }

    private var nextProbeAt = startMs
    private var nextThroughputAt = startMs + firstThroughputDelayMs

    /** Monotonic time at which the next test is due (may be in the past). */
    fun nextDueAt(): Long = minOf(nextProbeAt, nextThroughputAt)

    /** The test to run now, or null when none is due at [nowMs]. */
    fun due(nowMs: Long): TestKind? = when {
        nextProbeAt <= nowMs -> TestKind.PROBE
        nextThroughputAt <= nowMs -> TestKind.THROUGHPUT
        else -> null
    }

    /** Call when a test of [kind] starts at [nowMs]; for throughput also when its slot is skipped. */
    fun started(kind: TestKind, nowMs: Long) {
        when (kind) {
            TestKind.PROBE -> nextProbeAt = nextSlot(startMs, params.probeEveryMs, nowMs)
            TestKind.THROUGHPUT ->
                nextThroughputAt = nextSlot(startMs + firstThroughputDelayMs, params.throughputEveryMs, nowMs)
        }
    }

    /**
     * The grid point of [kind] at or before [nowMs]: the slot a test starting at [nowMs]
     * belongs to. A test that started late still belongs to the slot it was late for.
     */
    fun slotStart(kind: TestKind, nowMs: Long): Long = when (kind) {
        TestKind.PROBE -> slotAtOrBefore(startMs, params.probeEveryMs, nowMs)
        TestKind.THROUGHPUT -> slotAtOrBefore(startMs + firstThroughputDelayMs, params.throughputEveryMs, nowMs)
    }

    companion object {
        internal fun slotAtOrBefore(origin: Long, every: Long, atMs: Long): Long {
            require(every > 0) { "interval must be positive" }
            if (atMs < origin) return origin
            return origin + (atMs - origin) / every * every
        }

        /** The first slot origin + k * every (k >= 0) that is strictly after [afterMs]. */
        internal fun nextSlot(origin: Long, every: Long, afterMs: Long): Long {
            require(every > 0) { "interval must be positive" }
            if (afterMs < origin) return origin
            val k = (afterMs - origin) / every + 1
            return origin + k * every
        }
    }
}
