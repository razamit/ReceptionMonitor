package com.rzailabs.receptionmonitor.consent

import android.content.Context
import com.rzailabs.receptionmonitor.commitOrThrow
import java.io.IOException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/** Where the accepted consent version is kept. */
interface ConsentStore {
    /** The consent version the rider accepted, or null. */
    fun acceptedVersion(): Int?
    /** Throws IOException when it is not on the disk, so the next process reads the old value. */
    fun setAcceptedVersion(version: Int?)
}

/** Kept in the app's private preferences, which are excluded from backup like the ride store. */
class PrefsConsentStore(context: Context) : ConsentStore {
    private val prefs = context.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    override fun acceptedVersion(): Int? = prefs.getInt(KEY, NONE).takeIf { it != NONE }

    override fun setAcceptedVersion(version: Int?) {
        prefs.edit().apply { if (version == null) remove(KEY) else putInt(KEY, version) }.commitOrThrow()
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

    /**
     * True while a withdrawal the rider asked for is not on the disk. [granted] still holds
     * then, since that is what the next process will read, but nothing may be sent for the
     * rest of this process. Only a withdrawal that is saved ends it.
     */
    @Volatile var withdrawalUnsaved: Boolean = false
        private set

    fun maySend(): Boolean = isGranted() && !withdrawalUnsaved

    /** Called only from the consent screen, after the rider ticked the box. */
    fun accept() {
        try {
            store.setAcceptedVersion(currentVersion)
        } catch (e: IOException) {
            // Consent that is not on the disk only means that the next process asks again.
        }
        _granted.value = true
    }

    /**
     * Withdraws consent, after [first]. When either throws, the withdrawal is not saved:
     * consent still shows as given and [withdrawalUnsaved] is set, so the rider can try
     * again. The caller stops a running recording either way.
     */
    fun withdraw(first: () -> Unit = {}) {
        withdrawalUnsaved = true
        first()
        store.setAcceptedVersion(null)
        _granted.value = false
        withdrawalUnsaved = false
    }
}
