package com.rzailabs.receptionmonitor.nettest.budget

/**
 * Counts the bytes the active tests move and enforces the hard cap (plan section 3).
 * Same rules as the iPhone app (W20, `BudgetManager.swift`):
 *
 * - The cap is checked over a rolling window: the bytes of tests that ended in the last
 *   3,600 s of monotonic time.
 * - A throughput test starts only when the bytes in the window plus its planned bytes
 *   ([plannedThroughputBytes]) stay within the cap.
 * - Probes are never stopped by the cap, but their bytes count.
 * - Bytes are wire bytes: request and response heads plus bodies. TLS records and TCP
 *   or IP overhead are not counted.
 *
 * One test runs at a time, so a test's bytes are recorded when it ends. Thread safe: the
 * tests run on IO threads, the tick loop reads the total.
 */
class BudgetManager(private val capBytesPerHour: Long) {
    init {
        require(capBytesPerHour > 0) { "cap must be positive" }
    }

    private class Entry(val atMs: Long, val bytes: Long)

    private val lock = Any()
    private val entries = ArrayDeque<Entry>()
    private var totalBytes = 0L

    /** Records the bytes of a test that ended at [atMs] (monotonic). */
    fun record(atMs: Long, bytes: Long) = synchronized(lock) {
        if (bytes <= 0) return@synchronized
        entries.addLast(Entry(atMs, bytes))
        totalBytes += bytes
        while (entries.isNotEmpty() && entries.first().atMs <= atMs - WINDOW_MS) entries.removeFirst()
    }

    /** Bytes of tests that ended in the window (atMs - 3,600 s, atMs]. */
    fun usedInWindow(atMs: Long): Long = synchronized(lock) {
        entries.sumOf { if (it.atMs > atMs - WINDOW_MS && it.atMs <= atMs) it.bytes else 0L }
    }

    /** True when a test of [plannedBytes] may start at [atMs]. */
    fun allows(plannedBytes: Long, atMs: Long): Boolean = usedInWindow(atMs) + plannedBytes <= capBytesPerHour

    /** Bytes of all recorded tests since the start. */
    fun totalBytes(): Long = synchronized(lock) { totalBytes }

    companion object {
        const val WINDOW_MS = 3_600_000L

        /** Allowance per request for the request and response heads of a throughput test. */
        const val HEAD_ALLOWANCE_BYTES = 1_024L

        /** The bytes a throughput test of this profile may move: download, upload and heads. */
        fun plannedThroughputBytes(params: BudgetParams): Long =
            params.downBytes.toLong() + params.upBytes + 2 * HEAD_ALLOWANCE_BYTES
    }
}
