package com.rzailabs.receptionmonitor.nettest

import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.model.ProbeReading
import com.rzailabs.receptionmonitor.model.ThroughputReading
import com.rzailabs.receptionmonitor.nettest.budget.BudgetManager
import com.rzailabs.receptionmonitor.nettest.budget.BudgetParams
import com.rzailabs.receptionmonitor.nettest.http.Endpoint
import com.rzailabs.receptionmonitor.nettest.http.HttpClients
import com.rzailabs.receptionmonitor.nettest.http.HttpProber
import com.rzailabs.receptionmonitor.nettest.http.HttpThroughputTester
import com.rzailabs.receptionmonitor.nettest.http.ProbeHeaders
import com.rzailabs.receptionmonitor.nettest.net.DefaultNetworkBinding
import com.rzailabs.receptionmonitor.nettest.schedule.ThroughputPolicy
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Test

/**
 * The probes and throughput tests against the real Worker in `worker/`, run locally
 * with `wrangler dev`. Skipped unless RM_WORKER_URL is set;
 * core-nettest/scripts/worker-it.sh starts the Worker on a free port, sets it and runs
 * this class.
 */
class WorkerIntegrationTest {
    private val url: String = System.getenv("RM_WORKER_URL").orEmpty()
    private lateinit var endpoint: Endpoint

    @Before
    fun setUp() {
        assumeTrue("RM_WORKER_URL not set; run core-nettest/scripts/worker-it.sh", url.isNotBlank())
        endpoint = Endpoint(url)
    }

    @Test
    fun probesAnswerWithGroupAndReuseTheConnection() = runBlocking {
        val prober = HttpProber(DefaultNetworkBinding(), HttpClients(), endpoint)
        val firstOut = prober.probe(3_000)
        val first = firstOut.reading
        println("W13-IT probe 0: $first wire=${firstOut.wireBytes}")
        assertTrue("first probe: $first", first.probeOk)
        assertEquals(false, first.connReused)
        assertNotNull(first.connectMs)
        assertTrue(first.asnGroup in ProbeHeaders.NETWORK_GROUPS)
        first.colo?.let { assertTrue(Regex("^[A-Z]{3}$").matches(it)) }
        repeat(3) {
            val nextOut = prober.probe(3_000)
            val next = nextOut.reading
            println("W13-IT probe ${it + 1}: $next wire=${nextOut.wireBytes}")
            assertTrue(next.probeOk)
            assertEquals(true, next.connReused)
            assertNull(next.connectMs)
            assertTrue(next.latencyMs!! < 3_000)
        }
    }

    @Test
    fun bothBudgetsMoveTheirFullSizes() = runBlocking {
        val tester = HttpThroughputTester(DefaultNetworkBinding(), HttpClients(), endpoint)
        for (p in listOf(BudgetParams.LIGHT, BudgetParams.DETAILED)) {
            val out = tester.run(p)
            val r = out.reading
            println("W13-IT ${p.profile}: $r wire=${out.wireBytes} planned=${BudgetManager.plannedThroughputBytes(p)}")
            assertNull("${p.profile}: $r", r.testErr)
            assertEquals(p.downBytes, r.downBytes)
            assertEquals(p.upBytes, r.upBytes)
            assertTrue(r.downKbps!! > 0 && r.upKbps!! > 0)
            // Wire bytes stay within the Budget Manager's planned bytes.
            val wire = tester.run(p).wireBytes
            assertTrue("${p.profile}: wire $wire", wire in (p.downBytes.toLong() + p.upBytes)..BudgetManager.plannedThroughputBytes(p))
        }
    }

    @Test
    fun theCoordinatorRunsTheScheduleAgainstTheWorker() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
        val binding = DefaultNetworkBinding()
        val clients = HttpClients()
        val fast = BudgetParams.LIGHT.copy(probeEveryS = 1, throughputEveryS = 3)
        val now = { System.nanoTime() / 1_000_000 }
        val coordinator = NetTestCoordinator(
            scope = scope,
            elapsedMs = now,
            params = fast,
            binding = binding,
            prober = HttpProber(binding, clients, endpoint),
            throughput = HttpThroughputTester(binding, clients, endpoint),
            policy = ThroughputPolicy(20, false),
            device = { DeviceReading(batteryPct = 90) },
            firstThroughputDelayMs = 500,
            onStop = { clients.close() },
        )
        val probes = mutableListOf<ProbeReading>()
        val tests = mutableListOf<ThroughputReading>()
        coordinator.start()
        val end = now() + 6_500
        while (now() < end) {
            val r = coordinator.takeFinished()
            r.probe?.let { probes += it }
            r.throughput?.let { tests += it }
            Thread.sleep(250)
        }
        coordinator.stop()
        scope.cancel()
        assertTrue("probes: $probes", probes.size >= 3 && probes.all { it.probeOk })
        assertTrue("tests: $tests", tests.isNotEmpty() && tests.all { it.testErr == null })
        val stats = coordinator.stats()
        println("W13-IT coordinator: ${probes.size} probes, ${tests.size} tests, $stats")
        assertTrue(stats.bytesUsed >= tests.size * (fast.downBytes.toLong() + fast.upBytes))
    }
}
