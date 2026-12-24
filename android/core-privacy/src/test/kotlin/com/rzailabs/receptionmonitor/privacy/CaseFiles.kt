package com.rzailabs.receptionmonitor.privacy

import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.double
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.longOrNull

/** One case file of schema/fixtures/privacy/ (format in its README). */
class PrivacyCase(
    val id: String,
    val geometry: String,
    val recording: FilterRecording,
    val expected: JsonObject,
)

/** Reads case files, bundles and params from the repo's schema/ folder. */
object CaseFiles {
    val schemaDir = File(System.getProperty("schemaDir") ?: error("schemaDir system property not set"))
    val fixtureDir = File(schemaDir, "fixtures/privacy")

    val params: FilterParams by lazy { FilterParams.fromParamsJson(File(schemaDir, "params.json").readText()) }

    /** `server_checks.c7_max_slow_stretch_s`, the limit of invariant 7. The filter does not read it. */
    val c7MaxSlowStretchS: Double by lazy {
        Json.parseToJsonElement(File(schemaDir, "params.json").readText()).jsonObject
            .getValue("server_checks").jsonObject.getValue("c7_max_slow_stretch_s").jsonPrimitive.double
    }

    private val bundles = mutableMapOf<String, GeometryBundle>()
    private val filters = mutableMapOf<String, PrivacyFilter>()

    fun bundle(name: String): GeometryBundle = bundles.getOrPut(name) {
        val file = if (name.startsWith("synthetic.")) File(fixtureDir, "geometry/$name.json")
        else File(schemaDir, "geometry/$name/phone_bundle.json")
        GeometryBundle.parse(file.readText())
    }

    fun filter(name: String): PrivacyFilter = filters.getOrPut(name) { PrivacyFilter(bundle(name), params) }

    fun read(file: File): PrivacyCase {
        val root = Json.parseToJsonElement(file.readText()).jsonObject
        val case = root.getValue("case").jsonObject
        val rec = root.getValue("recording").jsonObject
        return PrivacyCase(
            id = case.getValue("case_id").jsonPrimitive.content,
            geometry = case.getValue("geometry").jsonPrimitive.content,
            recording = FilterRecording(
                filterVersion = rec["filter_version"]?.prim()?.intOrNull,
                geomVersion = rec["geom_version"]?.prim()?.takeIf { it.isString }?.content,
                wallMsAtT0 = rec["wall_ms_at_t0"]?.prim()?.longOrNull,
                ticks = rec.getValue("ticks").jsonArray.map { tick(it.jsonArray) },
            ),
            expected = root.getValue("expected").jsonObject,
        )
    }

    /** `[t_ms]` or `[t_ms, lat, lon, acc_m, fix_t_ms, speed_mps, mock]`. */
    fun tick(a: JsonArray): FilterTick {
        val t = a[0].prim()?.longOrNull
        if (a.size == 1) return FilterTick(t)
        val speed = a[5]
        return FilterTick(
            t,
            FilterFix(
                lat = a[1].prim()?.doubleOrNull,
                lon = a[2].prim()?.doubleOrNull,
                accM = a[3].prim()?.doubleOrNull,
                fixTMs = a[4].prim()?.longOrNull,
                speedMps = speed.prim()?.doubleOrNull,
                speedPresent = speed !is JsonNull,
                mock = a[6].prim()?.booleanOrNull,
            ),
        )
    }

    private fun JsonElement.prim(): JsonPrimitive? = (this as? JsonPrimitive)?.takeIf { it !is JsonNull }
}
