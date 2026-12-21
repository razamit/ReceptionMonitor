package com.rzailabs.receptionmonitor.recorder.radio

import android.Manifest
import android.app.Application
import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.telephony.AccessNetworkConstants
import android.telephony.CellInfo
import android.telephony.NetworkRegistrationInfo
import android.telephony.ServiceState
import android.telephony.SubscriptionManager
import android.telephony.TelephonyCallback
import android.telephony.TelephonyDisplayInfo
import android.telephony.TelephonyManager
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.DisplayOverride
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.Transport
import com.rzailabs.receptionmonitor.recorder.ManualClock
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.CellIdentityLteBuilder
import org.robolectric.shadows.CellIdentityNrBuilder
import org.robolectric.shadows.CellInfoLteBuilder
import org.robolectric.shadows.CellInfoNrBuilder
import org.robolectric.shadows.CellSignalStrengthLteBuilder
import org.robolectric.shadows.CellSignalStrengthNrBuilder
import org.robolectric.shadows.NetworkRegistrationInfoTestBuilder
import org.robolectric.shadows.ServiceStateBuilder
import org.robolectric.shadows.ShadowNetworkCapabilities
import org.robolectric.shadows.ShadowSubscriptionManager
import org.robolectric.shadows.ShadowTelephonyManager
import org.robolectric.shadows.SignalStrengthBuilder

/** The Android adapter on Robolectric's telephony shadows, NetMonster Core included. */
@RunWith(AndroidJUnit4::class)
@Config(sdk = [36])
class AndroidTelephonyPortTest {

    private val app: Application = ApplicationProvider.getApplicationContext()
    private val clock = ManualClock(elapsed = 9_000_000)
    private lateinit var port: AndroidTelephonyPort
    private lateinit var tm: TelephonyManager
    private lateinit var subTm: TelephonyManager

    @Before
    fun setUp() {
        shadowOf(app).grantPermissions(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)
        tm = app.getSystemService(TelephonyManager::class.java)
        subTm = shadowCopy()
        shadowOf(tm).setTelephonyManagerForSubscriptionId(SUB, subTm)
        ShadowSubscriptionManager.setDefaultDataSubscriptionId(SUB)
        port = AndroidTelephonyPort(app, clock)
    }

    @After
    fun tearDown() {
        port.close()
        ShadowSubscriptionManager.reset()
    }

    /** A second TelephonyManager instance with its own shadow, as for another SIM. */
    private fun shadowCopy(): TelephonyManager {
        val ctor = TelephonyManager::class.java.getDeclaredConstructor(Context::class.java)
        ctor.isAccessible = true
        return ctor.newInstance(app)
    }

    @Test
    fun dataSimComesFromSubscriptionManager() {
        assertEquals(SUB, port.dataSubscriptionId())
        ShadowSubscriptionManager.setDefaultDataSubscriptionId(SubscriptionManager.INVALID_SUBSCRIPTION_ID)
        assertEquals(TelephonyPort.DEFAULT_SUBSCRIPTION, port.dataSubscriptionId())
    }

    @Test
    fun theActiveDataSimWinsOverTheDefaultOne() {
        // Automatic data switching: data runs on SIM 9 while the default data SIM stays 7.
        ShadowSubscriptionManager.setActiveDataSubscriptionId(9)
        assertEquals(9, port.dataSubscriptionId())
        ShadowSubscriptionManager.setActiveDataSubscriptionId(SubscriptionManager.INVALID_SUBSCRIPTION_ID)
        assertEquals("invalid active id: the default", SUB, port.dataSubscriptionId())
    }

    @Test
    fun identityReadsTheDataSimAndCountsReadySims() {
        shadowOf(subTm).apply {
            setNetworkOperator("42502")
            setNetworkOperatorName("Cellcom")
            setSimOperator("42502")
            setIsNetworkRoaming(false)
        }
        shadowOf(tm).apply {
            setNetworkOperator("42501")
            setActiveModemCount(2)
            setSimState(0, TelephonyManager.SIM_STATE_READY)
            setSimState(1, TelephonyManager.SIM_STATE_ABSENT)
        }
        val one = port.networkIdentity(SUB)
        assertEquals(NetworkIdentityRaw("42502", "Cellcom", "42502", false, 1), one)
        shadowOf(tm).setSimState(1, TelephonyManager.SIM_STATE_READY)
        assertEquals(2, port.networkIdentity(SUB).readySimCount)
        assertEquals("42501", port.networkIdentity(TelephonyPort.DEFAULT_SUBSCRIPTION).operatorNumeric)
    }

    @Test
    fun cellInfoGoesThroughNetMonsterOnTheDataSim() {
        val stampNs = 8_999_100L * 1_000_000
        val lte = CellInfoLteBuilder.newBuilder()
            .setRegistered(true)
            .setCellConnectionStatus(CellInfo.CONNECTION_PRIMARY_SERVING)
            .setTimeStampNanos(stampNs)
            .setCellIdentity(
                CellIdentityLteBuilder.newBuilder().setMcc("425").setMnc("02").setCi(123456789).setPci(211)
                    .setTac(31042).setEarfcn(1850).setBands(intArrayOf(3)).setBandwidth(20000).build(),
            )
            .setCellSignalStrength(
                CellSignalStrengthLteBuilder.newBuilder().setRsrp(-104).setRsrq(-13).setRssi(-75).setRssnr(4)
                    .setCqi(9).setTimingAdvance(12).build(),
            )
            .build()
        val nr = CellInfoNrBuilder.newBuilder()
            .setRegistered(false)
            .setCellConnectionStatus(CellInfo.CONNECTION_SECONDARY_SERVING)
            .setTimeStampNanos(stampNs)
            .setCellIdentity(CellIdentityNrBuilder.newBuilder().setMcc("425").setMnc("02").setNci(68_000_000_001)
                .setPci(500).setTac(31042).setNrarfcn(636_666).setBands(intArrayOf(78)).build())
            .setCellSignalStrength(CellSignalStrengthNrBuilder.newBuilder().setSsRsrp(-98).setSsRsrq(-11).setSsSinr(7).build())
            .build()
        val neighbour = CellInfoLteBuilder.newBuilder()
            .setRegistered(false)
            .setCellConnectionStatus(CellInfo.CONNECTION_NONE)
            .setTimeStampNanos(stampNs)
            .setCellIdentity(CellIdentityLteBuilder.newBuilder().setPci(300).setEarfcn(1850).build())
            .setCellSignalStrength(CellSignalStrengthLteBuilder.newBuilder().setRsrp(-115).setRsrq(-15).build())
            .build()
        // The shadow keeps one static list for every TelephonyManager.
        shadowOf(subTm).setCallbackCellInfos(listOf(lte, nr, neighbour))

        val results = CopyOnWriteArrayList<CellResult>()
        val latch = CountDownLatch(1)
        port.requestCellInfo(SUB) { results += it; latch.countDown() }
        assertTrue(latch.await(5, TimeUnit.SECONDS))
        val cells = (results.single() as CellResult.Cells).cells
        assertEquals(3, cells.size)
        val serving = cells.single { it.role == CellRole.PRIMARY }
        assertEquals(CellRat.LTE, serving.rat)
        assertEquals(123456789L, serving.cellId)
        assertEquals(211, serving.pci)
        assertEquals(31042, serving.tac)
        assertEquals(1850, serving.arfcn)
        assertEquals("band from the EARFCN", 3, serving.band)
        assertEquals(20000, serving.bandwidthKhz)
        assertEquals(-104, serving.rsrp)
        assertEquals(-13, serving.rsrq)
        assertEquals(-75, serving.rssi)
        assertEquals(4, serving.sinr)
        assertEquals(9, serving.cqi)
        assertEquals(12, serving.timingAdvance)
        assertEquals(8_999_100L, serving.timestampMs)
        val leg = cells.single { it.role == CellRole.SECONDARY }
        assertEquals(CellRat.NR, leg.rat)
        assertEquals(-98, leg.ssRsrp)
        assertEquals(500, leg.pci)
        assertEquals(CellRole.NEIGHBOUR, cells.single { it.pci == 300 }.role)

        val reading = RadioReadingBuilder.build(CellSet(cells, clock.elapsed), ListenerState(), Transport.CELLULAR, clock.elapsed)!!
        assertEquals(Rat.NR, reading.rat)
        assertEquals(900, reading.cellInfoAgeMs)
        assertEquals(1, reading.neighbourCount)
    }

    @Test
    fun aCellInfoErrorIsAFailure() {
        shadowOf(subTm).setCallbackCellInfos(emptyList())
        shadowOf(subTm).setRequestCellInfoUpdateErrorValues(TelephonyManager.CellInfoCallback.ERROR_MODEM_ERROR, null)
        val results = CopyOnWriteArrayList<CellResult>()
        val latch = CountDownLatch(1)
        port.requestCellInfo(SUB) { results += it; latch.countDown() }
        assertTrue(latch.await(5, TimeUnit.SECONDS))
        assertEquals(CellResult.Failed("MODEM_ERROR"), results.single())
    }

    @Test
    fun listenersDeliverMappedValuesAndUnregister() {
        val received = Sink()
        val registration = port.listen(SUB, received)
        assertTrue(registration.refused.isEmpty())
        val last = shadowOf(subTm).lastTelephonyCallback as TelephonyCallback
        assertTrue("each listener on its own callback", last is TelephonyCallback.DisplayInfoListener)
        assertTrue(last !is TelephonyCallback.SignalStrengthsListener)
        assertTrue("no listener that needs READ_PHONE_STATE", last !is TelephonyCallback.CellInfoListener)

        // The shadow's notifications reach every callback registered on the data SIM's
        // manager. It sends no data connection events; see dataListenerMapsStateAndType.
        shadowOf(subTm).setTelephonyDisplayInfo(
            ShadowTelephonyManager.createTelephonyDisplayInfo(
                TelephonyManager.NETWORK_TYPE_LTE, TelephonyDisplayInfo.OVERRIDE_NETWORK_TYPE_NR_NSA,
            ),
        )
        shadowOf(subTm).setSignalStrength(
            SignalStrengthBuilder.newBuilder().setCellSignalStrengths(
                listOf(
                    CellSignalStrengthLteBuilder.newBuilder().setRsrp(-101).setRsrq(-12).setRssnr(6)
                        .setRssi(CellInfo.UNAVAILABLE).build(),
                    CellSignalStrengthNrBuilder.newBuilder().setSsRsrp(-95).setSsRsrq(-10).setSsSinr(9).build(),
                ),
            ).build(),
        )
        shadowOf(subTm).setServiceState(dataOnlyLte())
        // Delivery runs on the port's listener thread, after any values sent at registration.
        waitUntil({ "data ${received.data} display ${received.display} signal ${received.signal} service ${received.service}" }) {
            received.display.isNotEmpty() &&
                received.signal.any { it.lteRsrp == -101 } && received.service.any { it.inService }
        }

        assertEquals(DisplayOverride.NR_NSA, received.display.last().override)
        val signal = received.signal.last { it.lteRsrp == -101 }
        assertEquals(-101, signal.lteRsrp)
        assertEquals(-12, signal.lteRsrq)
        assertEquals(6, signal.lteSinr)
        assertNull("UNAVAILABLE is null", signal.lteRssi)
        assertEquals(-95, signal.nrSsRsrp)
        val service = received.service.last { it.inService }
        assertTrue("data registration alone counts as in service", service.inService)
        assertEquals(Rat.LTE, service.dataRat)
        assertEquals(15_000, service.primaryBandwidthKhz)

        registration.close()
        val before = listOf(received.signal.size, received.service.size, received.display.size)
        shadowOf(subTm).setSignalStrength(
            SignalStrengthBuilder.newBuilder().setCellSignalStrengths(
                listOf(CellSignalStrengthLteBuilder.newBuilder().setRsrp(-77).build()),
            ).build(),
        )
        shadowOf(subTm).setServiceState(dataOnlyLte())
        shadowOf(subTm).setTelephonyDisplayInfo(
            ShadowTelephonyManager.createTelephonyDisplayInfo(
                TelephonyManager.NETWORK_TYPE_LTE, TelephonyDisplayInfo.OVERRIDE_NETWORK_TYPE_NONE,
            ),
        )
        Thread.sleep(200)
        val after = listOf(received.signal.size, received.service.size, received.display.size)
        assertEquals("unregistered", before, after)
    }

    @Test
    fun dataListenerMapsStateAndType() {
        val received = Sink()
        port.listen(SUB, received, setOf(ListenerKind.DATA))
        val data = shadowOf(subTm).lastTelephonyCallback as TelephonyCallback
        assertTrue(data is TelephonyCallback.DataConnectionStateListener)
        assertTrue(data !is TelephonyCallback.SignalStrengthsListener)
        (data as TelephonyCallback.DataConnectionStateListener)
            .onDataConnectionStateChanged(TelephonyManager.DATA_CONNECTED, TelephonyManager.NETWORK_TYPE_NR)
        assertEquals(DataConnectionSnapshot(DataState.CONNECTED, Rat.NR, clock.elapsed), received.data.single())
    }

    @Test
    fun onlyTheAskedListenersAreRegistered() {
        val received = Sink()
        port.listen(SUB, received, setOf(ListenerKind.DISPLAY))
        val only = shadowOf(subTm).lastTelephonyCallback
        assertTrue(only is TelephonyCallback.DisplayInfoListener)
        shadowOf(subTm).setSignalStrength(
            SignalStrengthBuilder.newBuilder().setCellSignalStrengths(
                listOf(CellSignalStrengthLteBuilder.newBuilder().setRsrp(-77).build()),
            ).build(),
        )
        Thread.sleep(200)
        assertTrue(received.signal.isEmpty())
    }

    @Test
    fun outOfServiceStateIsNotInService() {
        val state = ServiceState().apply { setStateOutOfService() }
        assertEquals(false, PlatformTelephonyMapper.service(state, 1).inService)
    }

    @Test
    fun transportFollowsTheDefaultNetwork() {
        val cm = app.getSystemService(ConnectivityManager::class.java)
        val network = cm.activeNetwork
        assertNotNull(network)
        val caps = ShadowNetworkCapabilities.newInstance()
        shadowOf(caps).addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
        shadowOf(cm).setNetworkCapabilities(network, caps)
        assertEquals(Transport.WIFI, port.defaultTransport())
        val cell = ShadowNetworkCapabilities.newInstance()
        shadowOf(cell).addTransportType(NetworkCapabilities.TRANSPORT_CELLULAR)
        shadowOf(cm).setNetworkCapabilities(network, cell)
        assertEquals(Transport.CELLULAR, port.defaultTransport())
        shadowOf(cm).setDefaultNetworkActive(false)
        shadowOf(cm).setActiveNetworkInfo(null)
        assertEquals(Transport.NONE, port.defaultTransport())
    }

    @Test
    fun mapsNetworkTypesAndOverrides() {
        assertEquals(Rat.LTE, PlatformTelephonyMapper.rat(TelephonyManager.NETWORK_TYPE_LTE))
        assertEquals(Rat.LTE, PlatformTelephonyMapper.rat(19))
        assertEquals(Rat.NR, PlatformTelephonyMapper.rat(TelephonyManager.NETWORK_TYPE_NR))
        assertEquals(Rat.G3, PlatformTelephonyMapper.rat(TelephonyManager.NETWORK_TYPE_HSPAP))
        assertEquals(Rat.G2, PlatformTelephonyMapper.rat(TelephonyManager.NETWORK_TYPE_EDGE))
        assertNull(PlatformTelephonyMapper.rat(TelephonyManager.NETWORK_TYPE_IWLAN))
        assertNull(PlatformTelephonyMapper.rat(TelephonyManager.NETWORK_TYPE_UNKNOWN))
        assertEquals(DataState.DISCONNECTED, PlatformTelephonyMapper.dataState(4))
        assertEquals(DataState.CONNECTED, PlatformTelephonyMapper.dataState(5))
        assertEquals(DataState.UNKNOWN, PlatformTelephonyMapper.dataState(TelephonyManager.DATA_UNKNOWN))
        @Suppress("DEPRECATION")
        assertEquals(
            DisplayOverride.NR_ADVANCED,
            PlatformTelephonyMapper.displayOverride(TelephonyDisplayInfo.OVERRIDE_NETWORK_TYPE_NR_NSA_MMWAVE),
        )
        assertNull(PlatformTelephonyMapper.displayOverride(99))
    }

    private fun waitUntil(state: () -> String = { "" }, condition: () -> Boolean) {
        val end = System.nanoTime() + TimeUnit.SECONDS.toNanos(5)
        while (!condition()) {
            assertTrue("timed out: ${state()}", System.nanoTime() < end)
            Thread.sleep(10)
        }
    }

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
            .setCellBandwidths(intArrayOf(15_000, 10_000))
            .build()
    }

    private class Sink : TelephonyEventSink {
        val signal = CopyOnWriteArrayList<SignalSnapshot>()
        val service = CopyOnWriteArrayList<ServiceSnapshot>()
        val data = CopyOnWriteArrayList<DataConnectionSnapshot>()
        val display = CopyOnWriteArrayList<DisplaySnapshot>()
        val latch = CountDownLatch(4)
        override fun onSignal(signal: SignalSnapshot) { this.signal += signal; latch.countDown() }
        override fun onService(service: ServiceSnapshot) { this.service += service; latch.countDown() }
        override fun onDataConnection(data: DataConnectionSnapshot) { this.data += data; latch.countDown() }
        override fun onDisplay(display: DisplaySnapshot) { this.display += display; latch.countDown() }
    }

    private companion object {
        const val SUB = 7
    }
}
