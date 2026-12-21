package com.rzailabs.receptionmonitor.recorder.store

import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.model.RadioReading
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.model.TickReadings
import com.rzailabs.receptionmonitor.model.Transport
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36])
class RoomRideStoreTest {

    private lateinit var db: RecorderDatabase
    private lateinit var store: RoomRideStore

    @Before
    fun open() {
        db = Room.inMemoryDatabaseBuilder(ApplicationProvider.getApplicationContext(), RecorderDatabase::class.java)
            .allowMainThreadQueries()
            .build()
        store = RoomRideStore(db.dao())
    }

    @After
    fun close() = db.close()

    private fun tick(i: Int, withFix: Boolean) = RawTick(
        index = i,
        elapsedMs = 1_000L + i * 5_000L,
        wallMs = 1_800_000_000_000L + i * 5_000L,
        fix = if (withFix) RawFix(32.1 + i, 34.8, 7.5f, 22f, 180f, 40.0, 900L + i * 5_000L, 1_799_999_999_900L, isMock = i == 2) else null,
        readings = TickReadings(
            radio = RadioReading(Rat.NR, true, DataState.CONNECTED, Transport.CELLULAR, rsrp = -101, cellId = 68_719_476_735L),
            device = DeviceReading(55, false, true),
        ),
    )

    @Test
    fun ticksRoundTripInOrder() = runBlocking {
        store.createRecording("a", 1_800_000_000_000L, 1_000L)
        val written = (0 until 4).map { tick(it, withFix = it != 1) }
        written.forEach { assertTrue(store.appendTick("a", it, freshFix = it.fix != null)) }
        assertEquals(written, store.ticks("a"))
        val summary = store.recording("a")!!
        assertEquals(4, summary.tickCount)
        assertEquals(3, summary.fixCount)
        assertEquals(RecordingState.RECORDING, summary.state)
        assertNull(summary.endReason)
    }

    @Test
    fun finishedRecordingTakesNoMoreTicksAndEndsOnce() = runBlocking {
        store.createRecording("a", 0, 1_000)
        store.appendTick("a", tick(0, true), true)
        assertTrue(store.finishRecording("a", 60_000, 61_000, EndReason.USER))
        assertFalse(store.appendTick("a", tick(1, true), true))
        assertFalse(store.finishRecording("a", 70_000, 71_000, EndReason.ERROR))
        val s = store.recording("a")!!
        assertEquals(RecordingState.RECORDED, s.state)
        assertEquals(EndReason.USER, s.endReason)
        assertEquals(60L, s.durationS)
        assertEquals(1, store.ticks("a").size)
    }

    @Test
    fun tickForUnknownRecordingIsRefused() = runBlocking {
        assertFalse(store.appendTick("nope", tick(0, true), true))
    }

    @Test
    fun closeInterruptedEndsAtTheLastTickAndKeepsTheRunningOne() = runBlocking {
        store.createRecording("dead", 0, 1_000)
        store.appendTick("dead", tick(0, true), true)
        store.appendTick("dead", tick(1, true), true)
        store.createRecording("live", 100, 2_000)
        assertEquals(1, store.closeInterrupted(listOf("live")))
        val dead = store.recording("dead")!!
        assertEquals(EndReason.INTERRUPTED, dead.endReason)
        assertEquals(5L, dead.durationS)  // ended at its last tick, 5 s after start
        assertEquals(RecordingState.RECORDING, store.recording("live")!!.state)
        assertEquals(1, store.closeInterrupted())
    }

    @Test
    fun purgeDropsOldTicksOfFinishedRecordingsOnly() = runBlocking {
        val day = 86_400_000L
        store.createRecording("old", 1_000 * day, 0)
        store.appendTick("old", tick(0, true), true)
        store.finishRecording("old", 1_000 * day + 10, 10, EndReason.USER)
        store.createRecording("oldOpen", 1_000 * day, 0)
        store.appendTick("oldOpen", tick(0, true), true)
        store.createRecording("new", 1_008 * day, 0)
        store.appendTick("new", tick(0, true), true)
        store.finishRecording("new", 1_008 * day + 10, 10, EndReason.USER)

        assertEquals(1, store.purgeTicksBefore(1_008 * day - 7 * day + 1))
        assertTrue(store.ticks("old").isEmpty())
        assertTrue(store.recording("old")!!.ticksPurged)
        assertEquals(1, store.ticks("oldOpen").size)
        assertEquals(1, store.ticks("new").size)
        assertEquals(0, store.purgeTicksBefore(1_008 * day - 7 * day + 1))
    }

    @Test
    fun deleteCascadesToTicksAndListIsNewestFirst() = runBlocking {
        store.createRecording("a", 100, 0)
        store.createRecording("b", 200, 0)
        store.appendTick("a", tick(0, true), true)
        assertEquals(listOf("b", "a"), store.recordings().first().map { it.id })
        assertTrue(store.deleteRecording("a"))
        assertTrue(store.ticks("a").isEmpty())
        assertEquals(listOf("b"), store.recordings().first().map { it.id })
    }
}
