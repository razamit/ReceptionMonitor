package com.rzailabs.receptionmonitor.rides

import com.rzailabs.receptionmonitor.privacy.FilterResult
import com.rzailabs.receptionmonitor.privacy.RideSample
import java.util.concurrent.ConcurrentHashMap
import kotlin.math.asin
import kotlin.math.cos
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

/** What the filter kept from one recording, for the My rides list. */
sealed interface FilterSummary {
    data class Kept(
        val rides: Int,
        val keptKm: Double,
        val samples: Int,
        val stations: List<String>,
    ) : FilterSummary
    /** The filter failed closed (F11) with this code; nothing would be uploaded. */
    data class Failed(val code: String) : FilterSummary
    data object NoTicks : FilterSummary
    data object NoGeometry : FilterSummary
}

/**
 * Runs the filter once per finished recording and keeps the summaries in memory.
 * Callers run [summarize] off the main thread.
 */
class RideSummaryManager(private val runner: RideFilterRunner) {

    private val _summaries = MutableStateFlow<Map<String, FilterSummary>>(emptyMap())
    val summaries: StateFlow<Map<String, FilterSummary>> = _summaries.asStateFlow()
    private val inFlight = ConcurrentHashMap.newKeySet<String>()

    suspend fun summarize(recordingId: String) {
        if (recordingId in _summaries.value || !inFlight.add(recordingId)) return
        try {
            val summary = when (val o = runner.run(recordingId)) {
                is RideFilterRunner.Outcome.Done -> of(o.recording.result)
                RideFilterRunner.Outcome.NoTicks -> FilterSummary.NoTicks
                RideFilterRunner.Outcome.NoGeometry -> FilterSummary.NoGeometry
            }
            _summaries.update { it + (recordingId to summary) }
        } finally {
            inFlight.remove(recordingId)
        }
    }

    fun forget(recordingId: String) = _summaries.update { it - recordingId }

    companion object {
        fun of(result: FilterResult): FilterSummary {
            if (!result.ok) return FilterSummary.Failed(result.error ?: "internal")
            return FilterSummary.Kept(
                rides = result.rides.size,
                keptKm = result.rides.sumOf { pathKm(it.samples) },
                samples = result.rides.sumOf { it.sampleCount },
                stations = result.rides.flatMap { listOf(it.fromStation, it.toStation) },
            )
        }

        /** Length of the kept track: great circle steps between consecutive samples. */
        fun pathKm(samples: List<RideSample>): Double =
            samples.zipWithNext { a, b -> haversineKm(a.lat, a.lon, b.lat, b.lon) }.sum()

        fun haversineKm(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
            val r = 6371.0088
            val dLat = Math.toRadians(lat2 - lat1)
            val dLon = Math.toRadians(lon2 - lon1)
            val h = sin(dLat / 2).pow(2) + cos(Math.toRadians(lat1)) * cos(Math.toRadians(lat2)) * sin(dLon / 2).pow(2)
            return 2 * r * asin(sqrt(h))
        }
    }
}
