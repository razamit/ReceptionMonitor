package com.rzailabs.receptionmonitor.ui

import android.os.Bundle
import android.util.Log
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.rzailabs.receptionmonitor.BuildConfig
import com.rzailabs.receptionmonitor.R
import com.rzailabs.receptionmonitor.ReceptionMonitorApp
import com.rzailabs.receptionmonitor.consent.ConsentViewModel
import com.rzailabs.receptionmonitor.permissions.StartRideCoordinator
import com.rzailabs.receptionmonitor.recorder.service.RecorderLauncher
import com.rzailabs.receptionmonitor.ui.screens.AboutInfo
import com.rzailabs.receptionmonitor.ui.screens.AppActions
import com.rzailabs.receptionmonitor.ui.screens.AppRoot
import com.rzailabs.receptionmonitor.ui.screens.ConsentScreen
import com.rzailabs.receptionmonitor.ui.screens.DeleteFailedDialog
import com.rzailabs.receptionmonitor.ui.screens.NotSavedDialog
import com.rzailabs.receptionmonitor.ui.theme.AppTheme
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch

/** Functional screens until the approved design (W15). Styling lives in ui/theme. */
class MainActivity : ComponentActivity() {

    private val container get() = (application as ReceptionMonitorApp).container

    private val recorderViewModel: RecorderViewModel by viewModels {
        viewModelFactory {
            initializer {
                val judge = container.privacy?.corridorJudge
                val check = judge?.let { j ->
                    CorridorCheck { fix -> j.isOnTrack(fix.lat, fix.lon, fix.accuracyM?.toDouble(), fix.isMock) }
                }
                RecorderViewModel(container.recordingManager.status, check)
            }
        }
    }
    private val rideListViewModel: RideListViewModel by viewModels {
        viewModelFactory {
            initializer {
                RideListViewModel(
                    recordings = container.store.recordings(),
                    summaries = container.summaries.summaries,
                    onFinished = { id -> container.scope.launch { container.summaries.summarize(id) } },
                    deleteRide = container::deleteRecording,
                )
            }
        }
    }
    private val uploadsViewModel: UploadsViewModel by viewModels {
        viewModelFactory {
            initializer {
                val upload = container.upload
                if (upload == null) {
                    UploadsViewModel(available = false)
                } else {
                    UploadsViewModel(
                        available = true,
                        enabled = upload.enabled,
                        rides = upload.observe(),
                        onSetEnabled = upload::setEnabled,
                        switchOffUnsaved = { upload.switchOffUnsaved },
                        onDelete = upload::deleteUpload,
                    )
                }
            }
        }
    }
    private val consentViewModel: ConsentViewModel by viewModels {
        viewModelFactory { initializer { ConsentViewModel(container.texts.consent(), container.consent, container::withdrawConsent) } }
    }

    private lateinit var startRide: StartRideCoordinator

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        startRide = StartRideCoordinator(this) { container.consent.isGranted() }
        val policy = container.texts.privacyPolicy()
        val about = AboutInfo(
            appVersion = BuildConfig.VERSION_NAME,
            consentVersion = container.consent.currentVersion,
            filterVersion = container.privacy?.filterVersion,
            geomVersion = container.privacy?.geomVersion,
            debugBuild = BuildConfig.DEBUG,
        )
        val actions = AppActions(
            onStart = startRide::start,
            onStop = startRide::stop,
            onOpenLocationSettings = startRide::openLocationSettings,
            onConfirmPrompt = startRide::confirmPrompt,
            onDismissPrompt = startRide::dismissPrompt,
            onExport = ::export,
            onDelete = rideListViewModel::delete,
            onDeleteUpload = uploadsViewModel::delete,
            onToggleUpload = { on -> if (!on || consentViewModel.mayEnableUploads()) uploadsViewModel.setEnabled(on) },
            onWithdraw = {
                consentViewModel.withdraw()
                RecorderLauncher.stop(this)
            },
        )
        setContent {
            AppTheme {
                val granted by container.consent.granted.collectAsStateWithLifecycle()
                val uploads by uploadsViewModel.state.collectAsStateWithLifecycle()
                if (!granted) {
                    ConsentScreen(consentViewModel, policy, uploads.onServer, uploadsViewModel::delete, onAccepted = {})
                } else {
                    val nav = remember { AppCoordinator() }
                    val recorder by recorderViewModel.uiState.collectAsStateWithLifecycle()
                    val rows by rideListViewModel.rows.collectAsStateWithLifecycle()
                    AppRoot(
                        nav = nav,
                        recorder = recorder,
                        rows = rows,
                        uploads = uploads,
                        prompt = startRide.prompt,
                        locationMissing = startRide.locationMissing,
                        locationOff = startRide.locationOff,
                        canExport = container.exporter != null,
                        policy = policy,
                        about = about,
                        actions = actions,
                    )
                }
                val uploadDeleteFailed by uploadsViewModel.deleteFailed.collectAsStateWithLifecycle()
                val rideDeleteFailed by rideListViewModel.deleteFailed.collectAsStateWithLifecycle()
                if (uploadDeleteFailed || rideDeleteFailed) {
                    DeleteFailedDialog(onDismiss = {
                        uploadsViewModel.dismissDeleteFailed()
                        rideListViewModel.dismissDeleteFailed()
                    })
                }
                val withdrawFailed by consentViewModel.withdrawFailed.collectAsStateWithLifecycle()
                if (withdrawFailed) NotSavedDialog(R.string.withdraw_not_saved, onDismiss = consentViewModel::dismissWithdrawFailed)
                val switchNotSaved by uploadsViewModel.switchNotSaved.collectAsStateWithLifecycle()
                switchNotSaved?.let {
                    val text = if (it == SwitchNotSaved.OFF) R.string.upload_off_not_saved else R.string.upload_on_not_saved
                    NotSavedDialog(text, onDismiss = uploadsViewModel::dismissSwitchNotSaved)
                }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        container.upload?.retryUnsaved()
    }

    override fun onStop() {
        super.onStop()
        container.upload?.retryUnsaved()
    }

    private fun export(id: String) {
        val exporter = container.exporter ?: return
        lifecycleScope.launch {
            // An export failure must never take the process down, since a recording may be
            // running in the same process (W17a review item 3).
            val ok = try {
                exporter.exportAndShare(this@MainActivity, id)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                Log.e(TAG, "export failed", e)
                false
            }
            if (!ok) Toast.makeText(this@MainActivity, R.string.export_failed, Toast.LENGTH_LONG).show()
        }
    }

    private companion object {
        const val TAG = "ReceptionMonitor"
    }
}
