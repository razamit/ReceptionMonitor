package com.rzailabs.receptionmonitor.ui

import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.session.GpsState
import com.rzailabs.receptionmonitor.recorder.session.RecorderStatus
import com.rzailabs.receptionmonitor.recorder.store.RecordingState
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import java.time.ZoneId
import java.util.Locale
import kotlinx.coroutines.flow.emptyFlow
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ViewModelTest {

    private fun recording(gps: GpsState, age: Long?) = RecorderStatus.Recording(
        recordingId = "r", startedWallMs = 0, runningS = 3_725, tickCount = 745, freshFixTicks = 700,
        lastFix = RawFix(32.0, 35.0, accuracyM = 7.6f, elapsedMs = 0, wallMs = 0), lastFixAgeS = age, gps = gps,
    )

    @Test
    fun idleAllowsStartOnly() {
        val ui = RecorderViewModel.toUiState(RecorderStatus.Idle(EndReason.NO_FIX_AFTER_FIX))
        assertTrue(ui.canStart)
        assertFalse(ui.canStop)
        assertEquals(EndReason.NO_FIX_AFTER_FIX, ui.lastEnd)
    }

    @Test
    fun recordingShowsLiveValues() {
        val ui = RecorderViewModel.toUiState(recording(GpsState.FIX, 2))
        assertEquals(RecorderPhase.RECORDING, ui.phase)
        assertTrue(ui.canStop)
        assertFalse(ui.canStart)
        assertEquals("1:02:05", ui.running)
        assertEquals(745, ui.ticks)
        assertEquals(700, ui.freshFixTicks)
        assertEquals(GpsLine.Fix("8", 2), ui.gps)
        assertEquals(GpsLine.Lost(40), RecorderViewModel.toUiState(recording(GpsState.LOST, 40)).gps)
        assertEquals(GpsLine.Waiting, RecorderViewModel.toUiState(recording(GpsState.WAITING, null)).gps)
    }

    @Test
    fun startingAndStoppingAllowNothing() {
        for (s in listOf(RecorderStatus.Starting, RecorderStatus.Stopping)) {
            val ui = RecorderViewModel.toUiState(s)
            assertFalse(ui.canStart)
            assertFalse(ui.canStop)
        }
    }

    @Test
    fun durationFormat() {
        assertEquals("0:05", RecorderViewModel.formatDuration(5))
        assertEquals("59:59", RecorderViewModel.formatDuration(3_599))
        assertEquals("5:00:00", RecorderViewModel.formatDuration(18_000))
    }

    @Test
    fun rideRowFormatsInTheGivenZone() {
        val vm = RideListViewModel(emptyFlow(), zone = ZoneId.of("Asia/Jerusalem"), locale = Locale.ENGLISH)
        val row = vm.toRow(
            RecordingSummary("a", 1_799_996_400_000L, 1_799_996_400_000L + 6_120_000, 6_120,
                RecordingState.RECORDED, EndReason.USER, 1_224, 1_100, ticksPurged = true),
        )
        assertEquals("15 Jan 2027, 09:00", row.started)
        assertEquals("1:42:00", row.duration)
        assertFalse(row.recording)
        assertTrue(row.purged)
        val open = vm.toRow(RecordingSummary("b", 0, null, null, RecordingState.RECORDING, null, 3, 1, false))
        assertTrue(open.recording)
        assertNull(open.duration)
    }
}
