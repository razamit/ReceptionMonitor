package com.rzailabs.receptionmonitor.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * One sample of a kept leg, one per 5 s tick (schema/v1/sample.schema.json).
 * Position fields come from the privacy filter (snapped to the track); every other
 * field comes from the tick's readings, see [SampleAssembler]. Null means absent and
 * is omitted on the wire.
 *
 * [rat], [inService], [dataState] and [transport] are one group: all four, or none when
 * the radio was not read at the tick. Without them every other radio field, up to
 * [cellId], is absent too. The server refuses a ride with a partial group.
 */
@Serializable
data class Sample(
    @SerialName("t_offset_s") val tOffsetS: Int,
    @SerialName("lat") val lat: Double,
    @SerialName("lon") val lon: Double,
    @SerialName("loc_source") val locSource: LocSource,
    @SerialName("accuracy_m") val accuracyM: Double? = null,
    @SerialName("speed_mps") val speedMps: Double? = null,
    @SerialName("rat") val rat: Rat? = null,
    @SerialName("in_service") val inService: Boolean? = null,
    @SerialName("data_state") val dataState: DataState? = null,
    @SerialName("transport") val transport: Transport? = null,
    @SerialName("display_override") val displayOverride: DisplayOverride? = null,
    @SerialName("rsrp") val rsrp: Int? = null,
    @SerialName("rsrq") val rsrq: Int? = null,
    @SerialName("rssi") val rssi: Int? = null,
    @SerialName("sinr") val sinr: Int? = null,
    @SerialName("cqi") val cqi: Int? = null,
    @SerialName("timing_advance") val timingAdvance: Int? = null,
    @SerialName("nr_ss_rsrp") val nrSsRsrp: Int? = null,
    @SerialName("nr_ss_rsrq") val nrSsRsrq: Int? = null,
    @SerialName("nr_ss_sinr") val nrSsSinr: Int? = null,
    @SerialName("pci") val pci: Int? = null,
    @SerialName("tac") val tac: Int? = null,
    @SerialName("arfcn") val arfcn: Int? = null,
    @SerialName("band") val band: Int? = null,
    @SerialName("bandwidth_khz") val bandwidthKhz: Int? = null,
    @SerialName("neighbour_count") val neighbourCount: Int? = null,
    @SerialName("cell_info_age_ms") val cellInfoAgeMs: Int? = null,
    @SerialName("cell_id") val cellId: Long? = null,
    @SerialName("latency_ms") val latencyMs: Double? = null,
    @SerialName("probe_ok") val probeOk: Boolean? = null,
    @SerialName("probe_err") val probeErr: ProbeErr? = null,
    @SerialName("conn_reused") val connReused: Boolean? = null,
    @SerialName("connect_ms") val connectMs: Double? = null,
    @SerialName("colo") val colo: String? = null,
    @SerialName("asn_group") val asnGroup: String? = null,
    @SerialName("down_kbps") val downKbps: Double? = null,
    @SerialName("down_bytes") val downBytes: Int? = null,
    @SerialName("down_ms") val downMs: Int? = null,
    @SerialName("up_kbps") val upKbps: Double? = null,
    @SerialName("up_bytes") val upBytes: Int? = null,
    @SerialName("up_ms") val upMs: Int? = null,
    @SerialName("test_err") val testErr: TestErr? = null,
    @SerialName("battery_pct") val batteryPct: Int? = null,
    @SerialName("charging") val charging: Boolean? = null,
    @SerialName("screen_on") val screenOn: Boolean? = null,
)
