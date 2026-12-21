package com.rzailabs.receptionmonitor.recorder.service

import android.app.Application
import android.app.PendingIntent
import android.content.Intent
import com.rzailabs.receptionmonitor.recorder.FakeDevice
import com.rzailabs.receptionmonitor.recorder.FakeLocationSource
import com.rzailabs.receptionmonitor.recorder.FakeRideStore
import com.rzailabs.receptionmonitor.recorder.clock.RecorderClock
import com.rzailabs.receptionmonitor.recorder.session.RecordingManager
import com.rzailabs.receptionmonitor.recorder.session.TickSources
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob

/** Application for service tests: a real manager over fakes, on real threads. */
class TestRecorderApp : Application(), RecorderHost {
    val store = FakeRideStore()
    val location = FakeLocationSource()
    val device = FakeDevice()
    private val clock = object : RecorderClock {
        override fun elapsedMs() = System.nanoTime() / 1_000_000
        override fun wallMs() = System.currentTimeMillis()
    }

    override val recordingManager: RecordingManager by lazy {
        RecordingManager(
            store = store,
            clock = clock,
            scope = CoroutineScope(SupervisorJob() + Dispatchers.Default),
            sourcesFactory = { TickSources(location, device) },
        )
    }

    override fun openAppIntent(): PendingIntent =
        PendingIntent.getActivity(this, 0, Intent(), PendingIntent.FLAG_IMMUTABLE)
}
