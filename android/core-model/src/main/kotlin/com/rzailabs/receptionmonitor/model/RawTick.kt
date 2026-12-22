package com.rzailabs.receptionmonitor.model

import kotlinx.serialization.Serializable

/**
 * One raw tick as the recorder stores it on the phone, before the privacy filter.
 * Raw ticks never leave the phone. The filter (W11) turns kept ticks into [Sample]s.
 * The local store keeps them as JSON with these Kotlin property names; this is not a
 * wire format.
 *
 * [elapsedMs] is the monotonic clock that keeps counting in deep sleep
 * (SystemClock.elapsedRealtime on Android). [wallMs] is the wall clock, used only to
 * derive started_hour. [fix] is the newest location fix at the tick, possibly an old
 * one: the filter judges its age (F1) from [elapsedMs] minus [RawFix.elapsedMs].
 */
@Serializable
data class RawTick(
    val index: Int,
    val elapsedMs: Long,
    val wallMs: Long,
    val fix: RawFix? = null,
    val readings: TickReadings = TickReadings(),
)

/** A location fix as the platform gave it. Never snapped, never sent. */
@Serializable
data class RawFix(
    val lat: Double,
    val lon: Double,
    val accuracyM: Float? = null,
    val speedMps: Float? = null,
    val bearingDeg: Float? = null,
    val altitudeM: Double? = null,
    /** Monotonic time of the fix, same clock as [RawTick.elapsedMs]. */
    val elapsedMs: Long,
    val wallMs: Long,
    val isMock: Boolean = false,
)

/**
 * Everything measured at a tick apart from location. Each part has its own producer:
 * [radio] and [network] the radio sampler (W10), [probe] and [throughput] the active
 * tests (W13), [device] the recorder. A missing part is null.
 */
@Serializable
data class TickReadings(
    val radio: RadioReading? = null,
    val network: NetworkIdentity? = null,
    val probe: ProbeReading? = null,
    val throughput: ThroughputReading? = null,
    val device: DeviceReading? = null,
)

/** Radio state at the tick. Field meanings and ranges as in the sample schema. */
@Serializable
data class RadioReading(
    val rat: Rat,
    val inService: Boolean,
    val dataState: DataState,
    val transport: Transport,
    val displayOverride: DisplayOverride? = null,
    val rsrp: Int? = null,
    val rsrq: Int? = null,
    val rssi: Int? = null,
    val sinr: Int? = null,
    val cqi: Int? = null,
    val timingAdvance: Int? = null,
    val nrSsRsrp: Int? = null,
    val nrSsRsrq: Int? = null,
    val nrSsSinr: Int? = null,
    val pci: Int? = null,
    val tac: Int? = null,
    val arfcn: Int? = null,
    val band: Int? = null,
    val bandwidthKhz: Int? = null,
    val neighbourCount: Int? = null,
    val cellInfoAgeMs: Int? = null,
    val cellId: Long? = null,
) {
    companion object {
        /**
         * What goes out for a tick with no radio reading (the sampler timed out). The
         * sample schema has no nulls and requires these four fields, so they carry the
         * "not known" values, the same as `RadioSnapshot.unknown` on iOS; every other
         * radio field is left out. The server counts such a sample as out of service.
         */
        val NOT_READ = RadioReading(
            rat = Rat.NONE, inService = false, dataState = DataState.UNKNOWN, transport = Transport.NONE,
        )
    }
}

/**
 * Which network the phone is on, for the ride header. Android only. Build it with
 * [cleaned] so the operator name is already safe for the header (see [HeaderText]).
 */
@Serializable
data class NetworkIdentity(
    val operatorMccmnc: String? = null,
    val operatorName: String? = null,
    val simMccmnc: String? = null,
    val roaming: Boolean? = null,
    val multiSim: Boolean? = null,
) {
    companion object {
        private val mccmnc = Regex("^[0-9]{5,6}$")

        /** Drops MCC-MNC values that are not 5 or 6 digits and cleans the name. */
        fun cleaned(
            operatorMccmnc: String?,
            rawOperatorName: String?,
            simMccmnc: String?,
            roaming: Boolean?,
            multiSim: Boolean?,
        ) = NetworkIdentity(
            operatorMccmnc = operatorMccmnc?.takeIf { mccmnc.matches(it) },
            operatorName = HeaderText.operator(rawOperatorName),
            simMccmnc = simMccmnc?.takeIf { mccmnc.matches(it) },
            roaming = roaming,
            multiSim = multiSim,
        )
    }
}

/** Result of the latency probe that finished during this tick, if any. */
@Serializable
data class ProbeReading(
    val probeOk: Boolean,
    val latencyMs: Double? = null,
    val probeErr: ProbeErr? = null,
    val connReused: Boolean? = null,
    val connectMs: Double? = null,
    val colo: String? = null,
    val asnGroup: String? = null,
)

/** Result of the throughput tests that finished during this tick, if any. */
@Serializable
data class ThroughputReading(
    val downKbps: Double? = null,
    val downBytes: Int? = null,
    val downMs: Int? = null,
    val upKbps: Double? = null,
    val upBytes: Int? = null,
    val upMs: Int? = null,
    val testErr: TestErr? = null,
)

/** Battery and screen at the tick. */
@Serializable
data class DeviceReading(
    val batteryPct: Int? = null,
    val charging: Boolean? = null,
    val screenOn: Boolean? = null,
)
