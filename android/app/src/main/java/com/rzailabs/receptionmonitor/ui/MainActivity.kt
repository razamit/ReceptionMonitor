package com.rzailabs.receptionmonitor.ui

import android.os.Bundle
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
import com.rzailabs.receptionmonitor.ui.theme.AppTheme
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
                    deleteRide = { id ->
                        container.store.deleteRecording(id)
                        container.summaries.forget(id)
                    },
                )
            }
        }
    }
    private val consentViewModel: ConsentViewModel by viewModels {
        viewModelFactory { initializer { ConsentViewModel(container.texts.consent(), container.consent) } }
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
            onConfirmPrompt = startRide::confirmPrompt,
            onDismissPrompt = startRide::dismissPrompt,
            onExport = ::export,
            onDelete = rideListViewModel::delete,
            onWithdraw = {
                container.consent.withdraw()
                RecorderLauncher.stop(this)
            },
        )
        setContent {
            AppTheme {
                val granted by container.consent.granted.collectAsStateWithLifecycle()
                if (!granted) {
                    ConsentScreen(consentViewModel, policy, onAccepted = {})
                } else {
                    val nav = remember { AppCoordinator() }
                    val recorder by recorderViewModel.uiState.collectAsStateWithLifecycle()
                    val rows by rideListViewModel.rows.collectAsStateWithLifecycle()
                    AppRoot(
                        nav = nav,
                        recorder = recorder,
                        rows = rows,
                        prompt = startRide.prompt,
                        locationMissing = startRide.locationMissing,
                        canExport = container.exporter != null,
                        policy = policy,
                        about = about,
                        actions = actions,
                    )
                }
            }
        }
    }

    private fun export(id: String) {
        val exporter = container.exporter ?: return
        lifecycleScope.launch {
            if (!exporter.exportAndShare(this@MainActivity, id)) {
                Toast.makeText(this@MainActivity, R.string.export_failed, Toast.LENGTH_LONG).show()
            }
        }
    }
}
