package com.rzailabs.receptionmonitor.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.store.RecordingState
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn

/** One row of the recordings list. */
data class RideRow(
    val id: String,
    val started: String,
    val duration: String?,
    val recording: Boolean,
    val ticks: Int,
    val fixTicks: Int,
    val endReason: EndReason?,
    val purged: Boolean,
)

/** The rider's own recordings, newest first. Location stays out of the list. */
class RideListViewModel(
    recordings: Flow<List<RecordingSummary>>,
    private val zone: ZoneId = ZoneId.systemDefault(),
    private val locale: Locale = Locale.getDefault(),
) : ViewModel() {

    val rows: StateFlow<List<RideRow>> = recordings
        .map { list -> list.map(::toRow) }
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), emptyList())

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
