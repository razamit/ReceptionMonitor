package com.rzailabs.receptionmonitor.rides

import com.rzailabs.receptionmonitor.privacy.FilterResult
import com.rzailabs.receptionmonitor.privacy.FilteredRide
import com.rzailabs.receptionmonitor.privacy.LocSource
import com.rzailabs.receptionmonitor.privacy.RideSample
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.store.RecordingState
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import com.rzailabs.receptionmonitor.ui.RideListViewModel
import java.time.ZoneId
import java.util.Locale
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class RideSummaryTest {

    @Before fun setUp() = Dispatchers.setMain(UnconfinedTestDispatcher())
    @After fun tearDown() = Dispatchers.resetMain()

    private fun sample(tick: Int, lat: Double) = RideSample(tick, tick * 5L, lat, 35.0, LocSource.GPS, "l", 0.0)

    private fun ride(from: String, to: String, samples: List<RideSample>) =
        FilteredRide(from, to, "2027-01-15T09:00:00+02:00", 600, samples.size, 3.0, 8.0, samples)

    @Test
    fun keptKmAndSamplesSumOverRides() {
        // 0.01 degree of latitude is about 1.112 km.
        val r1 = ride("HAIFA", "BINYAMINA", listOf(sample(0, 32.00), sample(1, 32.01), sample(2, 32.02)))
        val r2 = ride("BINYAMINA", "TLV", listOf(sample(10, 32.10), sample(11, 32.11)))
        val s = RideSummaryManager.of(FilterResult(true, null, emptyList(), listOf(r1, r2))) as FilterSummary.Kept
        assertEquals(2, s.rides)
        assertEquals(5, s.samples)
        assertEquals(3 * 1.112, s.keptKm, 0.01)
        assertEquals(listOf("HAIFA", "BINYAMINA", "BINYAMINA", "TLV"), s.stations)
    }

    @Test
    fun aFailedFilterIsShownAsFailed() {
        assertEquals(FilterSummary.Failed("bad_wall_clock"), RideSummaryManager.of(FilterResult.failed("bad_wall_clock")))
    }

    @Test
    fun finishedRowsAskForASummaryAndShowIt() = runTest {
        val finished = RecordingSummary("a", 0, 600_000, 600, RecordingState.RECORDED, EndReason.USER, 120, 100, false)
        val open = RecordingSummary("b", 0, null, null, RecordingState.RECORDING, null, 3, 1, false)
        val sums = MutableStateFlow<Map<String, FilterSummary>>(emptyMap())
        val asked = mutableListOf<String>()
        val deleted = mutableListOf<String>()
        val vm = RideListViewModel(
            MutableStateFlow(listOf(open, finished)), sums, ZoneId.of("UTC"), Locale.ENGLISH,
            onFinished = { asked += it }, deleteRide = { deleted += it },
        )
        val job = launch(UnconfinedTestDispatcher(testScheduler)) { vm.rows.collect {} }
        assertEquals(listOf("a"), asked)
        assertNull(vm.rows.value[1].filter)
        val kept = FilterSummary.Kept(1, 12.3, 140, listOf("HAIFA", "TLV"))
        sums.value = mapOf("a" to kept)
        assertEquals(kept, vm.rows.value[1].filter)
        vm.delete("a")
        assertEquals(listOf("a"), deleted)
        job.cancel()
    }
}
