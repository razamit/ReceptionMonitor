package com.rzailabs.receptionmonitor

import android.content.Context
import android.util.Log
import com.rzailabs.receptionmonitor.model.RecordingParams
import com.rzailabs.receptionmonitor.nettest.NetTestFactory
import com.rzailabs.receptionmonitor.recorder.clock.RecorderClock
import com.rzailabs.receptionmonitor.recorder.clock.SystemRecorderClock
import com.rzailabs.receptionmonitor.recorder.location.GpsLocationSource
import com.rzailabs.receptionmonitor.recorder.radio.AndroidTelephonyPort
import com.rzailabs.receptionmonitor.recorder.radio.TelephonyRadioSampler
import com.rzailabs.receptionmonitor.recorder.readings.AndroidDeviceStateSource
import com.rzailabs.receptionmonitor.recorder.session.RecordingManager
import com.rzailabs.receptionmonitor.recorder.session.TickSources
import com.rzailabs.receptionmonitor.recorder.store.RideStore
import com.rzailabs.receptionmonitor.recorder.store.RoomRideStore
import kotlinx.coroutines.CoroutineExceptionHandler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob

/** Builds the app's long-lived objects once per process. No DI framework. */
class AppContainer(context: Context) {
    private val appContext = context.applicationContext

    val params: RecordingParams = RecordingParams.DEFAULT
    val clock: RecorderClock = SystemRecorderClock
    /** A failure in a recording job is logged, never a crash of the recorder's process. */
    val scope: CoroutineScope = CoroutineScope(
        SupervisorJob() + Dispatchers.Default + CoroutineExceptionHandler { _, e -> Log.e(TAG, "background job failed", e) },
    )

    val store: RideStore by lazy { RoomRideStore.open(appContext) }

    private val telephonyPort by lazy { AndroidTelephonyPort(appContext, clock) }

    /** Active tests (W13): one coordinator per recording, on the cellular network. */
    val netTests: NetTestFactory by lazy {
        NetTestFactory(
            context = appContext,
            scope = scope,
            elapsedMs = clock::elapsedMs,
            device = AndroidDeviceStateSource(appContext)::read,
            recordingParams = params,
        )
    }

    val recordingManager: RecordingManager by lazy {
        RecordingManager(
            store = store,
            clock = clock,
            scope = scope,
            params = params,
            onError = { e -> Log.w(TAG, "recorder store failure", e) },
            sourcesFactory = {
                TickSources(
                    location = GpsLocationSource(appContext, params.tickMs),
                    device = AndroidDeviceStateSource(appContext),
                    radio = TelephonyRadioSampler(telephonyPort, clock),
                    netTests = netTests.newSession(),
                )
            },
        )
    }

    private companion object {
        const val TAG = "ReceptionMonitor"
    }
}
