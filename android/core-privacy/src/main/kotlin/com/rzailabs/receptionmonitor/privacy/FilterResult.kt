package com.rzailabs.receptionmonitor.privacy

/** Outcome of one leg (SPEC.md section 4). */
enum class LegOutcome(val wire: String) {
    KEPT("kept"),
    NO_PROGRESS("no_progress"),
    NO_PEAK("no_peak"),
    ONE_STATION("one_station"),
    TOO_SHORT("too_short"),
    TOO_LONG("too_long"),
}

enum class LocSource(val wire: String) {
    GPS("gps"),
    INTERPOLATED("interpolated"),
    EXTRAPOLATED("extrapolated"),
}

/** F7 applied at a leg end: the station and whether the profile or the fit was used. */
data class F7Mark(val station: String, val mode: String)

/** One leg with its core range (tick indices, both included). */
data class LegReport(
    val firstTick: Int,
    val lastTick: Int,
    val outcome: LegOutcome,
    val f7End: F7Mark? = null,
    val f7Start: F7Mark? = null,
)

/**
 * One sample of a ride. [line] and [m] are the track position, for checks only; they
 * are not part of the upload. [accuracyM] and [speedMps] are set only on gps samples.
 */
data class RideSample(
    val tick: Int,
    val tOffsetS: Long,
    val lat: Double,
    val lon: Double,
    val locSource: LocSource,
    val line: String,
    val m: Double,
    val accuracyM: Double? = null,
    val speedMps: Double? = null,
)

data class FilteredRide(
    val fromStation: String,
    val toStation: String,
    val startedHour: String,
    val durationS: Long,
    val sampleCount: Int,
    val lateralP50M: Double?,
    val lateralP90M: Double?,
    val samples: List<RideSample>,
)

/**
 * The filter's answer. On `error` there are no legs and no rides and nothing may be
 * uploaded (F11). [error] is one of the codes in [FilterError].
 */
data class FilterResult(
    val ok: Boolean,
    val error: String?,
    val legs: List<LegReport>,
    val rides: List<FilteredRide>,
) {
    companion object {
        fun failed(code: String) = FilterResult(ok = false, error = code, legs = emptyList(), rides = emptyList())
    }
}

/** Error codes of F11. They match the reference model's codes. */
object FilterError {
    const val NO_GEOMETRY = "no_geometry"
    const val GEOM_VERSION = "geom_version"
    const val FILTER_VERSION = "filter_version"
    const val BAD_WALL_CLOCK = "bad_wall_clock"
    const val BAD_TICKS = "bad_ticks"
    const val BAD_TICK = "bad_tick"
    const val TICK_ORDER = "tick_order"
    const val BAD_FIX = "bad_fix"
    const val TOO_LONG_RECORDING = "too_long_recording"
    const val INTERNAL = "internal"
}

/** Thrown inside the filter to fail closed with a code. Never escapes [PrivacyFilter]. */
internal class FilterFailure(val code: String) : RuntimeException(code)
