package com.rzailabs.receptionmonitor.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.rzailabs.receptionmonitor.model.ProbeReading
import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.ThroughputReading
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.session.GpsState
import com.rzailabs.receptionmonitor.recorder.session.RecorderStatus
import com.rzailabs.receptionmonitor.status.CorridorState
import com.rzailabs.receptionmonitor.status.LiveValues
import com.rzailabs.receptionmonitor.status.LiveValuesMapper
import com.rzailabs.receptionmonitor.status.Remembered
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.scan
import kotlinx.coroutines.flow.stateIn

enum class RecorderPhase { IDLE, STARTING, RECORDING, STOPPING }

/** What the recording screen shows. Plain values; the screen only lays them out. */
data class RecorderUiState(
    val phase: RecorderPhase = RecorderPhase.IDLE,
    val running: String? = null,
    val ticks: Int = 0,
    val freshFixTicks: Int = 0,
    val gps: GpsLine? = null,
    val lastEnd: EndReason? = null,
    val corridor: CorridorState? = null,
    val live: LiveValues? = null,
) {
    val canStart: Boolean get() = phase == RecorderPhase.IDLE
    val canStop: Boolean get() = phase == RecorderPhase.RECORDING
}

sealed interface GpsLine {
    data object Waiting : GpsLine
    data class Fix(val accuracy: String, val ageS: Long) : GpsLine
    data class Lost(val ageS: Long) : GpsLine
}

/** The corridor judge as the screen needs it: null when the geometry did not load. */
fun interface CorridorCheck {
    fun isOnTrack(fix: RawFix): Boolean
}

/**
 * Live recording state for the main screen. Start and stop go through the service.
 * The last probe and throughput results stay on screen until the next ones arrive,
 * since a tick carries only the tests that finished during it.
 */
class RecorderViewModel(
    status: Flow<RecorderStatus>,
    private val corridor: CorridorCheck? = null,
) : ViewModel() {

    private data class Acc(
        val status: RecorderStatus = RecorderStatus.Idle(),
        val recordingId: String? = null,
        val probe: Remembered<ProbeReading>? = null,
        val throughput: Remembered<ThroughputReading>? = null,
    )

    val uiState: StateFlow<RecorderUiState> = status
        .scan(Acc()) { acc, s -> remember(acc, s) }
        .map { toUiState(it.status, corridor, it.probe, it.throughput) }
        // Eagerly: the remembered test results must survive the screen being off, when the
        // screen stops collecting (W17a review item 6).
        .stateIn(viewModelScope, SharingStarted.Eagerly, RecorderUiState())

    private fun remember(acc: Acc, s: RecorderStatus): Acc {
        if (s !is RecorderStatus.Recording) return acc.copy(status = s)
        val same = acc.recordingId == s.recordingId
        val readings = s.readings
        return Acc(
            status = s,
            recordingId = s.recordingId,
            probe = readings?.probe?.let { Remembered(it, s.runningS) } ?: acc.probe.takeIf { same },
            throughput = readings?.throughput?.let { Remembered(it, s.runningS) } ?: acc.throughput.takeIf { same },
        )
    }

    companion object {
        fun toUiState(
            status: RecorderStatus,
            corridor: CorridorCheck? = null,
            probe: Remembered<ProbeReading>? = null,
            throughput: Remembered<ThroughputReading>? = null,
        ): RecorderUiState = when (status) {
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
                // Judge only a fix that is usable now; a stale one would say "on the
                // corridor" while the GPS line says there is no fix (tunnel).
                corridor = corridorState(status.lastFix.takeIf { status.gps == GpsState.FIX }, corridor),
                live = LiveValuesMapper.map(status.readings, probe, throughput, status.runningS),
            )
        }

        fun corridorState(fix: RawFix?, check: CorridorCheck?): CorridorState = when {
            check == null -> CorridorState.NO_GEOMETRY
            fix == null -> CorridorState.NO_FIX
            check.isOnTrack(fix) -> CorridorState.IN
            else -> CorridorState.OUT
        }

        fun formatDuration(seconds: Long): String {
            val h = seconds / 3600
            val m = (seconds % 3600) / 60
            val s = seconds % 60
            return if (h > 0) "%d:%02d:%02d".format(h, m, s) else "%d:%02d".format(m, s)
        }
    }
}
