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
 * Registers the sampler's listeners on one subscription's TelephonyManager: signal
 * strength, service state, data connection state and display info. None of them needs
 * READ_PHONE_STATE when the app targets Android 12 or later (routes report section 1);
 * service state carries the cell identity only because the app holds fine location.
 * Android 10 and 11 use PhoneStateListener; there display info needs READ_PHONE_STATE
 * and is refused without it, and Android 10 has no display info at all.
 *
 * Each listener is registered on its own callback ([ListenerRegistration.each]): if a
 * vendor or Android version refuses one, the others still work and the refusal is
 * reported, not swallowed.
 */
internal object TelephonyListenerRegistration {

    fun register(
        tm: TelephonyManager,
        executor: Executor,
        clock: RecorderClock,
        sink: TelephonyEventSink,
        kinds: Set<ListenerKind>,
    ): ListenerRegistration = ListenerRegistration.each(kinds) { kind ->
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            registerCallback(tm, executor, callbackFor(kind, Events(clock, sink)))
        } else {
            registerLegacy(tm, executor, Events(clock, sink), kind)
        }
    }

    /** Maps platform events to the sink, shared by both registration paths. */
    private class Events(private val clock: RecorderClock, private val sink: TelephonyEventSink) {
        fun signal(strength: SignalStrength) = sink.onSignal(PlatformTelephonyMapper.signal(strength, clock.elapsedMs()))

        fun service(state: ServiceState) = sink.onService(PlatformTelephonyMapper.service(state, clock.elapsedMs()))

        fun data(state: Int, networkType: Int) = sink.onDataConnection(
            DataConnectionSnapshot(
                state = PlatformTelephonyMapper.dataState(state),
                rat = PlatformTelephonyMapper.rat(networkType),
                receivedAtMs = clock.elapsedMs(),
            ),
        )

        fun display(info: TelephonyDisplayInfo) {
            PlatformTelephonyMapper.display(info, clock.elapsedMs())?.let(sink::onDisplay)
        }
    }

    @RequiresApi(Build.VERSION_CODES.S)
    private fun registerCallback(tm: TelephonyManager, executor: Executor, callback: TelephonyCallback): AutoCloseable {
        tm.registerTelephonyCallback(executor, callback)
        return AutoCloseable { tm.unregisterTelephonyCallback(callback) }
    }

    @RequiresApi(Build.VERSION_CODES.S)
    private fun callbackFor(kind: ListenerKind, events: Events): TelephonyCallback = when (kind) {
        ListenerKind.SIGNAL -> SignalCallback(events)
        ListenerKind.SERVICE -> ServiceCallback(events)
        ListenerKind.DATA -> DataCallback(events)
        ListenerKind.DISPLAY -> DisplayCallback(events)
    }

    @RequiresApi(Build.VERSION_CODES.S)
    private class SignalCallback(private val events: Events) : TelephonyCallback(), TelephonyCallback.SignalStrengthsListener {
        override fun onSignalStrengthsChanged(signalStrength: SignalStrength) = events.signal(signalStrength)
    }

    @RequiresApi(Build.VERSION_CODES.S)
    private class ServiceCallback(private val events: Events) : TelephonyCallback(), TelephonyCallback.ServiceStateListener {
        override fun onServiceStateChanged(serviceState: ServiceState) = events.service(serviceState)
    }

    @RequiresApi(Build.VERSION_CODES.S)
    private class DataCallback(private val events: Events) : TelephonyCallback(), TelephonyCallback.DataConnectionStateListener {
        override fun onDataConnectionStateChanged(state: Int, networkType: Int) = events.data(state, networkType)
    }

    @RequiresApi(Build.VERSION_CODES.S)
    private class DisplayCallback(private val events: Events) : TelephonyCallback(), TelephonyCallback.DisplayInfoListener {
        override fun onDisplayInfoChanged(telephonyDisplayInfo: TelephonyDisplayInfo) = events.display(telephonyDisplayInfo)
    }

    /** Android 10 and 11: one PhoneStateListener per kind. Null for a kind the version lacks. */
    @Suppress("DEPRECATION")
    private fun registerLegacy(tm: TelephonyManager, executor: Executor, events: Events, kind: ListenerKind): AutoCloseable? {
        val flag = when (kind) {
            ListenerKind.SIGNAL -> PhoneStateListener.LISTEN_SIGNAL_STRENGTHS
            ListenerKind.SERVICE -> PhoneStateListener.LISTEN_SERVICE_STATE
            ListenerKind.DATA -> PhoneStateListener.LISTEN_DATA_CONNECTION_STATE
            ListenerKind.DISPLAY -> if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                PhoneStateListener.LISTEN_DISPLAY_INFO_CHANGED
            } else {
                return null
            }
        }
        val listener = LegacyListener(executor, events)
        tm.listen(listener, flag)
        return AutoCloseable { tm.listen(listener, PhoneStateListener.LISTEN_NONE) }
    }

    @Suppress("DEPRECATION", "OVERRIDE_DEPRECATION")
    private class LegacyListener(executor: Executor, private val events: Events) : PhoneStateListener(executor) {
        override fun onSignalStrengthsChanged(signalStrength: SignalStrength) = events.signal(signalStrength)

        override fun onServiceStateChanged(serviceState: ServiceState) = events.service(serviceState)

        override fun onDataConnectionStateChanged(state: Int, networkType: Int) = events.data(state, networkType)

        override fun onDisplayInfoChanged(telephonyDisplayInfo: TelephonyDisplayInfo) = events.display(telephonyDisplayInfo)
    }
}
