package com.rzailabs.receptionmonitor.privacy

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.double
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/**
 * The thresholds of the privacy filter: object `filter` of schema/params.json, plus
 * `recording.max_recording_s` (SPEC.md F11). Thresholds are doubles so tests can move
 * them by a small margin; the file holds whole numbers.
 */
data class FilterParams(
    val filterVersion: Int,
    val f1MaxAccuracyM: Double,
    val f1MaxFixAgeS: Double,
    val f1RejectMock: Boolean,
    val f2CorridorM: Double,
    val f2TunnelPortalM: Double,
    val f3OffFixesToEndRun: Int,
    val f3MaxOnGapS: Double,
    val f4MinFixes: Int,
    val f4MaxFixGapS: Double,
    val f4MinSpeedMps: Double,
    val f4MinAdvanceM: Double,
    val f5StationStopSplitS: Double,
    val f5MinProgressM: Double,
    val f5MinPeakSpeedMps: Double,
    val f5TrackStopMaxS: Double,
    val f5TrackStopDM: Double,
    val f5TrackStopMaxDM: Double,
    val f6MaxOvershootM: Double,
    /** Groups of station ids that are one place; the first id a bundle has names it. */
    val f6SamePlace: List<List<String>>,
    val f7MaxTrackM: Double,
    val f7MaxOpenM: Double,
    val f7MeanSpeedFixes: Int,
    val f7BrakeMps2: Double,
    val f7MaxExtensionS: Double,
    val f7MaxFitSpeedMps: Double,
    val f8LineSwitchM: Double,
    val f9CoordDecimals: Int,
    val f9LateralDecimals: Int,
    val f10MinTicks: Int,
    val f10MinLengthM: Double,
    val f10MaxTicks: Int,
    val maxRecordingS: Double,
) {
    companion object {
        /** Reads the whole params.json text. Throws on a missing or malformed key. */
        fun fromParamsJson(text: String): FilterParams {
            val root = Json.parseToJsonElement(text).jsonObject
            val f = root.getValue("filter").jsonObject
            val rec = root.getValue("recording").jsonObject
            fun d(o: JsonObject, k: String) = o.getValue(k).jsonPrimitive.double
            fun i(o: JsonObject, k: String) = o.getValue(k).jsonPrimitive.int
            return FilterParams(
                filterVersion = i(f, "filter_version"),
                f1MaxAccuracyM = d(f, "f1_max_accuracy_m"),
                f1MaxFixAgeS = d(f, "f1_max_fix_age_s"),
                f1RejectMock = f.getValue("f1_reject_mock").jsonPrimitive.boolean,
                f2CorridorM = d(f, "f2_corridor_m"),
                f2TunnelPortalM = d(f, "f2_tunnel_portal_m"),
                f3OffFixesToEndRun = i(f, "f3_off_fixes_to_end_run"),
                f3MaxOnGapS = d(f, "f3_max_on_gap_s"),
                f4MinFixes = i(f, "f4_min_fixes"),
                f4MaxFixGapS = d(f, "f4_max_fix_gap_s"),
                f4MinSpeedMps = d(f, "f4_min_speed_mps"),
                f4MinAdvanceM = d(f, "f4_min_advance_m"),
                f5StationStopSplitS = d(f, "f5_station_stop_split_s"),
                f5MinProgressM = d(f, "f5_min_progress_m"),
                f5MinPeakSpeedMps = d(f, "f5_min_peak_speed_mps"),
                f5TrackStopMaxS = d(f, "f5_track_stop_max_s"),
                f5TrackStopDM = d(f, "f5_track_stop_d_m"),
                f5TrackStopMaxDM = d(f, "f5_track_stop_max_d_m"),
                f6MaxOvershootM = d(f, "f6_max_overshoot_m"),
                f6SamePlace = f.getValue("f6_same_place").jsonArray.map { group ->
                    group.jsonArray.map { id -> id.jsonPrimitive.also { require(it.isString) }.content }
                },
                f7MaxTrackM = d(f, "f7_max_track_m"),
                f7MaxOpenM = d(f, "f7_max_open_m"),
                f7MeanSpeedFixes = i(f, "f7_mean_speed_fixes"),
                f7BrakeMps2 = d(f, "f7_brake_mps2"),
                f7MaxExtensionS = d(f, "f7_max_extension_s"),
                f7MaxFitSpeedMps = d(f, "f7_max_fit_speed_mps"),
                f8LineSwitchM = d(f, "f8_line_switch_m"),
                f9CoordDecimals = i(f, "f9_coord_decimals"),
                f9LateralDecimals = i(f, "f9_lateral_decimals"),
                f10MinTicks = i(f, "f10_min_ticks"),
                f10MinLengthM = d(f, "f10_min_length_m"),
                f10MaxTicks = i(f, "f10_max_ticks"),
                maxRecordingS = d(rec, "max_recording_s"),
            )
        }
    }
}
