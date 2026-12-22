package com.rzailabs.receptionmonitor.upload.queue

/** Seconds for retry times and keep ages. A wall clock change does not move it. */
fun interface QueueClock {
    fun nowS(): Long
}

/** Where [MonotonicQueueClock] keeps its anchor between process starts. */
interface ClockAnchorStore {
    fun load(): ClockAnchor?
    fun save(anchor: ClockAnchor)
}

/** Queue time [queueMs] was read at monotonic [elapsedMs] and wall [wallMs] in boot [boot]. */
data class ClockAnchor(val queueMs: Long, val elapsedMs: Long, val wallMs: Long, val boot: Int?)

/**
 * Queue time that survives app kills and reboots and ignores wall clock changes while
 * the phone runs (the model's "clock jumps change nothing").
 *
 * Within one boot it advances with the monotonic clock that counts deep sleep
 * (elapsedRealtime). Across a reboot the monotonic clock restarts, so the time since the
 * last reading is taken from the wall clock, never negative. The wall clock cannot tell a
 * phone that was off from a clock that was set ahead before the reboot, so at most
 * [MAX_OFF_MS] plus the uptime of the new boot counts. A day covers the queue's longest
 * retry step. A phone that was off for longer keeps its rides for longer than the 30 and
 * 14 day limits say, but a clock correction never gives up fresh rides.
 */
class MonotonicQueueClock(
    private val anchors: ClockAnchorStore,
    private val elapsedMs: () -> Long,
    private val wallMs: () -> Long,
    private val bootCount: () -> Int?,
) : QueueClock {

    @Synchronized
    override fun nowS(): Long {
        val e = elapsedMs()
        val w = wallMs()
        val b = bootCount()
        val a = anchors.load()
        val q = when {
            a == null -> w
            sameBoot(a, b, e) -> a.queueMs + (e - a.elapsedMs)
            else -> a.queueMs + (w - a.wallMs).coerceIn(0L, MAX_OFF_MS + e)
        }
        anchors.save(ClockAnchor(q, e, w, b))
        return Math.floorDiv(q, 1000L)
    }

    private fun sameBoot(a: ClockAnchor, boot: Int?, e: Long): Boolean =
        e >= a.elapsedMs && (a.boot == null || boot == null || a.boot == boot)

    companion object {
        /** The most that one reboot adds for the time the phone was off. */
        const val MAX_OFF_MS = 86_400_000L
    }

    class InMemoryAnchors : ClockAnchorStore {
        private var a: ClockAnchor? = null
        override fun load() = a
        override fun save(anchor: ClockAnchor) { a = anchor }
    }
}
