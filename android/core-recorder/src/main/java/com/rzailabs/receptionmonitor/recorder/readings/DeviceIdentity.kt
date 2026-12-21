package com.rzailabs.receptionmonitor.recorder.readings

import android.os.Build
import com.rzailabs.receptionmonitor.model.HeaderText

/**
 * Device fields of the ride header, already cleaned for the schema (device_text):
 * maker and model through [HeaderText], OS major version only.
 */
data class DeviceIdentity(val maker: String, val model: String, val osMajor: String) {
    companion object {
        fun current(): DeviceIdentity = of(Build.MANUFACTURER, Build.MODEL, Build.VERSION.RELEASE)

        fun of(rawMaker: String?, rawModel: String?, release: String?): DeviceIdentity = DeviceIdentity(
            maker = HeaderText.device(rawMaker),
            model = HeaderText.device(rawModel),
            osMajor = release?.substringBefore('.')?.takeIf { it.matches(Regex("^[0-9]{1,3}$")) }
                ?: Build.VERSION.SDK_INT.let(::osMajorFromSdk),
        )

        /** Fallback when the release string is odd: API level to Android major version. */
        internal fun osMajorFromSdk(sdk: Int): String = when {
            sdk >= 33 -> (sdk - 20).toString()   // 33 is Android 13, 36 is Android 16
            sdk == 32 -> "12"                     // 12L
            sdk >= 29 -> (sdk - 19).toString()   // 29 is Android 10, 31 is Android 12
            else -> "0"
        }
    }
}
