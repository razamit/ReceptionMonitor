package com.rzailabs.receptionmonitor.export

import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.privacy.FilterTrace
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * The filter's per-tick trace as JSON, so a dropped tick can be explained without
 * running the filter again. Positions in [FilterTrace] follow the order of the ticks.
 */
object FilterTraceJson {
    fun toJson(trace: FilterTrace, ticks: List<RawTick>): JsonObject = buildJsonObject {
        put("moving_group_count", trace.movingGroupCount)
        put("runs", ranges(trace.runs))
        put("runs_with_kept_ride", ranges(trace.runsWithKeptRide))
        put("ticks", buildJsonArray {
            trace.classes.forEachIndexed { i, cls ->
                add(buildJsonObject {
                    put("pos", i)
                    put("tick", ticks.getOrNull(i)?.index)
                    put("class", cls.name.lowercase())
                    put("f1_usable", trace.usable.getOrNull(i))
                })
            }
        })
    }

    private fun ranges(list: List<IntRange>) = JsonArray(list.map { JsonArray(listOf(JsonPrimitive(it.first), JsonPrimitive(it.last))) })
}
