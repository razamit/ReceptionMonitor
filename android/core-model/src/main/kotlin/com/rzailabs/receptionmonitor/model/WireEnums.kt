package com.rzailabs.receptionmonitor.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Enum values of the v1 data contract (schema/v1). The serial names are the wire values.

@Serializable
enum class Platform {
    @SerialName("android") ANDROID,
    @SerialName("ios") IOS,
}

@Serializable
enum class BudgetProfile {
    @SerialName("light") LIGHT,
    @SerialName("detailed") DETAILED,
}

@Serializable
enum class OperatorSource {
    @SerialName("api") API,
    @SerialName("user") USER,
}

@Serializable
enum class AttestationKind {
    @SerialName("play_integrity") PLAY_INTEGRITY,
    @SerialName("app_attest") APP_ATTEST,
}

@Serializable
enum class LocSource {
    @SerialName("gps") GPS,
    @SerialName("interpolated") INTERPOLATED,
    @SerialName("extrapolated") EXTRAPOLATED,
}

@Serializable
enum class Rat {
    @SerialName("NONE") NONE,
    @SerialName("2G") G2,
    @SerialName("3G") G3,
    @SerialName("LTE") LTE,
    @SerialName("NR") NR,
}

@Serializable
enum class DataState {
    @SerialName("connected") CONNECTED,
    @SerialName("connecting") CONNECTING,
    @SerialName("disconnected") DISCONNECTED,
    @SerialName("suspended") SUSPENDED,
    @SerialName("unknown") UNKNOWN,
}

@Serializable
enum class Transport {
    @SerialName("cellular") CELLULAR,
    @SerialName("wifi") WIFI,
    @SerialName("none") NONE,
    @SerialName("other") OTHER,
}

@Serializable
enum class DisplayOverride {
    @SerialName("NONE") NONE,
    @SerialName("LTE_CA") LTE_CA,
    @SerialName("LTE_ADVANCED_PRO") LTE_ADVANCED_PRO,
    @SerialName("NR_NSA") NR_NSA,
    @SerialName("NR_ADVANCED") NR_ADVANCED,
}

@Serializable
enum class ProbeErr {
    @SerialName("timeout") TIMEOUT,
    @SerialName("no_network") NO_NETWORK,
    @SerialName("dns") DNS,
    @SerialName("connect") CONNECT,
    @SerialName("tls") TLS,
    @SerialName("http") HTTP,
    @SerialName("endpoint") ENDPOINT,
    @SerialName("other") OTHER,
}

@Serializable
enum class TestErr {
    @SerialName("timeout") TIMEOUT,
    @SerialName("cut") CUT,
    @SerialName("no_network") NO_NETWORK,
    @SerialName("dns") DNS,
    @SerialName("connect") CONNECT,
    @SerialName("tls") TLS,
    @SerialName("http") HTTP,
    @SerialName("endpoint") ENDPOINT,
    @SerialName("other") OTHER,
}

@Serializable
enum class ResponseStatus {
    @SerialName("stored") STORED,
    @SerialName("duplicate") DUPLICATE,
    @SerialName("accepted") ACCEPTED,
    @SerialName("quarantined") QUARANTINED,
    @SerialName("deleted") DELETED,
    @SerialName("wrong_secret") WRONG_SECRET,
    @SerialName("unknown_ride") UNKNOWN_RIDE,
    @SerialName("conflict") CONFLICT,
    @SerialName("gone") GONE,
    @SerialName("too_large") TOO_LARGE,
    @SerialName("invalid") INVALID,
    @SerialName("upgrade_required") UPGRADE_REQUIRED,
    @SerialName("rate_limited") RATE_LIMITED,
    @SerialName("unavailable") UNAVAILABLE,
}

@Serializable
enum class FailedCheck {
    @SerialName("C1") C1,
    @SerialName("C2") C2,
    @SerialName("C3") C3,
    @SerialName("C7") C7,
    @SerialName("schema") SCHEMA,
    @SerialName("limits") LIMITS,
}

@Serializable
enum class ConflictKind {
    @SerialName("seq_content") SEQ_CONTENT,
    @SerialName("ride_finished") RIDE_FINISHED,
    @SerialName("missing_chunk") MISSING_CHUNK,
    @SerialName("count_mismatch") COUNT_MISMATCH,
}
