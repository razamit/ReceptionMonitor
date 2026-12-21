package com.rzailabs.receptionmonitor.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.session.GpsState
import com.rzailabs.receptionmonitor.recorder.session.RecorderStatus
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn

enum class RecorderPhase { IDLE, STARTING, RECORDING, STOPPING }

/** What the recording card shows. Plain values; the screen only lays them out. */
data class RecorderUiState(
    val phase: RecorderPhase = RecorderPhase.IDLE,
    val running: String? = null,
    val ticks: Int = 0,
    val freshFixTicks: Int = 0,
    val gps: GpsLine? = null,
    val lastEnd: EndReason? = null,
) {
    val canStart: Boolean get() = phase == RecorderPhase.IDLE
    val canStop: Boolean get() = phase == RecorderPhase.RECORDING
}

sealed interface GpsLine {
    data object Waiting : GpsLine
    data class Fix(val accuracy: String, val ageS: Long) : GpsLine
    data class Lost(val ageS: Long) : GpsLine
}

/** Live recording state for the main screen. Start and stop go through the service. */
class RecorderViewModel(status: Flow<RecorderStatus>) : ViewModel() {

    val uiState: StateFlow<RecorderUiState> = status
        .map(::toUiState)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), RecorderUiState())

    companion object {
        fun toUiState(status: RecorderStatus): RecorderUiState = when (status) {
            is RecorderStatus.Idle -> RecorderUiState(RecorderPhase.IDLE, lastEnd = status.lastEnd)
            RecorderStatus.Starting -> RecorderUiState(RecorderPhase.STARTING)
            RecorderStatus.Stopping -> RecorderUiState(RecorderPhase.STOPPING)
            is RecorderStatus.Recording -> RecorderUiState(
                phase = RecorderPhase.RECORDING,
                running = formatDuration(status.runningS),
                ticks = status.tickCount,
                freshFixTicks = status.freshFixTicks,
                gps = when (status.gps) {
                    GpsState.WAITING -> GpsLine.Waiting
                    GpsState.FIX -> GpsLine.Fix(
                        accuracy = status.lastFix?.accuracyM?.let { "%.0f".format(it) } ?: "?",
                        ageS = status.lastFixAgeS ?: 0,
                    )
                    GpsState.LOST -> GpsLine.Lost(status.lastFixAgeS ?: 0)
                },
            )
        }

        fun formatDuration(seconds: Long): String {
            val h = seconds / 3600
            val m = (seconds % 3600) / 60
            val s = seconds % 60
            return if (h > 0) "%d:%02d:%02d".format(h, m, s) else "%d:%02d".format(m, s)
        }
    }
}
