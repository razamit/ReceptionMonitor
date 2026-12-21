package com.rzailabs.receptionmonitor.recorder.radio

import com.rzailabs.receptionmonitor.model.Transport
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.atomic.AtomicInteger

/**
 * Fake telephony layer. Cell requests either answer at once with [immediate] or wait in
 * [pending] until the test answers them, from any thread. Every listener registration
 * is kept, so a test can push events through an old one after the sampler moved on.
 */
class FakeTelephonyPort : TelephonyPort {

    @Volatile var dataSub: Int = 1
    @Volatile var transport: Transport = Transport.CELLULAR
    @Volatile var immediate: CellResult? = null
    @Volatile var throwOnRequest: RuntimeException? = null
    @Volatile var throwOnIdentity: RuntimeException? = null
    val identities = HashMap<Int, NetworkIdentityRaw>()

    val requests = AtomicInteger()
    val requestSubs = CopyOnWriteArrayList<Int>()
    val pending = CopyOnWriteArrayList<(CellResult) -> Unit>()
    val registrations = CopyOnWriteArrayList<Registration>()
    /** Listener kinds the fake platform refuses, as a vendor might. */
    val refuse: MutableSet<ListenerKind> = java.util.concurrent.ConcurrentHashMap.newKeySet()

    class Registration(val subId: Int, val sink: TelephonyEventSink, val kinds: Set<ListenerKind>) {
        @Volatile var closed = false
    }

    val active: List<Registration> get() = registrations.filter { !it.closed }

    override fun dataSubscriptionId(): Int = dataSub

    override fun networkIdentity(subId: Int): NetworkIdentityRaw {
        throwOnIdentity?.let { throw it }
        return identities[subId] ?: NetworkIdentityRaw()
    }

    override fun requestCellInfo(subId: Int, onResult: (CellResult) -> Unit) {
        throwOnRequest?.let { throw it }
        requests.incrementAndGet()
        requestSubs += subId
        val answer = immediate
        if (answer != null) onResult(answer) else pending += onResult
    }

    override fun listen(subId: Int, sink: TelephonyEventSink, kinds: Set<ListenerKind>): ListenerRegistration {
        val refused = kinds.filter { it in refuse }.associateWith { "SecurityException" }
        val registration = Registration(subId, sink, kinds - refused.keys)
        registrations += registration
        return ListenerRegistration(refused) { registration.closed = true }
    }

    override fun defaultTransport(): Transport = transport

    /** Answers the oldest unanswered request. */
    fun answerNext(result: CellResult) {
        val callback = pending.removeAt(0)
        callback(result)
    }

    fun sink(): TelephonyEventSink = active.single().sink
}

/** Cells for tests. Times are on the same clock as the sampler's. */
object Cells {
    fun lte(
        timestampMs: Long?,
        role: CellRole = CellRole.PRIMARY,
        rsrp: Int? = -104,
        rsrq: Int? = -13,
        pci: Int? = 211,
    ) = CellSnapshot(
        rat = CellRat.LTE, role = role, cellId = 123456789, pci = pci, tac = 31042, arfcn = 1850,
        band = 3, bandwidthKhz = 20000, rsrp = rsrp, rsrq = rsrq, rssi = -75, sinr = 4, cqi = 9,
        timingAdvance = 12, timestampMs = timestampMs,
    )

    fun nr(timestampMs: Long?, role: CellRole = CellRole.SECONDARY) = CellSnapshot(
        rat = CellRat.NR, role = role, cellId = 68_000_000_001, pci = 500, tac = 31042, arfcn = 636_666,
        band = 78, ssRsrp = -98, ssRsrq = -11, ssSinr = 7, timingAdvance = 40, timestampMs = timestampMs,
    )

    fun neighbour(timestampMs: Long?, pci: Int = 300) =
        CellSnapshot(CellRat.LTE, CellRole.NEIGHBOUR, pci = pci, rsrp = -115, timestampMs = timestampMs)
}
