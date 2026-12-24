package com.rzailabs.receptionmonitor.upload

import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.model.NetworkIdentity
import com.rzailabs.receptionmonitor.model.RadioReading
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.model.TickReadings
import com.rzailabs.receptionmonitor.model.Transport
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.store.RecordingOrigin
import com.rzailabs.receptionmonitor.recorder.store.RideStore
import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long

/** Records a real ride that the filter keeps, left open when [finish] is false. Returns how to end it. */
suspend fun RideStore.addRealRide(
    id: String,
    origin: RecordingOrigin? = RecordingOrigin(1, "0.1.0", "15"),
    finish: Boolean = true,
): suspend () -> Unit {
    val rec = Json.parseToJsonElement(File(System.getProperty("schemaDir")!!, "fixtures/privacy/cases/e-grid-break-012.json").readText())
        .jsonObject.getValue("recording").jsonObject
    val wall0 = rec.getValue("wall_ms_at_t0").jsonPrimitive.long
    val base = 9_000_000L
    createRecording(id, wall0, base, origin)
    val readings = TickReadings(
        radio = RadioReading(Rat.LTE, inService = true, dataState = DataState.CONNECTED, transport = Transport.CELLULAR, rsrp = -100),
        network = NetworkIdentity.cleaned("42502", "Cellcom", "42502", false, false),
        device = DeviceReading(batteryPct = 80, charging = false, screenOn = false),
    )
    var last = 0L
    rec.getValue("ticks").jsonArray.forEachIndexed { i, el ->
        val a = el.jsonArray
        last = a[0].jsonPrimitive.long
        val fix = if (a.size == 1) null else RawFix(
            lat = a[1].jsonPrimitive.double, lon = a[2].jsonPrimitive.double,
            accuracyM = a[3].takeIf { it !is JsonNull }?.jsonPrimitive?.double?.toFloat(),
            speedMps = a[5].takeIf { it !is JsonNull }?.jsonPrimitive?.double?.toFloat(),
            elapsedMs = base + a[4].jsonPrimitive.long, wallMs = wall0 + a[4].jsonPrimitive.long,
        )
        appendTick(id, RawTick(i, base + last, wall0 + last, fix, readings), freshFix = fix != null)
    }
    val end: suspend () -> Unit = { finishRecording(id, wall0 + last, base + last, EndReason.USER) }
    if (finish) end()
    return end
}
