package com.rzailabs.receptionmonitor.recorder.readings

import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.PowerManager
import com.rzailabs.receptionmonitor.model.DeviceReading
import kotlin.math.roundToInt

/** Reads battery level, charging and screen state from the platform. */
class AndroidDeviceStateSource(private val context: Context) : DeviceStateSource {

    override fun read(): DeviceReading {
        // A null receiver reads the sticky broadcast without registering anything.
        val battery: Intent? = context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val level = battery?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: -1
        val scale = battery?.getIntExtra(BatteryManager.EXTRA_SCALE, -1) ?: -1
        val pct = if (level >= 0 && scale > 0) (level * 100f / scale).roundToInt().coerceIn(0, 100) else null
        val plugged = battery?.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1) ?: -1
        val charging = if (battery == null) null else plugged > 0
        val power = context.getSystemService(PowerManager::class.java)
        return DeviceReading(batteryPct = pct, charging = charging, screenOn = power?.isInteractive)
    }
}
