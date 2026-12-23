package com.rzailabs.receptionmonitor.recorder.radio

import android.os.Build
import android.telephony.AccessNetworkConstants
import android.telephony.NetworkRegistrationInfo
import android.telephony.ServiceState
import android.telephony.TelephonyManager
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.Transport
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.shadows.NetworkRegistrationInfoTestBuilder
import org.robolectric.shadows.ServiceStateBuilder

/**
 * The service state on Android 10 and on later versions (finding 1 of
 * docs/reviews/T0027-apps-review.md). On Android 10 the platform's answer is the voice
 * registration only. Runs on the platform code of each version.
 */
@RunWith(AndroidJUnit4::class)
class PlatformServiceStateTest {
    private val now = 9_000_000L

    /** No voice, and data registered on LTE: a data-only SIM, or a phone without VoLTE. */
    private fun dataOnlyLte(): ServiceState {
        val ps = NetworkRegistrationInfoTestBuilder.newBuilder()
            .setDomain(NetworkRegistrationInfo.DOMAIN_PS)
            .setTransportType(AccessNetworkConstants.TRANSPORT_TYPE_WWAN)
            .setRegistrationState(1) // REGISTRATION_STATE_HOME, a system API constant
            .setAccessNetworkTechnology(TelephonyManager.NETWORK_TYPE_LTE)
            .build()
        return ServiceStateBuilder.newBuilder()
            .setVoiceRegState(ServiceState.STATE_OUT_OF_SERVICE)
            .setDataRegState(ServiceState.STATE_IN_SERVICE)
            .setNetworkRegistrationInfoList(listOf(ps))
            .build()
    }

    private fun noService() = ServiceState().apply { setStateOutOfService() }
    private fun voice() = ServiceState().apply { state = ServiceState.STATE_IN_SERVICE }

    private fun reading(state: ServiceState, dataState: Int, networkType: Int) = RadioReadingBuilder.build(
        cells = null,
        listeners = ListenerState(
            service = PlatformTelephonyMapper.service(state, now),
            data = DataConnectionSnapshot(
                PlatformTelephonyMapper.dataState(dataState), PlatformTelephonyMapper.rat(networkType), now,
            ),
        ),
        transport = Transport.CELLULAR,
        nowMs = now,
    )

    @Test
    @Config(sdk = [29])
    fun onAndroid10TheAnswerIsVoiceOnly() {
        assertEquals(29, Build.VERSION.SDK_INT)
        for (state in listOf(dataOnlyLte(), noService())) {
            val s = PlatformTelephonyMapper.service(state, now)
            assertFalse(s.inService)
            assertTrue(s.voiceOnly)
            assertNull(s.dataRat)
        }
        assertTrue(PlatformTelephonyMapper.service(voice(), now).inService)
    }

    @Test
    @Config(sdk = [29])
    fun onAndroid10ConnectedMobileDataIsServiceAndNothingElseIs() {
        val r = reading(dataOnlyLte(), TelephonyManager.DATA_CONNECTED, TelephonyManager.NETWORK_TYPE_LTE)!!
        assertTrue(r.inService)
        assertEquals(Rat.LTE, r.rat)
        assertEquals(DataState.CONNECTED, r.dataState)

        val lost = reading(noService(), TelephonyManager.DATA_DISCONNECTED, TelephonyManager.NETWORK_TYPE_UNKNOWN)!!
        assertFalse(lost.inService)
        assertEquals(Rat.NONE, lost.rat)
        // Data and calls over Wi-Fi: the platform calls that network type IWLAN.
        val wifi = reading(noService(), TelephonyManager.DATA_CONNECTED, TelephonyManager.NETWORK_TYPE_IWLAN)!!
        assertFalse(wifi.inService)
    }

    @Test
    @Config(sdk = [30, 36])
    fun fromAndroid11TheDataRegistrationIsPartOfTheAnswer() {
        val data = PlatformTelephonyMapper.service(dataOnlyLte(), now)
        assertTrue(data.inService)
        assertFalse(data.voiceOnly)
        assertEquals(Rat.LTE, data.dataRat)

        val none = PlatformTelephonyMapper.service(noService(), now)
        assertFalse(none.inService)
        assertFalse(none.voiceOnly)
        val r = reading(noService(), TelephonyManager.DATA_CONNECTED, TelephonyManager.NETWORK_TYPE_LTE)!!
        assertFalse("the platform's whole answer stands", r.inService)
    }
}
