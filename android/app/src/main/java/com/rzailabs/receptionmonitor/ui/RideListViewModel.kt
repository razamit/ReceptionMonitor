package com.rzailabs.receptionmonitor.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.store.RecordingState
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import com.rzailabs.receptionmonitor.rides.FilterSummary
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

/** One row of My rides. */
data class RideRow(
    val id: String,
    val started: String,
    val duration: String?,
    val recording: Boolean,
    val ticks: Int,
    val fixTicks: Int,
    val endReason: EndReason?,
    val purged: Boolean,
    /** Null until the filter ran on this recording. */
    val filter: FilterSummary? = null,
) {
    val finished: Boolean get() = !recording
}

/**
 * The rider's own recordings, newest first, with what the filter kept. Location stays
 * out of the list. [onFinished] asks for a filter summary of each finished recording.
 */
class RideListViewModel(
    recordings: Flow<List<RecordingSummary>>,
    summaries: Flow<Map<String, FilterSummary>> = flowOf(emptyMap()),
    private val zone: ZoneId = ZoneId.systemDefault(),
    private val locale: Locale = Locale.getDefault(),
    private val onFinished: (String) -> Unit = {},
    private val deleteRide: suspend (String) -> Unit = {},
) : ViewModel() {

    private val _deleteFailed = MutableStateFlow(false)

    /** A delete could not be stored (a full disk, a database error); shown until dismissed. */
    val deleteFailed: StateFlow<Boolean> = _deleteFailed.asStateFlow()

    fun dismissDeleteFailed() {
        _deleteFailed.value = false
    }

    /** Deletes the recording and its raw ticks from the phone, and its uploaded rides. */
    fun delete(id: String) {
        viewModelScope.launch {
            try {
                deleteRide(id)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // Never the end of the process: a recording may be running in it.
                _deleteFailed.value = true
            }
        }
    }

    val rows: StateFlow<List<RideRow>> = combine(recordings, summaries) { list, sums ->
        list.map { s ->
            val row = toRow(s).copy(filter = sums[s.id])
            if (row.finished && row.filter == null) onFinished(s.id)
            row
        }
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), emptyList())

    fun toRow(summary: RecordingSummary): RideRow = RideRow(
        id = summary.id,
        started = DateTimeFormatter.ofPattern("d MMM yyyy, HH:mm", locale)
            .format(Instant.ofEpochMilli(summary.startedWallMs).atZone(zone)),
        duration = summary.durationS?.let(RecorderViewModel::formatDuration),
        recording = summary.state == RecordingState.RECORDING,
        ticks = summary.tickCount,
        fixTicks = summary.fixCount,
        endReason = summary.endReason,
        purged = summary.ticksPurged,
    )
}
