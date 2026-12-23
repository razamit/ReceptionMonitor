package com.rzailabs.receptionmonitor.recorder.store

import android.content.Context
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
import java.io.File
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

// W12 re-check (docs/reviews/W12-recheck.md). Runs in a checkout of the field build
// 30e8b0f only: writes the ride store exactly as that build's own code does, with three
// recordings, and copies the database files to RM_FIXTURE_DIR for FieldBuildUpgradeTest.
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36])
class FieldBuildFixtureMaker {
    private val context = ApplicationProvider.getApplicationContext<Context>()
    private val wall0 = 1_797_930_000_000L // 2026-12-22, a time the field build could record at

    private fun tick(i: Int, withFix: Boolean) = RawTick(
        index = i,
        elapsedMs = 1_000L + i * 5_000L,
        wallMs = wall0 + i * 5_000L,
        fix = if (withFix) RawFix(32.1 + i * 0.001, 34.8, 7.5f, 22f, 180f, 40.0, 900L + i * 5_000L, wall0 + i * 5_000L - 100, isMock = false) else null,
        readings = TickReadings(
            radio = if (i == 4) null else RadioReading(Rat.NR, true, DataState.CONNECTED, Transport.CELLULAR, rsrp = -101, cellId = 68_719_476_735L),
            device = DeviceReading(55, false, true),
        ),
    )

    @Test
    fun writeTheRideStoreOfTheFieldBuild() = runBlocking {
        val out = File(System.getenv("RM_FIXTURE_DIR") ?: error("RM_FIXTURE_DIR is not set"))
        context.deleteDatabase(RecorderDatabase.FILE_NAME)
        val db = RecorderDatabase.open(context)
        val store = RoomRideStore(db.dao())
        // A finished ride with its ticks, one tick without a fix, one without a radio reading.
        store.createRecording("done", wall0, 1_000L)
        (0 until 6).forEach { assertTrue(store.appendTick("done", tick(it, withFix = it != 1), freshFix = it != 1)) }
        assertTrue(store.finishRecording("done", wall0 + 30_000, 31_000L, EndReason.USER))
        // A recording the process died in: still open.
        store.createRecording("open", wall0 + 3_600_000, 3_601_000L)
        (0 until 3).forEach { assertTrue(store.appendTick("open", tick(it, withFix = true), freshFix = true)) }
        // An older one whose raw ticks were purged.
        store.createRecording("purged", wall0 - 10 * 86_400_000L, 500L)
        assertTrue(store.appendTick("purged", tick(0, true).copy(wallMs = wall0 - 10 * 86_400_000L), freshFix = true))
        assertTrue(store.finishRecording("purged", wall0 - 10 * 86_400_000L + 60_000, 60_500L, EndReason.USER))
        assertEquals(1, store.purgeTicksBefore(wall0 - 7 * 86_400_000L))
        assertEquals(3, store.recordings().first().size)
        val version = db.openHelper.readableDatabase.version
        db.close()
        val file = context.getDatabasePath(RecorderDatabase.FILE_NAME)
        out.mkdirs()
        out.listFiles()?.forEach { it.delete() }
        val copied = file.parentFile!!.listFiles()!!.filter { it.name.startsWith(RecorderDatabase.FILE_NAME) }
        copied.forEach { it.copyTo(File(out, it.name), overwrite = true) }
        println("OBSERVED field build ride store: user_version $version, files ${copied.map { "${it.name} ${it.length()}" }}")
        assertEquals(1, version)
    }
}
