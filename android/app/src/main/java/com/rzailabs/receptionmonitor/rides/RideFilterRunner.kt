package com.rzailabs.receptionmonitor.rides

import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.privacy.FilterResult
import com.rzailabs.receptionmonitor.privacy.PhonePrivacy
import com.rzailabs.receptionmonitor.privacy.RawRecordingAdapter
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import com.rzailabs.receptionmonitor.recorder.store.RideStore

/** A finished recording, its raw ticks and what the privacy filter made of them. */
data class FilteredRecording(
    val summary: RecordingSummary,
    val ticks: List<RawTick>,
    val result: FilterResult,
)

/**
 * Runs the privacy filter (W11) on a finished recording, through its public API only:
 * [RawRecordingAdapter] and [PhonePrivacy.filter].
 */
class RideFilterRunner(
    private val store: RideStore,
    private val privacy: () -> PhonePrivacy?,
) {
    sealed interface Outcome {
        data class Done(val recording: FilteredRecording) : Outcome
        /** The raw ticks are gone (7 day retention) or the recording is still open. */
        data object NoTicks : Outcome
        /** The geometry bundle did not load; nothing can be kept (F11). */
        data object NoGeometry : Outcome
    }

    suspend fun run(recordingId: String): Outcome {
        val summary = store.recording(recordingId) ?: return Outcome.NoTicks
        if (summary.ticksPurged || summary.endedWallMs == null) return Outcome.NoTicks
        val p = privacy() ?: return Outcome.NoGeometry
        val ticks = store.ticks(recordingId)
        val input = RawRecordingAdapter.toRecording(
            ticks = ticks,
            startElapsedMs = summary.startedElapsedMs,
            startWallMs = summary.startedWallMs,
            filterVersion = p.filterVersion,
            geomVersion = p.geomVersion,
        )
        return Outcome.Done(FilteredRecording(summary, ticks, p.filter.filter(input)))
    }
}
