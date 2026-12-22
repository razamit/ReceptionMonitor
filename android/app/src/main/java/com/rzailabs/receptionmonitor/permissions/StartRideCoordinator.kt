package com.rzailabs.receptionmonitor.permissions

import android.Manifest
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.LocationManager
import android.net.Uri
import android.os.Build
import android.os.SystemClock
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.ContextCompat
import androidx.core.location.LocationManagerCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import com.rzailabs.receptionmonitor.recorder.service.RecorderLauncher

/**
 * The Start flow: consent first, then location, then notifications, each with a short
 * explanation before the system dialog. Register in onCreate, before STARTED.
 * [prompt] is the explanation to show now, or null.
 */
class StartRideCoordinator(
    private val activity: ComponentActivity,
    private val consentGranted: () -> Boolean,
) {
    private val prefs = activity.getSharedPreferences("permissions", Context.MODE_PRIVATE)

    var prompt by mutableStateOf<PermissionStep?>(null)
        private set

    /** Set when Start failed because location is missing; cleared on the next Start. */
    var locationMissing by mutableStateOf(false)
        private set

    /**
     * True while the phone's own Location switch is off: GPS gives nothing then, so Start
     * does not record and the screen offers the location settings. Read at every resume.
     */
    var locationOff by mutableStateOf(false)
        private set

    private var locationRequestedAtMs = 0L
    private var locationAskedFor: PermissionStep? = null

    private val locationRequest = activity.registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) { _ ->
        val instant = SystemClock.elapsedRealtime() - locationRequestedAtMs < INSTANT_DENIAL_MS
        val askedFor = locationAskedFor
        locationAskedFor = null
        when {
            granted(Manifest.permission.ACCESS_FINE_LOCATION) -> {
                prefs.edit().putBoolean(KEY_LOCATION_BLOCKED, false).apply()
                advance()
            }
            // Denied with no dialog shown: "don't ask again". Offer the settings page now.
            instant && !activity.shouldShowRequestPermissionRationale(Manifest.permission.ACCESS_FINE_LOCATION) -> {
                prefs.edit().putBoolean(KEY_LOCATION_BLOCKED, true).apply()
                prompt = PermissionStep.LOCATION_BLOCKED
            }
            // Approximate chosen in the first dialog: explain and ask for precise right away.
            granted(Manifest.permission.ACCESS_COARSE_LOCATION) && askedFor == PermissionStep.EXPLAIN_LOCATION -> advance()
            else -> locationMissing = true
        }
    }

    init {
        activity.lifecycle.addObserver(
            LifecycleEventObserver { _, event -> if (event == Lifecycle.Event.ON_RESUME) refreshLocationEnabled() },
        )
    }

    fun refreshLocationEnabled() {
        val manager = activity.getSystemService(LocationManager::class.java)
        locationOff = manager != null && !LocationManagerCompat.isLocationEnabled(manager)
    }

    fun openLocationSettings() {
        try {
            activity.startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS))
        } catch (e: ActivityNotFoundException) {
            activity.startActivity(Intent(Settings.ACTION_SETTINGS))
        }
    }

    private val notificationRequest = activity.registerForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { _ ->
        prefs.edit().putBoolean(KEY_NOTIFICATIONS_ASKED, true).apply()
        advance()
    }

    fun start() {
        locationMissing = false
        advance()
    }

    private fun advance() {
        if (!consentGranted()) return
        when (val step = PermissionPlanner.next(facts())) {
            PermissionStep.READY -> {
                prompt = null
                refreshLocationEnabled()
                if (!locationOff) RecorderLauncher.start(activity)
            }
            else -> prompt = step
        }
    }

    /** The rider confirmed the explanation: ask the system, or open the settings page. */
    fun confirmPrompt() {
        val step = prompt ?: return
        prompt = null
        when (step) {
            PermissionStep.EXPLAIN_LOCATION, PermissionStep.EXPLAIN_PRECISE -> {
                locationRequestedAtMs = SystemClock.elapsedRealtime()
                locationAskedFor = step
                locationRequest.launch(
                    arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION),
                )
            }
            PermissionStep.EXPLAIN_NOTIFICATIONS -> if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                notificationRequest.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
            PermissionStep.LOCATION_BLOCKED -> activity.startActivity(
                Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", activity.packageName, null)),
            )
            PermissionStep.READY -> Unit
        }
    }

    /** The rider closed the explanation. A skipped notification prompt still starts the ride. */
    fun dismissPrompt() {
        val step = prompt
        prompt = null
        when (step) {
            PermissionStep.EXPLAIN_NOTIFICATIONS -> {
                prefs.edit().putBoolean(KEY_NOTIFICATIONS_ASKED, true).apply()
                advance()
            }
            null, PermissionStep.READY -> Unit
            else -> locationMissing = true
        }
    }

    fun stop() = RecorderLauncher.stop(activity)

    private fun granted(permission: String) =
        ContextCompat.checkSelfPermission(activity, permission) == PackageManager.PERMISSION_GRANTED

    private fun facts(): PermissionFacts {
        val needsNotifications = Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
        return PermissionFacts(
            fineLocation = granted(Manifest.permission.ACCESS_FINE_LOCATION),
            coarseLocation = granted(Manifest.permission.ACCESS_COARSE_LOCATION),
            notificationsRequired = needsNotifications,
            notifications = !needsNotifications || granted(Manifest.permission.POST_NOTIFICATIONS),
            locationBlocked = prefs.getBoolean(KEY_LOCATION_BLOCKED, false),
            locationRationale = activity.shouldShowRequestPermissionRationale(Manifest.permission.ACCESS_FINE_LOCATION),
            notificationsAsked = prefs.getBoolean(KEY_NOTIFICATIONS_ASKED, false),
        )
    }

    private companion object {
        const val KEY_LOCATION_BLOCKED = "location_blocked"
        /** A request answered faster than this showed no dialog. */
        const val INSTANT_DENIAL_MS = 300L
        const val KEY_NOTIFICATIONS_ASKED = "notifications_asked"
    }
}
