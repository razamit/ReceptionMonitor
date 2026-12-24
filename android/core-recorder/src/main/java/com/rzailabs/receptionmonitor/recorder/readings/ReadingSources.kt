package com.rzailabs.receptionmonitor.recorder.readings

import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.model.NetworkIdentity
import com.rzailabs.receptionmonitor.model.ProbeReading
import com.rzailabs.receptionmonitor.model.RadioReading
import com.rzailabs.receptionmonitor.model.ThroughputReading

/**
 * Radio state at a tick. Implemented by the radio sampler (W10). The tick loop calls
 * [sample] once per tick with a time limit; a slow or failing sampler gives a tick
 * without radio values, never a late tick.
 */
interface RadioSampler {
    /** Called once when the recording starts, before the first tick. */
    suspend fun start() {}

    suspend fun sample(): RadioSample?

    /** Called once when the recording ends, also when it is cancelled. */
    suspend fun stop() {}

    companion object {
        /** Until W10: no radio values. */
        val NONE: RadioSampler = object : RadioSampler {
            override suspend fun sample(): RadioSample? = null
        }
    }
}

/** One answer of the sampler. [radio] is null when the radio was not read, which is not "no service". */
data class RadioSample(val radio: RadioReading?, val network: NetworkIdentity? = null)

/**
 * Results of the active tests (W13). The tests run on their own schedule; at each
 * tick the loop takes the results that finished since the last tick.
 *
 * The recording calls [start] once before the first tick and [close] once when it ends,
 * also when it is cancelled. After [close] returns no test runs. A feed whose recording
 * never ran gets only [close].
 */
interface NetTestFeed {
    suspend fun start() {}

    fun takeFinished(): NetTestResults

    suspend fun close() {}

    companion object {
        /** Until W13: no tests. */
        val NONE: NetTestFeed = object : NetTestFeed {
            override fun takeFinished() = NetTestResults()
        }
    }
}

data class NetTestResults(
    val probe: ProbeReading? = null,
    val throughput: ThroughputReading? = null,
)

/** Battery and screen state at a tick. */
fun interface DeviceStateSource {
    fun read(): DeviceReading
}
