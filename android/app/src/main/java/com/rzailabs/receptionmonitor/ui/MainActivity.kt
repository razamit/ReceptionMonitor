package com.rzailabs.receptionmonitor.ui

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.rzailabs.receptionmonitor.ReceptionMonitorApp

/** Plain functional screen until the approved design (W15, W17). */
class MainActivity : ComponentActivity() {

    private val container get() = (application as ReceptionMonitorApp).container

    private val recorderViewModel: RecorderViewModel by viewModels {
        viewModelFactory { initializer { RecorderViewModel(container.recordingManager.status) } }
    }
    private val rideListViewModel: RideListViewModel by viewModels {
        viewModelFactory { initializer { RideListViewModel(container.store.recordings()) } }
    }

    private var locationDenied by mutableStateOf(false)
    private lateinit var startRide: StartRideCoordinator

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        startRide = StartRideCoordinator(this) { locationDenied = true }
        setContent {
            MaterialTheme(colorScheme = lightColorScheme(primary = Color(0xFF2563EB))) {
                MainScreen(
                    recorderState = recorderViewModel.uiState,
                    rows = rideListViewModel.rows,
                    locationDenied = locationDenied,
                    onStart = {
                        locationDenied = false
                        startRide.start()
                    },
                    onStop = { startRide.stop() },
                )
            }
        }
    }
}
