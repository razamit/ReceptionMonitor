package com.rzailabs.receptionmonitor.export

import com.rzailabs.receptionmonitor.model.ModelJson
import com.rzailabs.receptionmonitor.model.RecordingParams
import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.privacy.FilterResult
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import com.rzailabs.receptionmonitor.rides.FilteredRecording
import java.io.OutputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** Values for recording.json that do not come from the store. */
data class ExportExtras(
    val sdkInt: Int? = null,
    val params: RecordingParams = RecordingParams.DEFAULT,
)

/**
 * Writes the field-test zip of one recording. The raw files come first and never
 * depend on the filter; every filter file is best effort:
 * - recording.json: the local summary (no location), SDK level and recording parameters
 * - raw_ticks.jsonl: every raw tick as stored, with raw GPS
 * - filter_result.json: the privacy filter's full answer, track positions included
 * - filter_trace.json: per tick the filter's class and F1 verdict, and the runs
 * - upload/ride_N.json: per kept ride, the wire JSON the upload would send
 * - filter_error.txt: why a filter file is missing, when one is
 */
object ExportZipWriter {
    private val pretty = Json { prettyPrint = true }

    fun write(out: OutputStream, rec: FilteredRecording, ctx: HeaderContext) =
        write(out, rec.summary, rec.ticks, ctx, FilterOutput(rec.result))

    fun write(
        out: OutputStream,
        summary: RecordingSummary,
        ticks: List<RawTick>,
        ctx: HeaderContext,
        filter: FilterOutput,
        extras: ExportExtras = ExportExtras(),
    ) {
        ZipOutputStream(out).use { zip ->
            zip.entry("README.txt", README)
            zip.entry("recording.json", pretty.encodeToString(JsonElement.serializer(), summaryJson(summary, ctx, extras)))
            zip.entry("raw_ticks.jsonl", ticks.joinToString("\n") { ModelJson.encodeToString(RawTick.serializer(), it) })
            val errors = mutableListOf<String>()
            filter.error?.let { errors += it }
            val result = filter.result
            if (result != null) {
                zip.bestEffort("filter_result.json", errors) { pretty.encodeToString(JsonElement.serializer(), filterJson(result)) }
                result.rides.forEachIndexed { i, ride ->
                    zip.bestEffort("upload/ride_${i + 1}.json", errors) {
                        val preview = UploadPreviewBuilder.build(ride, ticks, ctx)
                        pretty.encodeToString(JsonElement.serializer(), UploadPreviewBuilder.toJson(preview))
                    }
                }
            }
            filter.trace?.let { trace ->
                zip.bestEffort("filter_trace.json", errors) { pretty.encodeToString(JsonElement.serializer(), FilterTraceJson.toJson(trace, ticks)) }
            }
            if (errors.isNotEmpty()) zip.entry("filter_error.txt", errors.joinToString("\n\n"))
        }
    }

    /** Builds the text first, so a failure leaves no half-written entry in the zip. */
    private fun ZipOutputStream.bestEffort(name: String, errors: MutableList<String>, text: () -> String) {
        val body = try {
            text()
        } catch (e: Exception) {
            errors += "$name: ${e.stackTraceToString()}"
            return
        }
        entry(name, body)
    }

    private fun ZipOutputStream.entry(name: String, text: String) {
        putNextEntry(ZipEntry(name))
        write(text.toByteArray())
        closeEntry()
    }

    private fun summaryJson(s: RecordingSummary, ctx: HeaderContext, extras: ExportExtras) = buildJsonObject {
        put("recording_id", s.id)
        put("started_wall_ms", s.startedWallMs)
        put("started_elapsed_ms", s.startedElapsedMs)
        put("ended_wall_ms", s.endedWallMs)
        put("duration_s", s.durationS)
        put("end_reason", s.endReason?.storedName)
        put("tick_count", s.tickCount)
        put("fix_count", s.fixCount)
        put("app_version", ctx.appVersion)
        put("device", "${ctx.deviceMaker} ${ctx.deviceModel}, Android ${ctx.osVersion}")
        put("sdk_int", extras.sdkInt)
        put("filter_version", ctx.filterVersion)
        put("geom_version", ctx.geomVersion)
        put("consent_version", ctx.consentVersion)
        put("recording_params", paramsJson(extras.params))
    }

    private fun paramsJson(p: RecordingParams) = buildJsonObject {
        put("tick_s", p.tickS)
        put("end_after_no_fix_once_fixed_s", p.endAfterNoFixOnceFixedS)
        put("end_after_no_fix_from_start_s", p.endAfterNoFixFromStartS)
        put("max_recording_s", p.maxRecordingS)
        put("raw_tick_retention_days", p.rawTickRetentionDays)
        put("battery_stop_tests_pct", p.batteryStopTestsPct)
        put("battery_stop_ride_pct", p.batteryStopRidePct)
        put("f1_max_accuracy_m", p.f1MaxAccuracyM)
        put("f1_max_fix_age_s", p.f1MaxFixAgeS)
        put("f1_reject_mock", p.f1RejectMock)
    }

    fun filterJson(r: FilterResult): JsonObject = buildJsonObject {
        put("ok", r.ok)
        put("error", r.error)
        put("legs", buildJsonArray {
            r.legs.forEach { leg ->
                add(buildJsonObject {
                    put("first_tick", leg.firstTick)
                    put("last_tick", leg.lastTick)
                    put("outcome", leg.outcome.wire)
                    put("f7_start", leg.f7Start?.let { JsonPrimitive("${it.station}:${it.mode}") } ?: JsonNull)
                    put("f7_end", leg.f7End?.let { JsonPrimitive("${it.station}:${it.mode}") } ?: JsonNull)
                })
            }
        })
        put("rides", JsonArray(r.rides.map { ride ->
            buildJsonObject {
                put("from_station", ride.fromStation)
                put("to_station", ride.toStation)
                put("started_hour", ride.startedHour)
                put("duration_s", ride.durationS)
                put("sample_count", ride.sampleCount)
                put("lateral_p50_m", ride.lateralP50M)
                put("lateral_p90_m", ride.lateralP90M)
                put("samples", JsonArray(ride.samples.map { s ->
                    buildJsonObject {
                        put("tick", s.tick)
                        put("t_offset_s", s.tOffsetS)
                        put("lat", s.lat)
                        put("lon", s.lon)
                        put("loc_source", s.locSource.wire)
                        put("line", s.line)
                        put("m", s.m)
                        put("accuracy_m", s.accuracyM)
                        put("speed_mps", s.speedMps)
                    }
                }))
            }
        }))
    }

    private const val README = """ReceptionMonitor field-test export (debug build only).

recording.json      local summary of the recording, no location
raw_ticks.jsonl     every raw tick as stored on the phone, with raw GPS. Private: share only with yourself.
                    A tick without "radio" was not read. No service is "inService":false.
                    In recordings made before ticket 0027, false may also mean that the service state was missing.
filter_result.json  the privacy filter's full answer, with track positions (line, m) for checks
filter_trace.json   per tick: the filter's class (on, off, no_fix) and F1 verdict; the runs
filter_error.txt    only when the filter or one of its files failed: the error text
upload/ride_N.json  per kept ride, the wire JSON (schema v1) the upload would send.
                    ride_id, ride_secret and chunking come with the upload queue (W12).
"""
}
