package com.rzailabs.receptionmonitor.status

import com.rzailabs.receptionmonitor.model.ModelJson
import com.rzailabs.receptionmonitor.model.ProbeReading
import com.rzailabs.receptionmonitor.model.ThroughputReading
import com.rzailabs.receptionmonitor.model.TickReadings
import kotlinx.serialization.KSerializer

/** Where the privacy filter's corridor judge puts the newest fix. */
enum class CorridorState {
    /** F1 and F2 accept the fix: it is on the rail corridor. */
    IN,
    /** The fix is off the corridor, too inaccurate or a mock: the filter drops it. */
    OUT,
    /** No fix yet. */
    NO_FIX,
    /** The geometry bundle did not load; the filter fails closed (F11). */
    NO_GEOMETRY,
}

/** Last probe or throughput result, kept until the next one, with its age. */
data class Remembered<T>(val value: T, val atRunningS: Long)

/**
 * Values the live status screen shows. Plain strings and numbers; the screen only lays
 * them out. Null means the phone did not report the value at the last tick.
 */
data class LiveValues(
    val operatorName: String? = null,
    val operatorMccmnc: String? = null,
    val simMccmnc: String? = null,
    val roaming: Boolean? = null,
    val rat: String? = null,
    val displayOverride: String? = null,
    val inService: Boolean? = null,
    val dataState: String? = null,
    val transport: String? = null,
    val rsrp: Int? = null,
    val rsrq: Int? = null,
    val sinr: Int? = null,
    val nrRsrp: Int? = null,
    val nrRsrq: Int? = null,
    val nrSinr: Int? = null,
    val cellId: Long? = null,
    val pci: Int? = null,
    val band: Int? = null,
    val arfcn: Int? = null,
    val cellInfoAgeMs: Int? = null,
    val latency: LatencyLine? = null,
    val throughput: ThroughputLine? = null,
    val batteryPct: Int? = null,
    val charging: Boolean? = null,
)

data class LatencyLine(val ok: Boolean, val latencyMs: Long?, val error: String?, val colo: String?, val ageS: Long)

data class ThroughputLine(val downKbps: Long?, val upKbps: Long?, val error: String?, val ageS: Long)

/** Builds [LiveValues] from a tick's readings and the remembered last tests. */
object LiveValuesMapper {

    fun map(
        readings: TickReadings?,
        probe: Remembered<ProbeReading>?,
        throughput: Remembered<ThroughputReading>?,
        runningS: Long,
    ): LiveValues {
        val r = readings?.radio
        val n = readings?.network
        val d = readings?.device
        return LiveValues(
            operatorName = n?.operatorName,
            operatorMccmnc = n?.operatorMccmnc,
            simMccmnc = n?.simMccmnc,
            roaming = n?.roaming,
            rat = r?.rat?.let { wire(com.rzailabs.receptionmonitor.model.Rat.serializer(), it) },
            displayOverride = r?.displayOverride?.let { wire(com.rzailabs.receptionmonitor.model.DisplayOverride.serializer(), it) },
            inService = r?.inService,
            dataState = r?.dataState?.let { wire(com.rzailabs.receptionmonitor.model.DataState.serializer(), it) },
            transport = r?.transport?.let { wire(com.rzailabs.receptionmonitor.model.Transport.serializer(), it) },
            rsrp = r?.rsrp,
            rsrq = r?.rsrq,
            sinr = r?.sinr,
            nrRsrp = r?.nrSsRsrp,
            nrRsrq = r?.nrSsRsrq,
            nrSinr = r?.nrSsSinr,
            cellId = r?.cellId,
            pci = r?.pci,
            band = r?.band,
            arfcn = r?.arfcn,
            cellInfoAgeMs = r?.cellInfoAgeMs,
            latency = probe?.let { p ->
                LatencyLine(
                    ok = p.value.probeOk,
                    latencyMs = p.value.latencyMs?.let { Math.round(it) },
                    error = p.value.probeErr?.let { wire(com.rzailabs.receptionmonitor.model.ProbeErr.serializer(), it) },
                    colo = p.value.colo,
                    ageS = (runningS - p.atRunningS).coerceAtLeast(0),
                )
            },
            throughput = throughput?.let { t ->
                ThroughputLine(
                    downKbps = t.value.downKbps?.let { Math.round(it) },
                    upKbps = t.value.upKbps?.let { Math.round(it) },
                    error = t.value.testErr?.let { wire(com.rzailabs.receptionmonitor.model.TestErr.serializer(), it) },
                    ageS = (runningS - t.atRunningS).coerceAtLeast(0),
                )
            },
            batteryPct = d?.batteryPct,
            charging = d?.charging,
        )
    }

    /** The schema's name for an enum value, such as "4G" or "NR_NSA". */
    fun <E> wire(serializer: KSerializer<E>, value: E): String =
        ModelJson.encodeToString(serializer, value).trim('"')
}
