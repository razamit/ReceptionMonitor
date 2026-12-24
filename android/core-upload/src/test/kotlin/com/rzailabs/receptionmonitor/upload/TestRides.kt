package com.rzailabs.receptionmonitor.upload

import com.networknt.schema.InputFormat
import com.networknt.schema.SchemaLocation
import com.networknt.schema.SchemaRegistry
import com.networknt.schema.SpecificationVersion
import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.model.NetworkIdentity
import com.rzailabs.receptionmonitor.model.ProbeReading
import com.rzailabs.receptionmonitor.model.RadioReading
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.model.ThroughputReading
import com.rzailabs.receptionmonitor.model.TickReadings
import com.rzailabs.receptionmonitor.model.Transport
import com.rzailabs.receptionmonitor.privacy.FilterParams
import com.rzailabs.receptionmonitor.privacy.FilterRecording
import com.rzailabs.receptionmonitor.privacy.GeometryBundle
import com.rzailabs.receptionmonitor.privacy.PrivacyFilter
import com.rzailabs.receptionmonitor.privacy.RawRecordingAdapter
import com.rzailabs.receptionmonitor.upload.chunk.Gzip
import com.rzailabs.receptionmonitor.upload.chunk.HeaderContext
import java.io.File
import kotlin.random.Random
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import kotlinx.serialization.json.longOrNull

/** A recording made of raw ticks, as the recorder stores it. */
class TestRecording(val ticks: List<RawTick>, val startElapsedMs: Long, val startWallMs: Long, val geomVersion: String) {
    /** The recording as the filter takes it, on the case's own geometry version. */
    fun toFilterInput(): FilterRecording = RawRecordingAdapter.toRecording(ticks, startElapsedMs, startWallMs, 1, geomVersion)
}

/** Shared inputs: the schema folder, the filter on the case's geometry, recordings with readings. */
object TestRides {
    val schemaDir = File(System.getProperty("schemaDir") ?: error("schemaDir system property not set"))
    val params: UploadParams by lazy { UploadParams.fromParamsJson(File(schemaDir, "params.json").readText()) }
    private val filterParams by lazy { FilterParams.fromParamsJson(File(schemaDir, "params.json").readText()) }
    private val filters = mutableMapOf<String, PrivacyFilter>()

    val ctx = HeaderContext(appVersion = "0.1.0", osVersion = "16", deviceMaker = "samsung", deviceModel = "SM-S921B", consentVersion = 1)

    fun filter(geometry: String): PrivacyFilter = filters.getOrPut(geometry) {
        PrivacyFilter(GeometryBundle.parse(File(schemaDir, "geometry/$geometry/phone_bundle.json").readText()), filterParams)
    }

    /** A privacy fixture case on real geometry as raw ticks, with readings from [readings]. */
    fun fromCase(
        name: String,
        readings: (index: Int) -> TickReadings = { i -> readingsFor(i) },
    ): Pair<PrivacyFilter, TestRecording> {
        val root = Json.parseToJsonElement(File(schemaDir, "fixtures/privacy/cases/$name.json").readText()).jsonObject
        val geometry = root.getValue("case").jsonObject.getValue("geometry").jsonPrimitive.content
        val rec = root.getValue("recording").jsonObject
        val wall0 = rec.getValue("wall_ms_at_t0").jsonPrimitive.long
        val base = 9_000_000L
        val ticks = rec.getValue("ticks").jsonArray.mapIndexed { i, el ->
            val a = el.jsonArray
            val t = a[0].jsonPrimitive.long
            val fix = if (a.size == 1) null else RawFix(
                lat = a[1].prim()!!.doubleOrNull!!,
                lon = a[2].prim()!!.doubleOrNull!!,
                accuracyM = a[3].prim()?.doubleOrNull?.toFloat(),
                speedMps = a[5].prim()?.doubleOrNull?.toFloat(),
                elapsedMs = base + a[4].prim()!!.longOrNull!!,
                wallMs = wall0 + a[4].prim()!!.longOrNull!!,
                isMock = a[6].prim()?.booleanOrNull ?: false,
            )
            RawTick(index = i, elapsedMs = base + t, wallMs = wall0 + t, fix = fix, readings = readings(i))
        }
        return filter(geometry) to TestRecording(ticks, base, wall0, geometry)
    }

    /** Readings of a phone on Cellcom with every part filled, varied per tick. */
    fun readingsFor(i: Int, mccmnc: String? = "42502"): TickReadings {
        val r = Random(i)
        return TickReadings(
            radio = RadioReading(
                rat = if (i % 7 == 0) Rat.NR else Rat.LTE, inService = true, dataState = DataState.CONNECTED,
                transport = Transport.CELLULAR, rsrp = -80 - r.nextInt(40), rsrq = -5 - r.nextInt(10), sinr = r.nextInt(20),
                pci = r.nextInt(504), band = 3, cellInfoAgeMs = r.nextInt(5000), cellId = 1_000_000L + i,
            ),
            network = NetworkIdentity.cleaned(mccmnc, "Cellcom", "42502", false, false),
            probe = if (i % 3 == 0) ProbeReading(probeOk = true, latencyMs = 40.0 + r.nextDouble() * 200, connReused = true, colo = "TLV") else null,
            throughput = if (i % 50 == 0) ThroughputReading(downKbps = 1000.0 + r.nextDouble() * 9000, downBytes = 1_048_576, downMs = 1200) else null,
            device = DeviceReading(batteryPct = 80, charging = false, screenOn = false),
        )
    }

    // ---- schema checks -----------------------------------------------------------------

    private val registry by lazy {
        val docs = File(schemaDir, "v1").listFiles { f -> f.name.endsWith(".schema.json") }!!
            .associate { "urn:receptionmonitor:v1:${it.name.removeSuffix(".schema.json")}" to it.readText() }
        SchemaRegistry.withDefaultDialect(SpecificationVersion.DRAFT_2020_12) { it.schemas(docs) }
    }

    /** Schema errors of a gzip body against `urn:receptionmonitor:v1:<name>`. */
    fun schemaErrors(name: String, gzipBody: ByteArray): List<String> =
        registry.getSchema(SchemaLocation.of("urn:receptionmonitor:v1:$name"))
            .validate(Gzip.decompress(gzipBody).decodeToString(), InputFormat.JSON)
            .map { "${it.keyword} at ${it.instanceLocation}: ${it.message}" }

    fun json(gzipBody: ByteArray): JsonObject = Json.parseToJsonElement(Gzip.decompress(gzipBody).decodeToString()).jsonObject

    private fun JsonElement.prim(): JsonPrimitive? = (this as? JsonPrimitive)?.takeIf { it !is JsonNull }
}
