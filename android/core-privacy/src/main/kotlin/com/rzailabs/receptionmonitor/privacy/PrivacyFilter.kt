package com.rzailabs.receptionmonitor.privacy

import com.rzailabs.receptionmonitor.model.RawTick
import java.math.BigDecimal
import java.math.RoundingMode
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import kotlin.math.ceil

/**
 * What the property tests need beside the result (NI-1 window, NI-4 spans, invariant 5):
 * each tick's class and F1 verdict, the runs' ranges, the number of moving groups, and
 * per ride the tick span NI-4 cuts the recording to (SPEC.md section 5: the leg's range,
 * widened over an F5 split to the group on its other side, back to the start of F8a's
 * line memory, and to the F7 stretches).
 */
class FilterTrace(
    val classes: List<TickClass>,
    val usable: List<Boolean>,
    val runs: List<IntRange>,
    val runsWithKeptRide: List<IntRange>,
    val movingGroupCount: Int,
    val rideSpans: List<IntRange>,
)

/**
 * The privacy filter of schema/privacy/SPEC.md, filter_version 1: a pure function of
 * the recording, the geometry bundle and the parameters. No clock, no randomness, no
 * I/O. Any failure gives `error` with no rides (F11). Ride IDs and secrets are made by
 * the caller.
 */
class PrivacyFilter(
    geometry: GeometryBundle?,
    private val params: FilterParams,
) {
    /** Every rule works on the bundle with its same place stations merged (F6). */
    private val bundle = geometry?.samePlace(params.f6SamePlace)
    private val graph = bundle?.let { TrackGraph(it) }
    private val progress = bundle?.let { ProgressCounter(it, params) }
    private val near = bundle?.let { NearStations(it, graph!!, params) }

    fun filter(rec: FilterRecording): FilterResult = filterTraced(rec).first

    /**
     * The only source of rides for the upload (W12): runs the filter on the recorder's raw
     * ticks and returns the kept legs as [KeptRide]s, which nothing else can make.
     */
    fun keepForUpload(ticks: List<RawTick>, startElapsedMs: Long, startWallMs: Long): KeptRides =
        KeptRides.select(this, bundle?.geomVersion ?: "", params.filterVersion, ticks, startElapsedMs, startWallMs)

    fun filterTraced(rec: FilterRecording): Pair<FilterResult, FilterTrace?> = try {
        run(rec)
    } catch (e: FilterFailure) {
        FilterResult.failed(e.code) to null
    } catch (e: Exception) {
        FilterResult.failed(FilterError.INTERNAL) to null
    } catch (e: StackOverflowError) {
        FilterResult.failed(FilterError.INTERNAL) to null
    }

    private fun run(rec: FilterRecording): Pair<FilterResult, FilterTrace> {
        val b = bundle ?: throw FilterFailure(FilterError.NO_GEOMETRY)
        val g = graph!!
        val classifier = TickClassifier(b, params)
        classifier.validate(rec)
        val infos = classifier.classify(rec.ticks!!)
        val zones = StationZones(b, g)
        val runs = RunBuilder(b, g, progress!!, params).build(infos)
        val splitter = LegSplitter(b, zones, params, infos)
        val legs = mutableListOf<Leg>()
        var groupCount = 0
        for (r in runs) {
            val groups = splitter.movingGroups(r)
            groupCount += groups.size
            legs += splitter.legs(r, groups)
        }

        val f7 = UndergroundExtension(b, g, params, infos, zones, near!!)
        val clipper = StationClipper(zones, params)
        val reports = mutableListOf<LegReport>()
        val rides = mutableListOf<FilteredRide>()
        val keptRuns = mutableSetOf<Run>()
        val spans = mutableListOf<IntRange>()
        var takenUntil = -1
        for (leg in legs) {
            if (leg.outcome != LegOutcome.KEPT) {
                reports += LegReport(leg.firstTick, leg.lastTick, leg.outcome)
                continue
            }
            val end = f7.arrival(leg, takenUntil)
            val start = f7.departure(leg, takenUntil)
            end?.let { takenUntil = it.ticks.last().first }
            val placed = LegPositioner.place(leg, infos, start, end)
            val clip = clipper.clip(placed, start, end)
            var outcome = LegOutcome.KEPT
            if (clip == null) {
                outcome = LegOutcome.ONE_STATION
            } else {
                outcome = minimum(clip, g)
                if (outcome == LegOutcome.KEPT) {
                    rides += ride(clip, rec.wallMsAtT0!!, infos)
                    keptRuns += leg.run
                    spans += cutSpan(leg, infos, start, end)
                }
            }
            reports += LegReport(
                leg.firstTick, leg.lastTick, outcome,
                f7End = end?.let { F7Mark(b.stations[it.station].id, it.mode) },
                f7Start = start?.let { F7Mark(b.stations[it.station].id, it.mode) },
            )
        }
        val trace = FilterTrace(
            classes = infos.map { it.cls },
            usable = infos.map { it.nearest != null },
            runs = runs.map { it.firstTick..it.lastTick },
            runsWithKeptRide = runs.filter { it in keptRuns }.map { it.firstTick..it.lastTick },
            movingGroupCount = groupCount,
            rideSpans = spans,
        )
        return FilterResult(ok = true, error = null, legs = reports, rides = rides) to trace
    }

    /**
     * NI-4's span for the ride of [leg] (SPEC.md section 5, the model's `_cut_span`): the
     * leg's range; over an F5 split at either end of its split range to the whole moving
     * group on the other side; back to the latest on fix at or before that start that F8a
     * places on its nearest track (the line memory starts there); then the F7 stretches.
     */
    private fun cutSpan(leg: Leg, infos: List<TickInfo>, start: Extension?, end: Extension?): IntRange {
        val fx = leg.run.fixes
        var lo = leg.firstTick
        var hi = leg.lastTick
        leg.groups.lastOrNull { fx[it.fixes.last()].tick < leg.splitFirst }?.let { lo = minOf(lo, fx[it.fixes.first()].tick) }
        leg.groups.firstOrNull { fx[it.fixes.last()].tick > leg.splitLast }?.let { hi = maxOf(hi, fx[it.fixes.last()].tick) }
        lo = fx.last { f ->
            val hit = infos[f.tick].nearest!!
            f.tick <= lo && f.pos == TrackPos(hit.line, hit.m)
        }.tick
        start?.let { lo = minOf(lo, it.stretch.first) }
        end?.let { hi = maxOf(hi, it.stretch.last) }
        return lo..hi
    }

    /** F10. */
    private fun minimum(clip: Clip, g: TrackGraph): LegOutcome {
        val n = clip.kept.size
        if (n > params.f10MaxTicks) return LegOutcome.TOO_LONG
        if (n < params.f10MinTicks) return LegOutcome.TOO_SHORT
        val length = g.step(clip.kept.first().pos, clip.kept.last().pos)?.length ?: return LegOutcome.TOO_SHORT
        if (length < params.f10MinLengthM) return LegOutcome.TOO_SHORT
        return LegOutcome.KEPT
    }

    /** F9. */
    private fun ride(clip: Clip, wallMsAtT0: Long, infos: List<TickInfo>): FilteredRide {
        val b = bundle!!
        val t0 = infos[clip.kept.first().tick].tMs
        val samples = clip.kept.map { pl ->
            val pt = b.pointAt(pl.pos)
            val fx = pl.onFix?.let { infos[it.tick].fix }
            RideSample(
                tick = pl.tick,
                tOffsetS = Math.floorDiv(infos[pl.tick].tMs - t0, 1000L),
                lat = round(pt[0], params.f9CoordDecimals),
                lon = round(pt[1], params.f9CoordDecimals),
                locSource = pl.source,
                line = b.lines[pl.pos.line].id,
                m = pl.pos.m,
                accuracyM = fx?.accM,
                speedMps = fx?.takeIf { it.speedPresent && it.speedMps!! >= 0 }?.speedMps,
            )
        }
        val lateral = clip.kept.mapNotNull { it.onFix?.d }.sorted()
        fun rank(pct: Int): Double? {
            if (lateral.isEmpty()) return null
            val k = maxOf(1, ceil(pct / 100.0 * lateral.size).toInt())
            return round(lateral[k - 1], params.f9LateralDecimals)
        }
        return FilteredRide(
            fromStation = b.stations[clip.fromStation].id,
            toStation = b.stations[clip.toStation].id,
            startedHour = startedHour(wallMsAtT0 + t0),
            durationS = samples.last().tOffsetS,
            sampleCount = samples.size,
            lateralP50M = rank(50),
            lateralP90M = rank(90),
            samples = samples,
        )
    }

    companion object {
        private val ISRAEL = ZoneId.of("Asia/Jerusalem")
        private val HOUR = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH':00:00'xxx")

        /** The start of the hour in Israel time that holds [wallMs], with its UTC offset. */
        fun startedHour(wallMs: Long): String =
            Instant.ofEpochMilli(wallMs).atZone(ISRAEL).withMinute(0).withSecond(0).withNano(0).format(HOUR)

        /** Half-even on the exact binary value, as Python's round() does. */
        fun round(x: Double, decimals: Int): Double =
            BigDecimal(x).setScale(decimals, RoundingMode.HALF_EVEN).toDouble()
    }
}
