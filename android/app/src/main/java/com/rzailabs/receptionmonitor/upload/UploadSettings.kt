package com.rzailabs.receptionmonitor.upload

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/** Where the upload switch is kept. */
interface UploadSettingsStore {
    fun enabledSinceWallMs(): Long?
    fun setEnabledSince(wallMs: Long?)
    /** The app version of the last upload run, or null. */
    fun lastVersionCode(): Int?
    fun setLastVersionCode(code: Int)
    /** Consent was withdrawn and its rides are still to be dropped from the queue. */
    fun withdrawalPending(): Boolean
    /** Switches uploads off and sets [withdrawalPending], in one write. */
    fun setWithdrawn()
    fun clearWithdrawal()
}

class PrefsUploadSettingsStore(context: Context) : UploadSettingsStore {
    private val prefs = context.applicationContext.getSharedPreferences("upload_settings", Context.MODE_PRIVATE)

    override fun enabledSinceWallMs(): Long? = if (prefs.contains(KEY)) prefs.getLong(KEY, 0) else null

    override fun setEnabledSince(wallMs: Long?) {
        prefs.edit().apply { if (wallMs == null) remove(KEY) else putLong(KEY, wallMs) }.commit()
    }

    override fun lastVersionCode(): Int? = if (prefs.contains(KEY_VERSION)) prefs.getInt(KEY_VERSION, 0) else null

    override fun setLastVersionCode(code: Int) {
        prefs.edit().putInt(KEY_VERSION, code).commit()
    }

    override fun withdrawalPending(): Boolean = prefs.getBoolean(KEY_WITHDRAWN, false)

    override fun setWithdrawn() {
        prefs.edit().remove(KEY).putBoolean(KEY_WITHDRAWN, true).commit()
    }

    override fun clearWithdrawal() {
        prefs.edit().remove(KEY_WITHDRAWN).commit()
    }

    private companion object {
        const val KEY = "enabled_since_wall_ms"
        const val KEY_VERSION = "last_version_code"
        const val KEY_WITHDRAWN = "withdrawal_pending"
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

    /**
     * True from the moment the rider withdrew consent until the queue dropped the rides
     * (decision 28). Kept on disk, so an app kill in between is made up for later. Not
     * read off the missing consent: that is also missing when only the text changed.
     */
    val withdrawalPending: Boolean get() = store.withdrawalPending()

    /** Agreeing again later does not switch uploads back on. */
    fun markWithdrawn() {
        store.setWithdrawn()
        _enabled.value = false
    }

    fun withdrawalFinished() = store.clearWithdrawal()

    /** Runs [action] when [code] is not the version of the last run. Kept only once it succeeded. */
    suspend fun onNewVersion(code: Int, action: suspend () -> Unit) {
        if (store.lastVersionCode() == code) return
        action()
        store.setLastVersionCode(code)
    }
}
