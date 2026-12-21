package com.rzailabs.receptionmonitor.nettest

import com.rzailabs.receptionmonitor.model.ProbeReading
import com.rzailabs.receptionmonitor.model.ThroughputReading
import com.rzailabs.receptionmonitor.nettest.budget.BudgetParams
import com.rzailabs.receptionmonitor.nettest.http.ProbeOutcome
import com.rzailabs.receptionmonitor.nettest.http.Prober
import com.rzailabs.receptionmonitor.nettest.http.ThroughputOutcome
import com.rzailabs.receptionmonitor.nettest.http.ThroughputTester
import com.rzailabs.receptionmonitor.nettest.net.BoundNetwork
import com.rzailabs.receptionmonitor.nettest.net.NetworkBinding
import java.net.InetAddress
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.atomic.AtomicInteger
import javax.net.SocketFactory
import kotlinx.coroutines.delay

class FakeNetwork(override val roaming: Boolean? = false, override val key: Any = Any()) : BoundNetwork {
    override val socketFactory: SocketFactory = SocketFactory.getDefault()
    override fun lookup(host: String): List<InetAddress> = InetAddress.getAllByName(host).toList()
}

class FakeBinding(@Volatile var network: BoundNetwork? = FakeNetwork()) : NetworkBinding {
    val acquired = AtomicInteger()
    val released = AtomicInteger()
    override fun acquire() {
        acquired.incrementAndGet()
    }
    override fun release() {
        released.incrementAndGet()
    }
    override fun current(): BoundNetwork? = network
    override suspend fun await(timeoutMs: Long): BoundNetwork? = network
}

/** A probe that takes [durationMs] of (virtual) time and logs when it started. */
class FakeProber(
    private val now: () -> Long,
    private val durationMs: Long = 100,
    private val wireBytes: Long = 400,
    var fail: Throwable? = null,
) : Prober {
    val starts = CopyOnWriteArrayList<Long>()
    override suspend fun probe(timeoutMs: Long): ProbeOutcome {
        starts += now()
        delay(durationMs)
        fail?.let { throw it }
        return ProbeOutcome(ProbeReading(probeOk = true, latencyMs = starts.size.toDouble(), connReused = true), wireBytes)
    }
}

class FakeThroughput(
    private val now: () -> Long,
    private val durationMs: Long = 6_000,
    private val wireBytes: Long = 1_000,
) : ThroughputTester {
    val starts = CopyOnWriteArrayList<Long>()
    val finished = AtomicInteger()
    override suspend fun run(params: BudgetParams): ThroughputOutcome {
        starts += now()
        delay(durationMs)
        finished.incrementAndGet()
        return ThroughputOutcome(ThroughputReading(downBytes = starts.size, downKbps = 1.0), wireBytes)
    }
}
