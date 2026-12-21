package com.rzailabs.receptionmonitor.recorder.radio

import com.rzailabs.receptionmonitor.recorder.clock.RecorderClock
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.withTimeoutOrNull

/** Timing of the radio sampler. */
data class RadioSamplerConfig(
    /** How long a tick waits for a fresh cell info answer before it uses the newest one. */
    val cellWaitMs: Long = 1_500,
    /** No new request sooner than this after the last one, so ticks never stack requests. */
    val minRequestIntervalMs: Long = 4_000,
    /** An unanswered request older than this counts as lost and a new one may go out. */
    val lostAfterMs: Long = 10_000,
)

/**
 * Paces requestCellInfoUpdate. The platform rate-limits refreshes and gives no
 * interval (routes report section 1), so the pacer keeps at most one request in flight,
 * sends none sooner than [RadioSamplerConfig.minRequestIntervalMs] after the last, and
 * waits at most [RadioSamplerConfig.cellWaitMs] for an answer. A late answer still
 * becomes the newest cell set for the next tick. The cell timestamps tell how old the
 * data really is (cell_info_age_ms).
 *
 * Thread safety: answers arrive on platform threads, [fresh] runs on the tick. All
 * state is guarded by [lock]; the port is called outside it, since it may answer at
 * once on the calling thread. Each request carries a sequence number and the
 * generation it was sent in: an answer older than the one already kept, or from
 * before [reset] (another data SIM), is dropped.
 */
class CellInfoPacer(
    private val port: TelephonyPort,
    private val clock: RecorderClock,
    private val config: RadioSamplerConfig = RadioSamplerConfig(),
) {
    private val lock = Any()
    private var generation = 0
    private var nextSeq = 0L
    private var keptSeq = -1L
    private var inFlight: CompletableDeferred<Unit>? = null
    private var inFlightSinceMs = 0L
    private var lastRequestMs: Long? = null
    private var latest: CellSet? = null

    /** Counters for the report and the device check. */
    @Volatile
    var requestsSent = 0L
        private set
    @Volatile
    var answers = 0L
        private set
    @Volatile
    var failures = 0L
        private set

    /** Forgets everything; answers to requests sent before are dropped. */
    fun reset() {
        val pending = synchronized(lock) {
            generation++
            lastRequestMs = null
            latest = null
            inFlight.also { inFlight = null }
        }
        pending?.complete(Unit)
    }

    /** The newest cell set after asking for a fresh one when the pacing allows. */
    suspend fun fresh(subId: Int): CellSet? {
        var send: Request? = null
        val waitFor: CompletableDeferred<Unit>? = synchronized(lock) {
            val now = clock.elapsedMs()
            val current = inFlight
            val last = lastRequestMs
            when {
                current != null && now - inFlightSinceMs < config.lostAfterMs -> current
                current == null && last != null && now - last < config.minRequestIntervalMs -> null
                else -> {
                    val done = CompletableDeferred<Unit>()
                    inFlight = done
                    inFlightSinceMs = now
                    lastRequestMs = now
                    requestsSent++
                    send = Request(nextSeq++, generation, done)
                    done
                }
            }
        }
        send?.let { request ->
            try {
                port.requestCellInfo(subId) { result -> onResult(request, result) }
            } catch (e: Exception) {
                // SecurityException when location was revoked, or a vendor failure.
                onResult(request, CellResult.Failed(e.javaClass.simpleName))
            }
        }
        if (waitFor != null) withTimeoutOrNull(config.cellWaitMs) { waitFor.await() }
        return synchronized(lock) { latest }
    }

    private fun onResult(request: Request, result: CellResult) {
        synchronized(lock) {
            if (request.generation == generation) {
                when (result) {
                    is CellResult.Cells -> {
                        answers++
                        if (request.seq > keptSeq) {
                            keptSeq = request.seq
                            latest = CellSet(result.cells, clock.elapsedMs())
                        }
                    }
                    is CellResult.Failed -> failures++
                }
                if (inFlight === request.done) inFlight = null
            }
        }
        request.done.complete(Unit)
    }

    private class Request(val seq: Long, val generation: Int, val done: CompletableDeferred<Unit>)
}
