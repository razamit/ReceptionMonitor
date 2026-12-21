package com.rzailabs.receptionmonitor.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * Ride header, sent once in chunk 0 (schema/v1/ride.schema.json, plan section 2).
 * A ride is one station-to-station leg made by the privacy filter. Null fields are
 * omitted on the wire. Android rides set [roaming] and [multiSim]; iOS rides never do.
 */
@Serializable
data class RideHeader(
    @SerialName("schema_version") val schemaVersion: Int = SCHEMA_VERSION,
    @SerialName("geom_version") val geomVersion: String,
    @SerialName("platform") val platform: Platform,
    @SerialName("app_version") val appVersion: String,
    @SerialName("os_version") val osVersion: String,
    @SerialName("filter_version") val filterVersion: Int,
    @SerialName("budget_profile") val budgetProfile: BudgetProfile,
    @SerialName("consent_version") val consentVersion: Int,
    @SerialName("device_maker") val deviceMaker: String,
    @SerialName("device_model") val deviceModel: String,
    @SerialName("operator_mccmnc") val operatorMccmnc: String,
    @SerialName("operator_name") val operatorName: String? = null,
    @SerialName("operator_source") val operatorSource: OperatorSource,
    @SerialName("sim_mccmnc") val simMccmnc: String? = null,
    @SerialName("roaming") val roaming: Boolean? = null,
    @SerialName("multi_sim") val multiSim: Boolean? = null,
    @SerialName("started_hour") val startedHour: String,
    @SerialName("duration_s") val durationS: Int,
    @SerialName("sample_count") val sampleCount: Int,
    @SerialName("test_bytes_down") val testBytesDown: Long,
    @SerialName("test_bytes_up") val testBytesUp: Long,
    @SerialName("lateral_p50_m") val lateralP50M: Double? = null,
    @SerialName("lateral_p90_m") val lateralP90M: Double? = null,
    @SerialName("attestation") val attestation: Attestation? = null,
) {
    companion object {
        const val SCHEMA_VERSION = 1
    }
}

@Serializable
data class Attestation(
    @SerialName("kind") val kind: AttestationKind,
    @SerialName("token") val token: String,
)
