package com.rzailabs.receptionmonitor.recorder.store

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import java.io.File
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

// W12 re-check (docs/reviews/W12-recheck.md). Goes in
// android/core-recorder/src/test/kotlin/com/rzailabs/receptionmonitor/recorder/store/.
// Needs RM_FIXTURE_DIR with the ride store that FieldBuildFixtureMaker wrote in a checkout
// of the field build 30e8b0f (its own code, not the committed schema file).
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36])
class FieldBuildUpgradeTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()

    @Test
    fun theRideStoreOfTheFieldBuildOpensWithEveryRecordingAndTick() = runBlocking {
        val from = File(System.getenv("RM_FIXTURE_DIR") ?: error("RM_FIXTURE_DIR is not set"))
        val target = context.getDatabasePath(RecorderDatabase.FILE_NAME).apply { parentFile!!.mkdirs() }
        val files = from.listFiles()!!.filter { it.name.startsWith(RecorderDatabase.FILE_NAME) }
        assertTrue("the fixture is there", files.any { it.name == RecorderDatabase.FILE_NAME })
        files.forEach { it.copyTo(File(target.parentFile, it.name), overwrite = true) }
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
