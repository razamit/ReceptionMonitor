package com.rzailabs.receptionmonitor.consent

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/** Where the accepted consent version is kept. */
interface ConsentStore {
    /** The consent version the rider accepted, or null. */
    fun acceptedVersion(): Int?
    fun setAcceptedVersion(version: Int?)
}

/** Kept in the app's private preferences, which are excluded from backup like the ride store. */
class PrefsConsentStore(context: Context) : ConsentStore {
    private val prefs = context.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    override fun acceptedVersion(): Int? = prefs.getInt(KEY, NONE).takeIf { it != NONE }

    override fun setAcceptedVersion(version: Int?) {
        prefs.edit().apply { if (version == null) remove(KEY) else putInt(KEY, version) }.commit()
    }

    private companion object {
        const val FILE = "consent"
        const val KEY = "accepted_version"
        const val NONE = -1
    }
}

/**
 * Whether the rider agreed to the current consent text. A new text version asks again
 * (W31 policy, "Changes"). Recording is allowed only while [granted] is true.
 */
class ConsentManager(private val store: ConsentStore, val currentVersion: Int) {

    private val _granted = MutableStateFlow(store.acceptedVersion() == currentVersion)
    val granted: StateFlow<Boolean> = _granted.asStateFlow()

    fun isGranted(): Boolean = _granted.value

    /** Called only from the consent screen, after the rider ticked the box. */
    fun accept() {
        store.setAcceptedVersion(currentVersion)
        _granted.value = true
    }

    /** Withdraws consent. The caller stops a running recording. */
    fun withdraw() {
        store.setAcceptedVersion(null)
        _granted.value = false
    }
}
