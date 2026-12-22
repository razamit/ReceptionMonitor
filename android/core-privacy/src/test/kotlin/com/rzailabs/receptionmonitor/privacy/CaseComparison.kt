package com.rzailabs.receptionmonitor.privacy

import kotlin.math.abs
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.double
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long

/**
 * The pass rule of SPEC.md section 5 and the fixture README: exact on status, legs,
 * stations, times, ticks and sources; 0.00001 degrees on positions; 0.1 m on lateral.
 * Returns the differences, empty when the case passes.
 */
object CaseComparison {
    private const val DEG = 0.00001 + 1e-9
    private const val LATERAL = 0.1 + 1e-9

    fun compare(got: FilterResult, exp: JsonObject): List<String> {
        val out = mutableListOf<String>()
        val status = exp.getValue("status").jsonPrimitive.content
        if (status != (if (got.ok) "ok" else "error")) out += "status ${got.ok} ${got.error} vs $status ${exp["error"]}"
        if (status == "error") {
            val e = exp.getValue("error").jsonPrimitive.content
            if (got.error != e) out += "error ${got.error} vs $e"
        }
        val legs = exp.getValue("legs").jsonArray
        if (legs.size != got.legs.size) out += "leg count ${got.legs.size} vs ${legs.size}: ${got.legs.map { legText(it) }} vs $legs"
        for ((i, l) in legs.withIndex()) {
            val g = got.legs.getOrNull(i) ?: break
            val o = l.jsonObject
            val want = "${o.getValue("first_tick").jsonPrimitive.int}-${o.getValue("last_tick").jsonPrimitive.int} " +
                "${o.getValue("outcome").jsonPrimitive.content} e=${f7(o["f7_end"])} s=${f7(o["f7_start"])}"
            if (legText(g) != want) out += "leg $i ${legText(g)} vs $want"
        }
        val rides = exp.getValue("rides").jsonArray
        if (rides.size != got.rides.size) out += "ride count ${got.rides.size} vs ${rides.size}"
        for ((i, r) in rides.withIndex()) {
            val g = got.rides.getOrNull(i) ?: break
            compareRide(i, g, r.jsonObject, out)
        }
        return out
    }

    private fun compareRide(i: Int, g: FilteredRide, o: JsonObject, out: MutableList<String>) {
        fun s(k: String) = o.getValue(k).jsonPrimitive.content
        if (g.fromStation != s("from_station") || g.toStation != s("to_station")) {
            out += "ride $i stations ${g.fromStation}-${g.toStation} vs ${s("from_station")}-${s("to_station")}"
        }
        if (g.startedHour != s("started_hour")) out += "ride $i started_hour ${g.startedHour} vs ${s("started_hour")}"
        if (g.durationS != o.getValue("duration_s").jsonPrimitive.long) out += "ride $i duration ${g.durationS} vs ${s("duration_s")}"
        if (g.sampleCount != o.getValue("sample_count").jsonPrimitive.int) out += "ride $i sample_count ${g.sampleCount} vs ${s("sample_count")}"
        for ((k, v) in listOf("lateral_p50_m" to g.lateralP50M, "lateral_p90_m" to g.lateralP90M)) {
            val e = o[k]?.jsonPrimitive?.doubleOrNull
            if ((e == null) != (v == null) || (e != null && abs(e - v!!) > LATERAL)) out += "ride $i $k $v vs $e"
        }
        val samples = o.getValue("samples").jsonArray
        if (samples.size != g.samples.size) out += "ride $i samples ${g.samples.size} vs ${samples.size}"
        var reported = 0
        for ((k, el) in samples.withIndex()) {
            val gs = g.samples.getOrNull(k) ?: break
            val a = el.jsonArray
            val diff = sampleDiff(gs, a)
            if (diff != null && reported++ < 3) out += "ride $i sample $k $diff"
        }
    }

    private fun sampleDiff(g: RideSample, a: JsonArray): String? {
        val tick = a[0].jsonPrimitive.int
        val off = a[1].jsonPrimitive.long
        val lat = a[2].jsonPrimitive.double
        val lon = a[3].jsonPrimitive.double
        val src = a[4].jsonPrimitive.content
        val acc = (a[7] as? JsonNull)?.let { null } ?: a[7].jsonPrimitive.doubleOrNull
        val spd = (a[8] as? JsonNull)?.let { null } ?: a[8].jsonPrimitive.doubleOrNull
        val ok = g.tick == tick && g.tOffsetS == off && abs(g.lat - lat) <= DEG && abs(g.lon - lon) <= DEG &&
            g.locSource.wire == src && g.accuracyM == acc && g.speedMps == spd
        if (ok) return null
        return "got [${g.tick},${g.tOffsetS},${g.lat},${g.lon},${g.locSource.wire},${g.line},${"%.2f".format(g.m)},${g.accuracyM},${g.speedMps}] want $a"
    }

    private fun legText(l: LegReport) =
        "${l.firstTick}-${l.lastTick} ${l.outcome.wire} e=${l.f7End?.let { "${it.station}/${it.mode}" }} " +
            "s=${l.f7Start?.let { "${it.station}/${it.mode}" }}"

    private fun f7(e: kotlinx.serialization.json.JsonElement?): String? {
        val o = (e as? JsonObject) ?: return null
        return "${o.getValue("station").jsonPrimitive.content}/${o.getValue("mode").jsonPrimitive.content}"
    }
}
