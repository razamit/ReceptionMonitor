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
 * [samples] are all samples of the leg, also those whose tick has no radio reading.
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
) {
    val sampleCount: Int get() = samples.size

    internal companion object {
        @Suppress("LongParameterList")
        internal fun of(
            legIndex: Int, fromStation: String, toStation: String, startedHour: String,
            durationS: Int, lateralP50M: Double?, lateralP90M: Double?, geomVersion: String,
            filterVersion: Int, samples: List<KeptSample>,
        ) = KeptRide(
            legIndex, fromStation, toStation, startedHour, durationS, lateralP50M,
            lateralP90M, geomVersion, filterVersion, samples,
        )
    }
}

/**
 * The filter's answer for one recording in the form the upload takes. [error] is the
 * F11 code when the filter failed; then [rides] is empty.
 */
class KeptRides private constructor(
    val error: String?,
    val rides: List<KeptRide>,
) {
    companion object {
        /**
         * Runs [filter] on a recording and pairs every sample of every kept leg with its
         * tick's readings. Offsets, start hour and duration are the filter's own. Ticks
         * outside the kept legs are never read.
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
            if (!result.ok) return KeptRides(result.error, emptyList())
            return KeptRides(null, result.rides.mapIndexed { leg, ride -> keep(leg, ride, ticks, geomVersion, filterVersion) })
        }

        private fun keep(leg: Int, ride: FilteredRide, ticks: List<RawTick>, geomVersion: String, filterVersion: Int) =
            KeptRide.of(
                legIndex = leg,
                fromStation = ride.fromStation,
                toStation = ride.toStation,
                startedHour = ride.startedHour,
                durationS = ride.durationS.toInt(),
                lateralP50M = ride.lateralP50M,
                lateralP90M = ride.lateralP90M,
                geomVersion = geomVersion,
                filterVersion = filterVersion,
                samples = ride.samples.map { s ->
                    KeptSample.of(
                        tOffsetS = s.tOffsetS.toInt(),
                        position = PlacedPosition(
                            lat = s.lat,
                            lon = s.lon,
                            locSource = WireLocSource.valueOf(s.locSource.name),
                            accuracyM = s.accuracyM,
                            speedMps = s.speedMps,
                        ),
                        // The filter's tick numbers are positions in the recording it was given.
                        readings = ticks[s.tick].readings,
                    )
                },
            )
    }
}
