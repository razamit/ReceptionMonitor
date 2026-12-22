package com.rzailabs.receptionmonitor.upload

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/** Where the upload switch is kept. */
interface UploadSettingsStore {
    fun enabledSinceWallMs(): Long?
    fun setEnabledSince(wallMs: Long?)
}

class PrefsUploadSettingsStore(context: Context) : UploadSettingsStore {
    private val prefs = context.applicationContext.getSharedPreferences("upload_settings", Context.MODE_PRIVATE)

    override fun enabledSinceWallMs(): Long? = if (prefs.contains(KEY)) prefs.getLong(KEY, 0) else null

    override fun setEnabledSince(wallMs: Long?) {
        prefs.edit().apply { if (wallMs == null) remove(KEY) else putLong(KEY, wallMs) }.commit()
    }

    private companion object {
        const val KEY = "enabled_since_wall_ms"
    }
}

/**
 * The rider's "Upload rides" switch, off by default. Only recordings that started after
 * it was switched on are sent, so turning it on never sends rides recorded while the
 * rider had not chosen to share. Switching off stops new uploads; owed deletes still go.
 */
class UploadSettings(private val store: UploadSettingsStore, private val wallMs: () -> Long = System::currentTimeMillis) {
    private val _enabled = MutableStateFlow(store.enabledSinceWallMs() != null)
    val enabled: StateFlow<Boolean> = _enabled.asStateFlow()

    /** Recordings that started at or after this wall time may be sent; null when off. */
    fun enabledSinceWallMs(): Long? = store.enabledSinceWallMs()

    fun setEnabled(on: Boolean) {
        if (on == _enabled.value) return
        store.setEnabledSince(if (on) wallMs() else null)
        _enabled.value = on
    }
}
