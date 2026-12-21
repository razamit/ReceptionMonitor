package com.rzailabs.receptionmonitor.recorder.radio

import android.os.Build
import android.telephony.PhoneStateListener
import android.telephony.ServiceState
import android.telephony.SignalStrength
import android.telephony.TelephonyCallback
import android.telephony.TelephonyDisplayInfo
import android.telephony.TelephonyManager
import androidx.annotation.RequiresApi
import com.rzailabs.receptionmonitor.recorder.clock.RecorderClock
import java.util.concurrent.Executor

/**
 * Registers the four listeners the sampler needs on one subscription's
 * TelephonyManager: signal strength, service state, data connection state and display
 * info. None of them needs READ_PHONE_STATE when the app targets Android 12 or later
 * (routes report section 1); service state carries the cell identity only because the
 * app holds fine location. Android 10 and 11 use PhoneStateListener; there display info
 * needs READ_PHONE_STATE, so it is tried on its own and left out when refused.
 */
internal object TelephonyListenerRegistration {

    fun register(tm: TelephonyManager, executor: Executor, clock: RecorderClock, sink: TelephonyEventSink): AutoCloseable =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            registerCallback(tm, executor, clock, sink)
        } else {
            registerLegacy(tm, executor, clock, sink)
        }

    @RequiresApi(Build.VERSION_CODES.S)
    private fun registerCallback(
        tm: TelephonyManager,
        executor: Executor,
        clock: RecorderClock,
        sink: TelephonyEventSink,
    ): AutoCloseable {
        val callback = SamplerCallback(clock, sink)
        tm.registerTelephonyCallback(executor, callback)
        return AutoCloseable { tm.unregisterTelephonyCallback(callback) }
    }

    @RequiresApi(Build.VERSION_CODES.S)
    private class SamplerCallback(
        private val clock: RecorderClock,
        private val sink: TelephonyEventSink,
    ) : TelephonyCallback(),
        TelephonyCallback.SignalStrengthsListener,
        TelephonyCallback.ServiceStateListener,
        TelephonyCallback.DataConnectionStateListener,
        TelephonyCallback.DisplayInfoListener {

        override fun onSignalStrengthsChanged(signalStrength: SignalStrength) =
            sink.onSignal(PlatformTelephonyMapper.signal(signalStrength, clock.elapsedMs()))

        override fun onServiceStateChanged(serviceState: ServiceState) =
            sink.onService(PlatformTelephonyMapper.service(serviceState, clock.elapsedMs()))

        override fun onDataConnectionStateChanged(state: Int, networkType: Int) = sink.onDataConnection(
            DataConnectionSnapshot(
                state = PlatformTelephonyMapper.dataState(state),
                rat = PlatformTelephonyMapper.rat(networkType),
                receivedAtMs = clock.elapsedMs(),
            ),
        )

        override fun onDisplayInfoChanged(telephonyDisplayInfo: TelephonyDisplayInfo) {
            PlatformTelephonyMapper.display(telephonyDisplayInfo, clock.elapsedMs())?.let(sink::onDisplay)
        }
    }

    @Suppress("DEPRECATION")
    private fun registerLegacy(
        tm: TelephonyManager,
        executor: Executor,
        clock: RecorderClock,
        sink: TelephonyEventSink,
    ): AutoCloseable {
        val main = LegacyListener(executor, clock, sink)
        tm.listen(
            main,
            PhoneStateListener.LISTEN_SIGNAL_STRENGTHS or PhoneStateListener.LISTEN_SERVICE_STATE or
                PhoneStateListener.LISTEN_DATA_CONNECTION_STATE,
        )
        var display: LegacyListener? = null
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val candidate = LegacyListener(executor, clock, sink)
            display = try {
                tm.listen(candidate, PhoneStateListener.LISTEN_DISPLAY_INFO_CHANGED)
                candidate
            } catch (_: SecurityException) {
                null
            }
        }
        return AutoCloseable {
            tm.listen(main, PhoneStateListener.LISTEN_NONE)
            display?.let { tm.listen(it, PhoneStateListener.LISTEN_NONE) }
        }
    }

    @Suppress("DEPRECATION", "OVERRIDE_DEPRECATION")
    private class LegacyListener(
        executor: Executor,
        private val clock: RecorderClock,
        private val sink: TelephonyEventSink,
    ) : PhoneStateListener(executor) {

        override fun onSignalStrengthsChanged(signalStrength: SignalStrength) =
            sink.onSignal(PlatformTelephonyMapper.signal(signalStrength, clock.elapsedMs()))

        override fun onServiceStateChanged(serviceState: ServiceState) =
            sink.onService(PlatformTelephonyMapper.service(serviceState, clock.elapsedMs()))

        override fun onDataConnectionStateChanged(state: Int, networkType: Int) = sink.onDataConnection(
            DataConnectionSnapshot(
                state = PlatformTelephonyMapper.dataState(state),
                rat = PlatformTelephonyMapper.rat(networkType),
                receivedAtMs = clock.elapsedMs(),
            ),
        )

        override fun onDisplayInfoChanged(telephonyDisplayInfo: TelephonyDisplayInfo) {
            PlatformTelephonyMapper.display(telephonyDisplayInfo, clock.elapsedMs())?.let(sink::onDisplay)
        }
    }
}
