package com.rzailabs.receptionmonitor.recorder.radio

import com.rzailabs.receptionmonitor.model.Transport

/**
 * The telephony layer the radio sampler reads, as a seam: [AndroidTelephonyPort] on a
 * phone, a fake in tests. Calls may come from any thread. No call needs READ_PHONE_STATE.
 */
interface TelephonyPort {

    /** The SIM that carries mobile data, or [DEFAULT_SUBSCRIPTION] when there is none. */
    fun dataSubscriptionId(): Int

    /** Operator, SIM operator, roaming and the SIM count. Never throws. */
    fun networkIdentity(subId: Int): NetworkIdentityRaw

    /**
     * Asks the modem for fresh cell info of [subId] (requestCellInfoUpdate). The answer
     * comes once through [onResult], on any thread, possibly late or never. May also
     * answer before it returns.
     */
    fun requestCellInfo(subId: Int, onResult: (CellResult) -> Unit)

    /**
     * Registers the listeners of [kinds] for [subId], each on its own, so a refusal costs
     * only that listener. The platform sends the current values right after. Close the
     * result to unregister. Refused listeners are named in [ListenerRegistration.refused]
     * so the caller can count them and try again later. Never throws.
     */
    fun listen(
        subId: Int,
        sink: TelephonyEventSink,
        kinds: Set<ListenerKind> = ListenerKind.entries.toSet(),
    ): ListenerRegistration

    /** The phone's default network right now. */
    fun defaultTransport(): Transport

    companion object {
        /** SubscriptionManager.DEFAULT_SUBSCRIPTION_ID. */
        const val DEFAULT_SUBSCRIPTION = Int.MAX_VALUE
    }
}

/** The listeners the sampler registers. */
enum class ListenerKind { SIGNAL, SERVICE, DATA, DISPLAY }

/** What [TelephonyPort.listen] registered. Close it to unregister those listeners. */
class ListenerRegistration(
    /** Listeners the platform refused, with the reason (usually the exception class). */
    val refused: Map<ListenerKind, String>,
    private val unregister: () -> Unit,
) : AutoCloseable {
    override fun close() = unregister()

    companion object {
        /**
         * Registers each kind through [register] and collects what it returns. A kind whose
         * [register] throws is refused with the exception's class name; the others go on.
         * [register] returns null for a kind this Android version does not have.
         */
        fun each(kinds: Set<ListenerKind>, register: (ListenerKind) -> AutoCloseable?): ListenerRegistration {
            val closers = ArrayList<AutoCloseable>()
            val refused = LinkedHashMap<ListenerKind, String>()
            for (kind in kinds) {
                try {
                    register(kind)?.let(closers::add)
                } catch (e: RuntimeException) {
                    refused[kind] = e.javaClass.simpleName
                }
            }
            return ListenerRegistration(refused) {
                closers.forEach { closer -> runCatching { closer.close() } }
            }
        }
    }
}
