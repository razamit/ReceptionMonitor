package com.rzailabs.receptionmonitor.privacy

/**
 * The recording the filter reads (SPEC.md section 1). Fields are nullable so that a
 * corrupt recording reaches the F11 checks instead of failing to build: a missing or
 * non-whole number arrives as null and the filter answers `error`.
 *
 * [FilterTick.tMs] and [FilterFix.fixTMs] are on the monotonic clock of the recording,
 * whose time 0 is [wallMsAtT0] on the wall clock.
 */
data class FilterRecording(
    val filterVersion: Int?,
    val geomVersion: String?,
    val wallMsAtT0: Long?,
    val ticks: List<FilterTick>?,
)

data class FilterTick(
    val tMs: Long?,
    val fix: FilterFix? = null,
)

/**
 * A fix as the platform gave it. [speedPresent] false means the platform gave no speed.
 * Every other field is required (F11); null marks a missing or malformed value.
 */
data class FilterFix(
    val lat: Double?,
    val lon: Double?,
    val accM: Double?,
    val fixTMs: Long?,
    val speedMps: Double?,
    val speedPresent: Boolean,
    val mock: Boolean?,
)
