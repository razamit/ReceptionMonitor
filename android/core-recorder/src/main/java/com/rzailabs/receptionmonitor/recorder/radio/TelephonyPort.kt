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
     * Registers the signal strength, service state, data connection and display info
     * listeners for [subId]. The platform sends the current values right after. Close the
     * result to unregister. Listeners the platform refuses are left out.
     */
    fun listen(subId: Int, sink: TelephonyEventSink): AutoCloseable

    /** The phone's default network right now. */
    fun defaultTransport(): Transport

    companion object {
        /** SubscriptionManager.DEFAULT_SUBSCRIPTION_ID. */
        const val DEFAULT_SUBSCRIPTION = Int.MAX_VALUE
    }
}
