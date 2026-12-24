package com.rzailabs.receptionmonitor.privacy

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

/** A position on the track: a line and a chainage on it (SPEC.md section 2). */
data class TrackPos(val line: Int, val m: Double)

/** Distance of a point to a line, with the chainage of the nearest point. */
data class LineHit(val line: Int, val d: Double, val m: Double)

/** Metres per degree of longitude ([kx]) and of latitude ([ky]) at one latitude. */
class Scale(val kx: Double, val ky: Double)

class TrackLine(
    val id: String,
    val lengthM: Double,
    /** Vertices as parallel arrays: longitude, latitude, chainage. */
    val lon: DoubleArray,
    val lat: DoubleArray,
    val ms: DoubleArray,
    val tunnels: List<DoubleArray>,
)

class StationOn(val line: Int, val m: Double, val zoneFrom: Double, val zoneTo: Double)

class Station(val id: String, val underground: Boolean, val on: List<StationOn>)

class Junction(val a: Int, val aM: Double, val b: Int, val bM: Double)

/**
 * The phone geometry bundle (`phone_bundle.json`). Line order in the file is the bundle
 * order used for every tie. Holds the distance formula of SPEC.md section 2.
 */
class GeometryBundle(
    val geomVersion: String,
    val lines: List<TrackLine>,
    val stations: List<Station>,
    val junctions: List<Junction>,
) {
    /** Distance from a point to one line: smallest over its segments, lower index on a tie. */
    fun lineDistance(line: Int, lat: Double, lon: Double): LineHit {
        val l = lines[line]
        var bestD = Double.POSITIVE_INFINITY
        var bestM = 0.0
        for (k in 0 until l.ms.size - 1) {
            val latA = l.lat[k]
            val lonA = l.lon[k]
            val latB = l.lat[k + 1]
            val lonB = l.lon[k + 1]
            val scale = scaleAt((latA + latB) / 2)
            val kx = scale.kx
            val ky = scale.ky
            val x = (lon - lonA) * kx
            val y = (lat - latA) * ky
            val bx = (lonB - lonA) * kx
            val by = (latB - latA) * ky
            val len2 = bx * bx + by * by
            val t = if (len2 == 0.0) 0.0 else ((x * bx + y * by) / len2).coerceIn(0.0, 1.0)
            val dx = x - t * bx
            val dy = y - t * by
            val d = sqrt(dx * dx + dy * dy)
            if (d < bestD) {
                bestD = d
                bestM = l.ms[k] + t * (l.ms[k + 1] - l.ms[k])
            }
        }
        return LineHit(line, bestD, bestM)
    }

    /** The nearest track over all lines; the earlier line in bundle order on a tie. */
    fun nearestTrack(lat: Double, lon: Double): LineHit {
        var best: LineHit? = null
        for (i in lines.indices) {
            val hit = lineDistance(i, lat, lon)
            if (best == null || hit.d < best.d) best = hit
        }
        return best ?: throw FilterFailure(FilterError.NO_GEOMETRY)
    }

    /**
     * Coordinates `[lat, lon]` of a position, by interpolation on its segment. A junction's
     * `m` can lie past the last vertex of its line: only the point is clamped to the line,
     * the position keeps its `m` (it decides which zone the position lies in).
     */
    fun pointAt(pos: TrackPos): DoubleArray {
        val l = lines[pos.line]
        val last = l.ms.size - 1
        val m = pos.m.coerceIn(l.ms[0], l.ms[last])
        var k = 0
        while (k < last - 1 && !(l.ms[k] <= m && m <= l.ms[k + 1])) k++
        val span = l.ms[k + 1] - l.ms[k]
        val t = if (span == 0.0) 0.0 else (m - l.ms[k]) / span
        return doubleArrayOf(
            l.lat[k] + t * (l.lat[k + 1] - l.lat[k]),
            l.lon[k] + t * (l.lon[k + 1] - l.lon[k]),
        )
    }

    /**
     * The bundle as the filter sees it (F6, same place): the stations of each group in
     * [groups] are one station with the first id of the group that the bundle has, the place
     * in bundle order of its earliest member and the `on` entries of all members in bundle
     * order; it is underground when a member is. Ids the bundle lacks are skipped.
     */
    fun samePlace(groups: List<List<String>>): GeometryBundle {
        val known = stations.map { it.id }.toSet()
        val placeOf = HashMap<String, String>()
        for (group in groups) {
            val present = group.filter { it in known }
            for (id in present) placeOf[id] = present.first()
        }
        val members = stations.groupBy { placeOf[it.id] ?: it.id } // keeps bundle order
        if (members.size == stations.size) return this
        val merged = members.map { (id, all) -> Station(id, all.any { it.underground }, all.flatMap { it.on }) }
        return GeometryBundle(geomVersion, lines, merged, junctions)
    }

    fun lineIndex(id: String): Int = lineIndexById[id] ?: throw FilterFailure(FilterError.INTERNAL)

    private val lineIndexById: Map<String, Int> = lines.withIndex().associate { it.value.id to it.index }

    companion object {
        private const val A = 6378137.0
        private const val E2 = 0.00669437999014

        /**
         * Metres per degree at a latitude, left to right as SPEC.md section 2 writes it and
         * `w^1.5` as a power (the exact cases need the same doubles).
         */
        fun scaleAt(latDeg: Double): Scale {
            val phi = Math.toRadians(latDeg)
            val s = sin(phi)
            val w = 1 - E2 * (s * s)
            val ky = A * (1 - E2) / Math.pow(w, 1.5) * Math.PI / 180
            val kx = A / sqrt(w) * cos(phi) * Math.PI / 180
            return Scale(kx, ky)
        }

        /** Straight distance in metres between two points `[lat, lon]` (section 2). */
        fun pointDistance(p: DoubleArray, q: DoubleArray): Double {
            val scale = scaleAt((p[0] + q[0]) / 2)
            val dx = (q[1] - p[1]) * scale.kx
            val dy = (q[0] - p[0]) * scale.ky
            return sqrt(dx * dx + dy * dy)
        }

        /** Parses `phone_bundle.json` (or a synthetic bundle in the same format). */
        fun parse(text: String): GeometryBundle {
            val root = Json.parseToJsonElement(text).jsonObject
            val lineJson = root.getValue("lines").jsonArray
            val ids = lineJson.map { it.jsonObject.getValue("id").jsonPrimitive.content }
            val index = ids.withIndex().associate { it.value to it.index }
            fun idx(id: String) = index[id] ?: error("unknown line $id")
            val lines = lineJson.map { el ->
                val o = el.jsonObject
                val v = o.getValue("v").jsonArray
                require(v.size >= 2) { "line with fewer than 2 vertices" }
                TrackLine(
                    id = o.getValue("id").jsonPrimitive.content,
                    lengthM = o.getValue("length_m").jsonPrimitive.double,
                    lon = DoubleArray(v.size) { v[it].jsonArray[0].jsonPrimitive.double },
                    lat = DoubleArray(v.size) { v[it].jsonArray[1].jsonPrimitive.double },
                    ms = DoubleArray(v.size) { v[it].jsonArray[2].jsonPrimitive.double },
                    tunnels = (o["tunnels_m"] as? JsonArray ?: JsonArray(emptyList())).map { r ->
                        doubleArrayOf(r.jsonArray[0].jsonPrimitive.double, r.jsonArray[1].jsonPrimitive.double)
                    },
                )
            }
            val stations = root.getValue("stations").jsonArray.map { el ->
                val o = el.jsonObject
                Station(
                    id = o.getValue("id").jsonPrimitive.content,
                    underground = o["underground"]?.jsonPrimitive?.booleanOrNull ?: false,
                    on = o.getValue("on").jsonArray.map { e ->
                        val on = e.jsonObject
                        val zone = on.getValue("zone_m").jsonArray
                        StationOn(
                            line = idx(on.getValue("line").jsonPrimitive.content),
                            m = on.getValue("m").jsonPrimitive.double,
                            zoneFrom = zone[0].jsonPrimitive.double,
                            zoneTo = zone[1].jsonPrimitive.double,
                        )
                    },
                )
            }
            val junctions = (root["junctions"] as? JsonArray ?: JsonArray(emptyList())).map { el ->
                val o = el.jsonObject
                Junction(
                    a = idx(o.getValue("a").jsonPrimitive.content),
                    aM = o.getValue("a_m").jsonPrimitive.double,
                    b = idx(o.getValue("b").jsonPrimitive.content),
                    bM = o.getValue("b_m").jsonPrimitive.double,
                )
            }
            return GeometryBundle(root.getValue("geom_version").jsonPrimitive.content, lines, stations, junctions)
        }
    }
}
