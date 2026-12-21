package com.rzailabs.receptionmonitor.ui

import android.Manifest
import android.os.Build
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import com.rzailabs.receptionmonitor.recorder.service.RecorderLauncher
import com.rzailabs.receptionmonitor.recorder.service.RecorderService

/**
 * The Start flow: ask for precise location (and notifications on Android 13+), then
 * start the service from this visible activity. Register in onCreate, before STARTED.
 */
class StartRideCoordinator(
    private val activity: ComponentActivity,
    private val onLocationDenied: () -> Unit,
) {
    private val request = activity.registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) { result ->
        if (result[Manifest.permission.ACCESS_FINE_LOCATION] == true) {
            RecorderLauncher.start(activity)
        } else {
            onLocationDenied()
        }
    }

    fun start() {
        if (RecorderService.hasFineLocation(activity)) {
            RecorderLauncher.start(activity)
            return
        }
        val permissions = buildList {
            add(Manifest.permission.ACCESS_FINE_LOCATION)
            add(Manifest.permission.ACCESS_COARSE_LOCATION)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) add(Manifest.permission.POST_NOTIFICATIONS)
        }
        request.launch(permissions.toTypedArray())
    }

    fun stop() = RecorderLauncher.stop(activity)
}
