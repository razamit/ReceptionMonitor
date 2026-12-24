package com.rzailabs.receptionmonitor.upload

import android.content.Context
import com.rzailabs.receptionmonitor.commitOrThrow
import java.io.IOException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/** Where the upload switch is kept. */
interface UploadSettingsStore {
    fun enabledSinceWallMs(): Long?
    /**
     * Null switches uploads off. Throws IOException when it is not on the disk. For this
     * process switching off then holds all the same, and switching on does not.
     */
    fun setEnabledSince(wallMs: Long?)
    /** The app version of the last upload run, or null. */
    fun lastVersionCode(): Int?
    fun setLastVersionCode(code: Int)
    /** Consent was withdrawn and its rides are still to be dropped from the queue. */
    fun withdrawalPending(): Boolean
    /**
     * Switches uploads off and sets [withdrawalPending], in one write. Throws IOException
     * when that is not on the disk; for this process it holds all the same.
     */
    fun setWithdrawn()
    /** Throws IOException when that is not on the disk. [withdrawalPending] then stays set. */
    fun clearWithdrawal()
}

/**
 * One write at a time: every write takes the whole file, so another one must not carry a
 * value along that is about to be put back.
 */
class PrefsUploadSettingsStore(context: Context) : UploadSettingsStore {
    private val prefs = context.applicationContext.getSharedPreferences("upload_settings", Context.MODE_PRIVATE)

    override fun enabledSinceWallMs(): Long? = if (prefs.contains(KEY)) prefs.getLong(KEY, 0) else null

    @Synchronized
    override fun setEnabledSince(wallMs: Long?) {
        try {
            prefs.edit().apply { if (wallMs == null) remove(KEY) else putLong(KEY, wallMs) }.commitOrThrow()
        } catch (e: IOException) {
            // Out of memory again, or the next write of this file would switch uploads on.
            if (wallMs != null) prefs.edit().remove(KEY).commit()
            throw e
        }
    }

    override fun lastVersionCode(): Int? = if (prefs.contains(KEY_VERSION)) prefs.getInt(KEY_VERSION, 0) else null

    @Synchronized
    override fun setLastVersionCode(code: Int) {
        prefs.edit().putInt(KEY_VERSION, code).commit()
    }

    override fun withdrawalPending(): Boolean = prefs.getBoolean(KEY_WITHDRAWN, false)

    @Synchronized
    override fun setWithdrawn() {
        prefs.edit().remove(KEY).putBoolean(KEY_WITHDRAWN, true).commitOrThrow()
    }

    @Synchronized
    override fun clearWithdrawal() {
        try {
            prefs.edit().remove(KEY_WITHDRAWN).commitOrThrow()
        } catch (e: IOException) {
            // Back in memory, so the next run tries again. Until a write works the disk may
            // still say that uploads are on.
            prefs.edit().putBoolean(KEY_WITHDRAWN, true).commit()
            throw e
        }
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

    /**
     * True while the rider switched uploads off and that is not on the disk, so the next
     * process would read that they are on. Ended by [saveSwitchOff], or by switching on
     * when that is saved.
     */
    @Volatile var switchOffUnsaved: Boolean = false
        private set

    /**
     * Throws IOException when it is not on the disk. Uploads are then off in this process,
     * whichever way the switch went: off holds at once, and on needs to be saved first.
     */
    @Synchronized
    fun setEnabled(on: Boolean) {
        if (on == _enabled.value && !switchOffUnsaved) return
        if (on) {
            store.setEnabledSince(wallMs())
            switchOffUnsaved = false
            _enabled.value = true
        } else {
            _enabled.value = false
            switchOffUnsaved = true
            saveSwitchOff()
        }
    }

    /** Tries again to save a switch off. Does nothing when none is waiting. Throws as [setEnabled]. */
    @Synchronized
    fun saveSwitchOff() {
        if (!switchOffUnsaved) return
        store.setEnabledSince(null)
        switchOffUnsaved = false
    }

    /**
     * True from the moment the rider withdrew consent until the queue dropped the rides
     * (decision 28). Kept on disk, so an app kill in between is made up for later. Not
     * read off the missing consent: that is also missing when only the text changed.
     */
    val withdrawalPending: Boolean get() = store.withdrawalPending()

    /**
     * Agreeing again later does not switch uploads back on. Throws IOException when it is
     * not on the disk; uploads are off in this process all the same.
     */
    fun markWithdrawn() {
        _enabled.value = false
        store.setWithdrawn()
    }

    fun withdrawalFinished() = store.clearWithdrawal()

    /** Runs [action] when [code] is not the version of the last run. Kept only once it succeeded. */
    suspend fun onNewVersion(code: Int, action: suspend () -> Unit) {
        if (store.lastVersionCode() == code) return
        action()
        store.setLastVersionCode(code)
    }
}
