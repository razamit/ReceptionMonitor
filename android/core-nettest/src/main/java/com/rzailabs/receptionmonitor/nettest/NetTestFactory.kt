package com.rzailabs.receptionmonitor.nettest

import android.content.Context
import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.model.RecordingParams
import com.rzailabs.receptionmonitor.nettest.budget.BudgetManager
import com.rzailabs.receptionmonitor.nettest.budget.BudgetParams
import com.rzailabs.receptionmonitor.nettest.http.Endpoint
import com.rzailabs.receptionmonitor.nettest.http.HttpClients
import com.rzailabs.receptionmonitor.nettest.http.HttpProber
import com.rzailabs.receptionmonitor.nettest.http.HttpThroughputTester
import com.rzailabs.receptionmonitor.nettest.net.CellularNetworkBinding
import com.rzailabs.receptionmonitor.nettest.net.NetworkBinding
import com.rzailabs.receptionmonitor.nettest.schedule.ThroughputPolicy
import kotlinx.coroutines.CoroutineScope

/**
 * Builds the active tests for each recording. The app keeps one factory per process
 * and calls [newSession] from the recorder's sources factory, so every recording gets
 * its own schedule, budget and cellular network request.
 *
 * [profile] and [allowThroughputWhenRoaming] are read when a recording starts; the
 * settings screen (W17) will back them. Until then: light, and no throughput tests
 * while roaming.
 */
class NetTestFactory(
    context: Context,
    private val scope: CoroutineScope,
    private val elapsedMs: () -> Long,
    private val device: () -> DeviceReading?,
    private val recordingParams: RecordingParams = RecordingParams.DEFAULT,
    private val endpoint: Endpoint = Endpoint.fromBuildConfig(),
    private val profile: () -> BudgetParams = { BudgetParams.LIGHT },
    private val allowThroughputWhenRoaming: () -> Boolean = { BudgetParams.THROUGHPUT_WHEN_ROAMING_DEFAULT },
    private val bindingFactory: (Context) -> NetworkBinding = ::CellularNetworkBinding,
) {
    private val appContext = context.applicationContext
    private val baseClient by lazy { HttpClients.defaultBase() }

    /** One ledger for the process, so the hourly cap holds across recordings (review W13 should-fix 1). */
    private val budget = BudgetManager(BudgetParams.LIGHT.hardCapBytesPerHour)

    fun newSession(): NetTestCoordinator {
        val binding = bindingFactory(appContext)
        val clients = HttpClients(baseClient)
        val params = profile()
        return NetTestCoordinator(
            scope = scope,
            elapsedMs = elapsedMs,
            params = params,
            budget = budget,
            binding = binding,
            prober = HttpProber(binding, clients, endpoint),
            throughput = HttpThroughputTester(binding, clients, endpoint),
            policy = ThroughputPolicy(recordingParams.batteryStopTestsPct, allowThroughputWhenRoaming()),
            device = device,
            onStop = { clients.close() },
        )
    }
}
