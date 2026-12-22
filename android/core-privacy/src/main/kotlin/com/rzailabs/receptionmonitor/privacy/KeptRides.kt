package com.rzailabs.receptionmonitor.privacy

import com.rzailabs.receptionmonitor.model.PlacedPosition
import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.model.TickReadings
import com.rzailabs.receptionmonitor.model.LocSource as WireLocSource

/**
 * One sample the upload may send: the filter's track position for a kept tick plus that
 * tick's non-location readings. Only [KeptRides.select] makes one (private constructor),
 * so code outside this module cannot put a raw position into an upload.
 */
class KeptSample private constructor(
    val tOffsetS: Int,
    val position: PlacedPosition,
    val readings: TickReadings,
) {
    internal companion object {
        internal fun of(tOffsetS: Int, position: PlacedPosition, readings: TickReadings) =
            KeptSample(tOffsetS, position, readings)
    }
}

/**
 * One station-to-station leg the privacy filter kept, ready for the chunk builder
 * (core-upload). Built only by [KeptRides.select] from the filter's own output, so the
 * upload cannot be handed anything else (plan section 4, W12 S1).
 *
 * Every sample has a radio reading (the sample schema requires its radio fields).
 * [legIndex] is the ride's position in the filter's output for its recording.
 */
class KeptRide private constructor(
    val legIndex: Int,
    val fromStation: String,
    val toStation: String,
    val startedHour: String,
    val durationS: Int,
    val lateralP50M: Double?,
    val lateralP90M: Double?,
    val geomVersion: String,
    val filterVersion: Int,
    val samples: List<KeptSample>,
    /** Filter samples left out because their tick had no radio reading. */
    val droppedNoRadio: Int,
) {
    val sampleCount: Int get() = samples.size

    internal companion object {
        @Suppress("LongParameterList")
        internal fun of(
            legIndex: Int, fromStation: String, toStation: String, startedHour: String,
            durationS: Int, lateralP50M: Double?, lateralP90M: Double?, geomVersion: String,
            filterVersion: Int, samples: List<KeptSample>, droppedNoRadio: Int,
        ) = KeptRide(
            legIndex, fromStation, toStation, startedHour, durationS, lateralP50M,
            lateralP90M, geomVersion, filterVersion, samples, droppedNoRadio,
        )
    }
}

/**
 * The filter's answer for one recording in the form the upload takes. [error] is the
 * F11 code when the filter failed; then [rides] is empty. [unusable] counts kept legs
 * that had no sample with a radio reading, so nothing of them can be sent.
 */
class KeptRides private constructor(
    val error: String?,
    val rides: List<KeptRide>,
    val unusable: Int,
) {
    companion object {
        /**
         * Runs [filter] on a recording and keeps, per kept leg, the samples whose tick has
         * a radio reading. Ticks outside the kept legs are never read.
         *
         * When leading samples are left out, offsets are counted again from the new first
         * sample on the monotonic clock, `started_hour` is the hour of that sample and
         * `duration_s` the new last offset, so C2 (offsets start at 0) still holds.
         */
        internal fun select(
            filter: PrivacyFilter,
            geomVersion: String,
            filterVersion: Int,
            ticks: List<RawTick>,
            startElapsedMs: Long,
            startWallMs: Long,
        ): KeptRides {
            val rec = RawRecordingAdapter.toRecording(ticks, startElapsedMs, startWallMs, filterVersion, geomVersion)
            val result = filter.filter(rec)
            if (!result.ok) return KeptRides(result.error, emptyList(), 0)
            val out = mutableListOf<KeptRide>()
            var unusable = 0
            result.rides.forEachIndexed { leg, ride ->
                val kept = keep(leg, ride, ticks, startElapsedMs, startWallMs, geomVersion, filterVersion)
                if (kept == null) unusable++ else out += kept
            }
            return KeptRides(null, out, unusable)
        }

        private fun keep(
            leg: Int,
            ride: FilteredRide,
            ticks: List<RawTick>,
            startElapsedMs: Long,
            startWallMs: Long,
            geomVersion: String,
            filterVersion: Int,
        ): KeptRide? {
            // The filter's tick numbers are positions in the recording it was given.
            val withRadio = ride.samples.filter { ticks[it.tick].readings.radio != null }
            if (withRadio.isEmpty()) return null
            val first = withRadio.first()
            val rebased = first.tick != ride.samples.first().tick
            val t0Ms = ticks[first.tick].elapsedMs - startElapsedMs
            val samples = withRadio.map { s ->
                val offset = if (rebased) Math.floorDiv(ticks[s.tick].elapsedMs - startElapsedMs - t0Ms, 1000L) else s.tOffsetS
                KeptSample.of(
                    tOffsetS = offset.toInt(),
                    position = PlacedPosition(
                        lat = s.lat,
                        lon = s.lon,
                        locSource = WireLocSource.valueOf(s.locSource.name),
                        accuracyM = s.accuracyM,
                        speedMps = s.speedMps,
                    ),
                    readings = ticks[s.tick].readings,
                )
            }
            return KeptRide.of(
                legIndex = leg,
                fromStation = ride.fromStation,
                toStation = ride.toStation,
                startedHour = if (rebased) PrivacyFilter.startedHour(startWallMs + t0Ms) else ride.startedHour,
                durationS = samples.last().tOffsetS,
                lateralP50M = ride.lateralP50M,
                lateralP90M = ride.lateralP90M,
                geomVersion = geomVersion,
                filterVersion = filterVersion,
                samples = samples,
                droppedNoRadio = ride.samples.size - withRadio.size,
            )
        }
    }
}
