package com.rzailabs.receptionmonitor.recorder.service

import android.Manifest
import android.app.Activity
import android.content.ComponentName
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.Looper
import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.session.RecorderStatus
import com.rzailabs.receptionmonitor.recorder.store.RecordingState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowPowerManager

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = TestRecorderApp::class)
class RecorderServiceTest {

    private val app: TestRecorderApp get() = ApplicationProvider.getApplicationContext()

    private fun grantLocation() = shadowOf(app).grantPermissions(Manifest.permission.ACCESS_FINE_LOCATION)

    /** Runs the main looper until [done] holds; the manager works on real threads. */
    private fun waitFor(what: String, done: () -> Boolean) {
        val until = System.currentTimeMillis() + 10_000
        while (!done()) {
            shadowOf(Looper.getMainLooper()).idle()
            check(System.currentTimeMillis() < until) { "timed out waiting for $what" }
            Thread.sleep(10)
        }
    }

    @Test
    fun manifestDeclaresAPrivateLocationService() {
        val info = app.packageManager.getServiceInfo(ComponentName(app, RecorderService::class.java), 0)
        assertFalse(info.exported)
        assertEquals(ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION, info.foregroundServiceType)
        val requested = app.packageManager
            .getPackageInfo(app.packageName, PackageManager.GET_PERMISSIONS).requestedPermissions!!.toSet()
        assertTrue(Manifest.permission.FOREGROUND_SERVICE_LOCATION in requested)
        assertFalse("no background location", Manifest.permission.ACCESS_BACKGROUND_LOCATION in requested)
        assertFalse("no phone state in v1", Manifest.permission.READ_PHONE_STATE in requested)
    }

    @Test
    fun launcherStartsNothingWithoutLocation() {
        val activity = Robolectric.buildActivity(Activity::class.java).setup().get()
        assertFalse(RecorderLauncher.start(activity))
        assertNull(shadowOf(app).nextStartedService)
    }

    @Test
    fun launcherStartsTheServiceFromAnActivity() {
        grantLocation()
        val activity = Robolectric.buildActivity(Activity::class.java).setup().get()
        assertTrue(RecorderLauncher.start(activity))
        val intent = shadowOf(activity).nextStartedService
        assertEquals(RecorderService.ACTION_START, intent.action)
        assertEquals(RecorderService::class.java.name, intent.component!!.className)
    }

    @Test
    fun startWithoutPermissionNeverGoesForeground() {
        val controller = Robolectric.buildService(
            RecorderService::class.java, RecorderLauncher.intent(app, RecorderService.ACTION_START),
        ).create().startCommand(0, 1)
        val shadow = shadowOf(controller.get())
        assertNull(shadow.lastForegroundNotification)
        assertTrue(shadow.isStoppedBySelf)
        assertTrue(app.recordingManager.status.value is RecorderStatus.Idle)
        assertTrue(app.store.recs.isEmpty())
    }

    @Test
    fun startRecordsInTheForegroundAndStopEndsIt() {
        grantLocation()
        val controller = Robolectric.buildService(
            RecorderService::class.java, RecorderLauncher.intent(app, RecorderService.ACTION_START),
        ).create().startCommand(0, 1)
        val service = controller.get()
        val shadow = shadowOf(service)
        assertNotNull(shadow.lastForegroundNotification)
        assertEquals(RecordingNotifications.NOTIFICATION_ID, shadow.lastForegroundNotificationId)
        assertTrue(ShadowPowerManager.getLatestWakeLock()!!.isHeld)

        waitFor("first tick") { app.store.recs.values.firstOrNull()?.ticks?.isNotEmpty() == true }
        assertTrue(app.recordingManager.status.value is RecorderStatus.Recording)
        assertEquals(1, app.location.collectors)

        controller.withIntent(RecorderLauncher.intent(app, RecorderService.ACTION_STOP)).startCommand(0, 2)
        waitFor("stop") { shadow.isStoppedBySelf }
        val rec = app.store.recs.values.single()
        assertEquals(RecordingState.RECORDED, rec.state)
        assertEquals(EndReason.USER, rec.endReason)
        assertFalse("Stop by the rider posts no ended notice", endedNoticeShown())
        assertFalse(ShadowPowerManager.getLatestWakeLock()!!.isHeld)
        assertTrue(shadow.isForegroundStopped)
        waitFor("location released") { app.location.collectors == 0 }
        assertTrue(app.store.violations.isEmpty())
    }

    @Test
    fun destroyWhileRecordingClosesTheRecording() {
        grantLocation()
        val controller = Robolectric.buildService(
            RecorderService::class.java, RecorderLauncher.intent(app, RecorderService.ACTION_START),
        ).create().startCommand(0, 1)
        waitFor("recording") { app.recordingManager.status.value is RecorderStatus.Recording }
        controller.destroy()
        waitFor("closed") { app.store.recs.values.single().state == RecordingState.RECORDED }
        assertEquals(EndReason.SERVICE_DESTROYED, app.store.recs.values.single().endReason)
        assertFalse(ShadowPowerManager.getLatestWakeLock()!!.isHeld)
    }

    /** Review W09 should-fix 1: tick 0 ends the recording before the collector saw it. */
    @Test
    fun recordingThatEndsAtTickZeroLeavesTheForeground() {
        grantLocation()
        app.device.reading = DeviceReading(batteryPct = 5, charging = false, screenOn = true)
        val controller = Robolectric.buildService(
            RecorderService::class.java, RecorderLauncher.intent(app, RecorderService.ACTION_START),
        ).create().startCommand(0, 1)
        val shadow = shadowOf(controller.get())
        waitFor("stopped by itself") { shadow.isStoppedBySelf }
        assertTrue(shadow.isForegroundStopped)
        assertFalse(ShadowPowerManager.getLatestWakeLock()!!.isHeld)
        assertEquals(EndReason.LOW_BATTERY, app.store.recs.values.single().endReason)
        assertEquals(RecorderStatus.Idle(EndReason.LOW_BATTERY), app.recordingManager.status.value)
        // W17a review item 1: a ride that ends by itself is never silent.
        assertTrue(endedNoticeShown())
    }

    private fun endedNoticeShown(): Boolean =
        shadowOf(app.getSystemService(android.app.NotificationManager::class.java))
            .getNotification(RecordingNotifications.ENDED_NOTIFICATION_ID) != null

    @Test
    fun startWithoutPermissionRecordsAnError() {
        Robolectric.buildService(
            RecorderService::class.java, RecorderLauncher.intent(app, RecorderService.ACTION_START),
        ).create().startCommand(0, 1)
        assertEquals(RecorderStatus.Idle(EndReason.ERROR), app.recordingManager.status.value)
    }
}
