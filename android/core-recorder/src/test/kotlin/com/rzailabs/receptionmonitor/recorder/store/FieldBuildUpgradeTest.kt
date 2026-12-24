package com.rzailabs.receptionmonitor.recorder.store

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

// W12 re-check (docs/reviews/W12-recheck.md). The test resource field-build-30e8b0f/recorder.db
// is a ride store written by the field build's own code, not from the committed schema file:
// docs/reviews/W12-recheck-tests/FieldBuildFixtureMaker.kt, run in a checkout of 30e8b0f. All
// its rows are made up.
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36])
class FieldBuildUpgradeTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()

    @Test
    fun theRideStoreOfTheFieldBuildOpensWithEveryRecordingAndTick() = runBlocking {
        val target = context.getDatabasePath(RecorderDatabase.FILE_NAME).apply { parentFile!!.mkdirs() }
        FieldBuildUpgradeTest::class.java.getResourceAsStream("/field-build-30e8b0f/recorder.db")!!.use { from ->
            target.outputStream().use { from.copyTo(it) }
        }
        var db = RecorderDatabase.open(context)
        try {
            var store = RoomRideStore(db.dao())
            val all = store.recordings().first()
            assertEquals(setOf("done", "open", "purged"), all.map { it.id }.toSet())
            assertTrue("no origin in a recording of the field build", all.all { it.origin == null })
            assertEquals(2, db.openHelper.readableDatabase.version)

            val done = store.recording("done")!!
            assertEquals(6, done.tickCount)
            assertEquals(5, done.fixCount)
            assertEquals(EndReason.USER, done.endReason)
            assertEquals(30L, done.durationS)
            val ticks = store.ticks("done")
            assertEquals(6, ticks.size)
            assertNull(ticks[1].fix)
            assertEquals(32.1, ticks[0].fix!!.lat, 1e-9)
            assertEquals(-101, ticks[0].readings.radio!!.rsrp)
            assertEquals(68_719_476_735L, ticks[0].readings.radio!!.cellId)
            assertNull("a tick without a radio reading stays without one", ticks[4].readings.radio)
            assertEquals(55, ticks[5].readings.device!!.batteryPct)

            assertTrue(store.recording("purged")!!.ticksPurged)
            assertTrue(store.ticks("purged").isEmpty())

            // The recording the old process died in is closed by the housekeeping of the new one.
            assertNull(store.recording("open")!!.endedWallMs)
            assertEquals(1, store.closeInterrupted())
            assertNotNull(store.recording("open")!!.endedWallMs)
            assertEquals(3, store.ticks("open").size)

            // New recordings keep their origin, old ones can be deleted, and it all survives a restart.
            val origin = RecordingOrigin(consentVersion = 1, appVersion = "0.2.0", osVersion = "16")
            store.createRecording("new", 1_797_940_000_000L, 9_000_000L, origin)
            assertTrue(store.deleteRecording("done"))
            db.close()
            db = RecorderDatabase.open(context)
            store = RoomRideStore(db.dao())
            assertEquals(origin, store.recording("new")!!.origin)
            assertNull(store.recording("done"))
            assertTrue(store.ticks("done").isEmpty())
            assertEquals(setOf("new", "open", "purged"), store.recordings().first().map { it.id }.toSet())
            println("OBSERVED field build ride store at version ${db.openHelper.readableDatabase.version}: ${store.recordings().first().map { "${it.id} ticks ${it.tickCount} origin ${it.origin}" }}")
        } finally {
            db.close()
        }
    }
}
