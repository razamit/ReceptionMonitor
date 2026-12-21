package com.rzailabs.receptionmonitor.recorder.location

import android.Manifest
import android.content.Context
import android.location.Location
import androidx.core.location.LocationListenerCompat
import android.location.LocationManager
import androidx.annotation.RequiresPermission
import androidx.core.location.LocationCompat
import androidx.core.location.LocationManagerCompat
import androidx.core.location.LocationRequestCompat
import com.rzailabs.receptionmonitor.model.RawFix
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import java.util.concurrent.Executor

/**
 * Fixes from the platform GPS provider through LocationManager, every tick (plan
 * section 3: no Play services dependency). Needs ACCESS_FINE_LOCATION, checked by the
 * service before it starts a recording.
 */
class GpsLocationSource(
    private val context: Context,
    private val intervalMs: Long,
    private val executor: Executor = Executor { it.run() },
) : LocationSource {

    @RequiresPermission(Manifest.permission.ACCESS_FINE_LOCATION)
    override fun fixes(): Flow<RawFix> = callbackFlow {
        val manager = context.getSystemService(LocationManager::class.java)
        val listener = LocationListenerCompat { location -> trySend(location.toRawFix()) }
        val request = LocationRequestCompat.Builder(intervalMs)
            .setQuality(LocationRequestCompat.QUALITY_HIGH_ACCURACY)
            .setMinUpdateDistanceMeters(0f)
            .build()
        LocationManagerCompat.requestLocationUpdates(
            manager, LocationManager.GPS_PROVIDER, request, executor, listener,
        )
        awaitClose { LocationManagerCompat.removeUpdates(manager, listener) }
    }
}

/** Maps a platform fix to the raw model. Missing values stay null. */
fun Location.toRawFix(): RawFix = RawFix(
    lat = latitude,
    lon = longitude,
    accuracyM = if (hasAccuracy()) accuracy else null,
    speedMps = if (hasSpeed()) speed else null,
    bearingDeg = if (hasBearing()) bearing else null,
    altitudeM = if (hasAltitude()) altitude else null,
    elapsedMs = elapsedRealtimeNanos / 1_000_000L,
    wallMs = time,
    isMock = LocationCompat.isMock(this),
)
