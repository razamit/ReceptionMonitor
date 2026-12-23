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
    fun notReadAndNoServiceStayApartInTheDatabase() = runBlocking {
        store.createRecording("a", 1_800_000_000_000L, 1_000L)
        val lost = RadioReading(Rat.NONE, false, DataState.UNKNOWN, Transport.NONE)
        store.appendTick("a", tick(0, true).run { copy(readings = readings.copy(radio = null)) }, true)
        store.appendTick("a", tick(1, true).run { copy(readings = readings.copy(radio = lost)) }, true)
        assertEquals(listOf(null, lost), store.ticks("a").map { it.readings.radio })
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
        val base = 20_500 * day  // 2026-02-16, after the plausibility floor
        store.createRecording("old", base, 0)
        store.appendTick("old", tick(0, true), true)
        store.finishRecording("old", base + 10, 10, EndReason.USER)
        store.createRecording("oldOpen", base, 0)
        store.appendTick("oldOpen", tick(0, true), true)
        store.createRecording("new", base + 8 * day, 0)
        store.appendTick("new", tick(0, true), true)
        store.finishRecording("new", base + 8 * day + 10, 10, EndReason.USER)

        assertEquals(1, store.purgeTicksBefore(base + day + 1))
        assertTrue(store.ticks("old").isEmpty())
        assertTrue(store.recording("old")!!.ticksPurged)
        assertEquals(1, store.ticks("oldOpen").size)
        assertEquals(1, store.ticks("new").size)
        assertEquals(0, store.purgeTicksBefore(base + day + 1))
    }

    /** Review W09 should-fix 6: a ride stamped with a wrong date is not taken for an old one. */
    @Test
    fun purgeKeepsRidesWithImplausibleDates() = runBlocking {
        val day = 86_400_000L
        val now = 20_500 * day
        // Recorded minutes ago with the phone set to 1970 after a battery pull.
        store.createRecording("epoch", 60_000, 1_000)
        store.appendTick("epoch", tick(0, true), true)
        store.finishRecording("epoch", 120_000, 61_000, EndReason.USER)
        // Started at 1970, then the network fixed the clock before the end: aged by its end.
        store.createRecording("fixedLater", 60_000, 1_000)
        store.appendTick("fixedLater", tick(0, true), true)
        store.finishRecording("fixedLater", now - 60_000, 61_000, EndReason.USER)

        assertEquals(0, store.purgeTicksBefore(now - 7 * day))
        assertEquals(1, store.ticks("epoch").size)
        assertEquals(1, store.ticks("fixedLater").size)
        assertEquals(1, store.purgeTicksBefore(now + 7 * day))
        assertEquals("an implausible end is never purged by date", 1, store.ticks("epoch").size)
        assertTrue(store.ticks("fixedLater").isEmpty())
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
