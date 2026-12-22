package com.rzailabs.receptionmonitor.export

import com.rzailabs.receptionmonitor.model.ModelJson
import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.privacy.FilterResult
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

/**
 * Writes the field-test zip of one recording:
 * - recording.json: the local summary (no location)
 * - raw_ticks.jsonl: every raw tick as stored, with raw GPS
 * - filter_result.json: the privacy filter's full answer, track positions included
 * - upload/ride_N.json: per kept ride, the wire JSON the upload would send
 */
object ExportZipWriter {
    private val pretty = Json { prettyPrint = true }

    fun write(out: OutputStream, rec: FilteredRecording, ctx: HeaderContext) {
        ZipOutputStream(out).use { zip ->
            zip.entry("README.txt", README)
            zip.entry("recording.json", pretty.encodeToString(JsonElement.serializer(), summaryJson(rec, ctx)))
            zip.entry("raw_ticks.jsonl", rec.ticks.joinToString("\n") { ModelJson.encodeToString(RawTick.serializer(), it) })
            zip.entry("filter_result.json", pretty.encodeToString(JsonElement.serializer(), filterJson(rec.result)))
            rec.result.rides.forEachIndexed { i, ride ->
                val preview = UploadPreviewBuilder.build(ride, rec.ticks, ctx)
                zip.entry("upload/ride_${i + 1}.json", pretty.encodeToString(JsonElement.serializer(), UploadPreviewBuilder.toJson(preview)))
            }
        }
    }

    private fun ZipOutputStream.entry(name: String, text: String) {
        putNextEntry(ZipEntry(name))
        write(text.toByteArray())
        closeEntry()
    }

    private fun summaryJson(rec: FilteredRecording, ctx: HeaderContext) = buildJsonObject {
        val s = rec.summary
        put("recording_id", s.id)
        put("started_wall_ms", s.startedWallMs)
        put("ended_wall_ms", s.endedWallMs)
        put("duration_s", s.durationS)
        put("end_reason", s.endReason?.storedName)
        put("tick_count", s.tickCount)
        put("fix_count", s.fixCount)
        put("app_version", ctx.appVersion)
        put("device", "${ctx.deviceMaker} ${ctx.deviceModel}, Android ${ctx.osVersion}")
        put("filter_version", ctx.filterVersion)
        put("geom_version", ctx.geomVersion)
        put("consent_version", ctx.consentVersion)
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
filter_result.json  the privacy filter's full answer, with track positions (line, m) for checks
upload/ride_N.json  per kept ride, the wire JSON (schema v1) the upload would send.
                    ride_id, ride_secret and chunking come with the upload queue (W12).
"""
}
