package com.rzailabs.receptionmonitor.export

import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.privacy.FilterResult
import com.rzailabs.receptionmonitor.privacy.FilterTrace
import com.rzailabs.receptionmonitor.privacy.PhonePrivacy
import com.rzailabs.receptionmonitor.privacy.RawRecordingAdapter
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import kotlin.coroutines.cancellation.CancellationException

/** What the privacy filter made of a recording for the export; [error] when it could not run. */
data class FilterOutput(
    val result: FilterResult? = null,
    val trace: FilterTrace? = null,
    val error: String? = null,
)

/**
 * Runs the privacy filter for the export, best effort. Any failure becomes text in
 * [FilterOutput.error], so the raw ticks are exported whatever happens to the filter.
 */
object ExportFilterStep {
    fun run(summary: RecordingSummary, ticks: List<RawTick>, privacy: () -> PhonePrivacy?): FilterOutput = try {
        when {
            summary.endedWallMs == null -> FilterOutput(error = "The recording is still open; the filter runs only on a finished recording.")
            else -> {
                val p = privacy() ?: return FilterOutput(error = "The rail geometry bundle did not load, so the filter could not run.")
                val input = RawRecordingAdapter.toRecording(
                    ticks = ticks,
                    startElapsedMs = summary.startedElapsedMs,
                    startWallMs = summary.startedWallMs,
                    filterVersion = p.filterVersion,
                    geomVersion = p.geomVersion,
                )
                val (result, trace) = p.filter.filterTraced(input)
                FilterOutput(result, trace, error = result.error?.let { "The filter reported: $it" })
            }
        }
    } catch (e: CancellationException) {
        throw e
    } catch (e: Throwable) {
        FilterOutput(error = e.stackTraceToString())
    }
}
