package com.rzailabs.receptionmonitor.recorder.radio

import com.rzailabs.receptionmonitor.model.NetworkIdentity
import com.rzailabs.receptionmonitor.recorder.clock.RecorderClock
import com.rzailabs.receptionmonitor.recorder.readings.RadioSample
import com.rzailabs.receptionmonitor.recorder.readings.RadioSampler
import kotlin.coroutines.cancellation.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

/**
 * The radio sampler of plan section 3 (W10). Per recording: [start] registers the
 * listeners on the data SIM, [sample] runs once per tick, [stop] unregisters.
 *
 * At each tick it checks which SIM carries data (the rider can switch it mid-ride; the
 * listeners then move to the new SIM and all old values are dropped), asks for fresh
 * cell info through the [CellInfoPacer], reads the default network, and builds the
 * reading with [RadioReadingBuilder] and the network identity of the data SIM, with the
 * operator name cleaned by HeaderText (ticket 0004). The identity does not depend on the
 * reading: a tick whose radio counts as not read keeps it.
 *
 * Listeners are registered one by one. One the platform refuses is counted
 * ([listenerRefusals], [refusedListeners]), logged by the port, and tried again on a
 * later tick, at most once per [RadioSamplerConfig.listenerRetryMs]; the rest keep
 * working meanwhile.
 *
 * Threads: listener callbacks run on the port's listener thread and only touch the
 * [ListenerStateHolder]. [start], [sample] and [stop] are serialised by [mutex], so a
 * rebind never runs beside a tick. A failure inside a tick gives a tick without radio
 * values (null), never an exception into the tick loop.
 */
class TelephonyRadioSampler(
    private val port: TelephonyPort,
    private val clock: RecorderClock,
    private val config: RadioSamplerConfig = RadioSamplerConfig(),
    private val io: CoroutineDispatcher = Dispatchers.IO,
) : RadioSampler {

    private val mutex = Mutex()
    private val listeners = ListenerStateHolder()
    private val pacer = CellInfoPacer(port, clock, config)
    private var boundSubId: Int? = null
    private var generation = 0
    private val registrations = ArrayList<ListenerRegistration>()
    private var missing: Set<ListenerKind> = emptySet()
    private var lastListenMs = 0L

    /** Cell info requests sent, answered and failed, for the device check. */
    val cellRequestStats: Triple<Long, Long, Long> get() = Triple(pacer.requestsSent, pacer.answers, pacer.failures)

    /**
     * Listener refusals counted since this sampler was made (each retry that is refused
     * again counts once more), for the device check beside [cellRequestStats].
     */
    @Volatile
    var listenerRefusals = 0L
        private set

    /** Listeners refused at the last attempt and not registered now. */
    @Volatile
    var refusedListeners: Set<ListenerKind> = emptySet()
        private set

    override suspend fun start() = mutex.withLock {
        withContext(io) { guarded { bindTo(port.dataSubscriptionId()) } }
        Unit
    }

    override suspend fun sample(): RadioSample? = mutex.withLock {
        withContext(io) {
            guarded {
                val subId = port.dataSubscriptionId()
                if (subId != boundSubId) bindTo(subId) else retryRefused(subId)
                val cells = pacer.fresh(subId)
                val transport = port.defaultTransport()
                val radio = RadioReadingBuilder.build(cells, listeners.current(), transport, clock.elapsedMs(), config)
                RadioSample(radio, identity(subId))
            }
        }
    }

    override suspend fun stop() = withContext(NonCancellable) {
        mutex.withLock { guarded { unbind() } }
        Unit
    }

    private fun identity(subId: Int): NetworkIdentity {
        val raw = port.networkIdentity(subId)
        return NetworkIdentity.cleaned(
            operatorMccmnc = raw.operatorNumeric?.trim()?.takeIf { it.isNotEmpty() },
            rawOperatorName = raw.operatorName,
            simMccmnc = raw.simOperator?.trim()?.takeIf { it.isNotEmpty() },
            roaming = raw.roaming,
            multiSim = raw.readySimCount?.let { it >= 2 },
        )
    }

    private fun bindTo(subId: Int) {
        unbind()
        generation = listeners.reset()
        boundSubId = subId
        register(subId, ListenerKind.entries.toSet())
    }

    /** Tries the refused listeners again, at most once per listenerRetryMs. */
    private fun retryRefused(subId: Int) {
        if (missing.isEmpty() || clock.elapsedMs() - lastListenMs < config.listenerRetryMs) return
        register(subId, missing)
    }

    private fun register(subId: Int, kinds: Set<ListenerKind>) {
        lastListenMs = clock.elapsedMs()
        missing = kinds // stays so when listen fails as a whole, and is tried again later
        val registration = port.listen(subId, listeners.sinkFor(generation), kinds)
        registrations += registration
        missing = registration.refused.keys.toSet()
        refusedListeners = missing
        listenerRefusals += registration.refused.size
    }

    private fun unbind() {
        val old = registrations.toList()
        registrations.clear()
        missing = emptySet()
        refusedListeners = emptySet()
        boundSubId = null
        listeners.reset()
        pacer.reset()
        old.forEach { runCatching { it.close() } }
    }

    private inline fun <T> guarded(block: () -> T): T? = try {
        block()
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        null
    }
}
