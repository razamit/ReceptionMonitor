package com.rzailabs.receptionmonitor

import android.content.Context
import com.rzailabs.receptionmonitor.model.RecordingParams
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
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob

/** Builds the app's long-lived objects once per process. No DI framework. */
class AppContainer(context: Context) {
    private val appContext = context.applicationContext

    val params: RecordingParams = RecordingParams.DEFAULT
    val clock: RecorderClock = SystemRecorderClock
    val scope: CoroutineScope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    val store: RideStore by lazy { RoomRideStore.open(appContext) }

    private val telephonyPort by lazy { AndroidTelephonyPort(appContext, clock) }

    val recordingManager: RecordingManager by lazy {
        RecordingManager(
            store = store,
            clock = clock,
            scope = scope,
            params = params,
            sourcesFactory = {
                // W13 adds the active tests here.
                TickSources(
                    location = GpsLocationSource(appContext, params.tickMs),
                    device = AndroidDeviceStateSource(appContext),
                    radio = TelephonyRadioSampler(telephonyPort, clock),
                )
            },
        )
    }
}
