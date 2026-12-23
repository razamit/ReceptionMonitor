package com.rzailabs.receptionmonitor

import android.content.Context
import android.util.Log
import com.rzailabs.receptionmonitor.consent.ConsentManager
import com.rzailabs.receptionmonitor.consent.PrefsConsentStore
import com.rzailabs.receptionmonitor.consent.StoreTextLoader
import com.rzailabs.receptionmonitor.export.BuildTools
import com.rzailabs.receptionmonitor.export.RideExporter
import com.rzailabs.receptionmonitor.model.RecordingParams
import com.rzailabs.receptionmonitor.nettest.NetTestFactory
import com.rzailabs.receptionmonitor.privacy.PhonePrivacy
import com.rzailabs.receptionmonitor.recorder.clock.RecorderClock
import com.rzailabs.receptionmonitor.recorder.clock.SystemRecorderClock
import com.rzailabs.receptionmonitor.recorder.location.GpsLocationSource
import com.rzailabs.receptionmonitor.recorder.radio.AndroidTelephonyPort
import com.rzailabs.receptionmonitor.recorder.radio.TelephonyRadioSampler
import com.rzailabs.receptionmonitor.recorder.readings.AndroidDeviceStateSource
import com.rzailabs.receptionmonitor.recorder.readings.DeviceIdentity
import com.rzailabs.receptionmonitor.recorder.session.RecorderStatus
import com.rzailabs.receptionmonitor.recorder.session.RecordingManager
import com.rzailabs.receptionmonitor.recorder.session.TickSources
import com.rzailabs.receptionmonitor.recorder.session.TrackJudge
import com.rzailabs.receptionmonitor.recorder.session.UsableFixJudge
import com.rzailabs.receptionmonitor.recorder.store.RecordingOrigin
import com.rzailabs.receptionmonitor.recorder.store.RideStore
import com.rzailabs.receptionmonitor.recorder.store.RoomRideStore
import com.rzailabs.receptionmonitor.rides.RideFilterRunner
import com.rzailabs.receptionmonitor.rides.RideSummaryManager
import com.rzailabs.receptionmonitor.upload.PrefsUploadSettingsStore
import com.rzailabs.receptionmonitor.upload.UploadCoordinator
import com.rzailabs.receptionmonitor.upload.UploadService
import com.rzailabs.receptionmonitor.upload.UploadSettings
import com.rzailabs.receptionmonitor.upload.chunk.HeaderContext
import com.rzailabs.receptionmonitor.upload.work.UploadScheduler
import kotlinx.coroutines.CoroutineExceptionHandler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Builds the app's long-lived objects once per process. No DI framework. */
class AppContainer(
    context: Context,
    private val uploadService: (Context) -> UploadService? = { UploadService.create(it) },
) {
    private val appContext = context.applicationContext

    val params: RecordingParams = RecordingParams.DEFAULT
    val clock: RecorderClock = SystemRecorderClock
    /** A failure in a recording job is logged, never a crash of the recorder's process. */
    val scope: CoroutineScope = CoroutineScope(
        SupervisorJob() + Dispatchers.Default + CoroutineExceptionHandler { _, e -> Log.e(TAG, "background job failed", e) },
    )

    val store: RideStore by lazy { RoomRideStore.open(appContext) }

    /** The W31 texts in the app's language. */
    val texts = StoreTextLoader(appContext)

    /** Recording is allowed only with consent to the current text (plan section 4). */
    val consent: ConsentManager by lazy { ConsentManager(PrefsConsentStore(appContext), texts.consentVersion()) }

    val filterRunner: RideFilterRunner by lazy { RideFilterRunner(store) { privacy } }

    val summaries: RideSummaryManager by lazy { RideSummaryManager(filterRunner) }

    /** Raw export for field tests. Null in release builds. */
    val exporter: RideExporter? by lazy { BuildTools.exporter(appContext, store) { privacy } }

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

    /** Privacy filter, corridor judge and geometry from the bundled files (W11). */
    val privacy: PhonePrivacy? by lazy { PhonePrivacy.load() }

    /**
     * The end rules count a fix as on track when F1 and F2 accept it (plan section 3).
     * Without the bundled geometry they fall back to every usable fix; the filter then
     * fails closed on its own (F11), so nothing is uploaded either way.
     */
    private fun trackJudge(): TrackJudge {
        val judge = privacy?.corridorJudge ?: return UsableFixJudge(params)
        return TrackJudge { fix -> judge.isOnTrack(fix.lat, fix.lon, fix.accuracyM?.toDouble(), fix.isMock) }
    }

    val recordingManager: RecordingManager by lazy {
        RecordingManager(
            store = store,
            clock = clock,
            scope = scope,
            params = params,
            onError = { e -> Log.w(TAG, "recorder store failure", e) },
            judgeFactory = ::trackJudge,
            origin = { RecordingOrigin(consent.currentVersion, BuildConfig.VERSION_NAME, DeviceIdentity.current().osMajor) },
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

    /**
     * Upload (W12). Null when this build has no ingest address: the app then says upload
     * is not available. The rider's switch is off by default.
     */
    val upload: UploadCoordinator? by lazy {
        val service = uploadService(appContext) ?: return@lazy null
        UploadCoordinator(
            service = service,
            settings = UploadSettings(PrefsUploadSettingsStore(appContext)),
            rides = store,
            privacy = { privacy },
            recording = {
                val s = recordingManager.status.value
                s is RecorderStatus.Recording || s is RecorderStatus.Starting
            },
            consent = { consent.maySend() },
            appVersionCode = BuildConfig.VERSION_CODE,
            header = ::headerContext,
            scope = scope,
            schedule = { UploadScheduler.now(appContext) },
        )
    }

    /**
     * The rider withdraws consent. Uploads close first and stay closed until the rides
     * that were not fully uploaded are dropped, so agreeing again cannot send them. The
     * caller stops a running recording.
     *
     * Throws when the withdrawal is not on the disk (a full disk). Consent then still shows
     * as given, nothing is sent for the rest of this process, and the rides are dropped as
     * far as the disk allows. A process that ends before any write worked comes back with
     * the old state, so the rider has to be told.
     */
    fun withdrawConsent() {
        // A second tap: the first one is saved.
        if (!consent.isGranted()) return
        try {
            consent.withdraw(first = { upload?.markWithdrawn() })
        } finally {
            upload?.let { scope.launch { it.finishWithdrawal() } }
        }
    }

    /**
     * Deletes a recording from the phone, and its rides from the upload queue and the
     * server. Runs to its end once started.
     */
    suspend fun deleteRecording(id: String) = withContext(NonCancellable) {
        upload?.deleteRecording(id)
        store.deleteRecording(id)
        summaries.forget(id)
    }

    private fun headerContext(): HeaderContext {
        val device = DeviceIdentity.current()
        return HeaderContext(
            appVersion = BuildConfig.VERSION_NAME,
            osVersion = device.osMajor,
            deviceMaker = device.maker,
            deviceModel = device.model,
            consentVersion = consent.currentVersion,
        )
    }

    private companion object {
        const val TAG = "ReceptionMonitor"
    }
}
