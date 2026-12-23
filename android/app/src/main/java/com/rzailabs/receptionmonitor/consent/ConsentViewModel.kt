package com.rzailabs.receptionmonitor.consent

import androidx.lifecycle.ViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

data class ConsentUiState(
    val text: ConsentText?,
    /** Unticked by default (plan section 4, item 10). */
    val checked: Boolean = false,
    val showPolicy: Boolean = false,
    /** The list of uploaded rides is open. It needs no consent. */
    val showUploaded: Boolean = false,
) {
    val canContinue: Boolean get() = checked && text != null
}

/** Giving consent and withdrawing it. Continue does nothing until the box is ticked. */
class ConsentViewModel(
    text: ConsentText?,
    private val manager: ConsentManager,
    private val onWithdraw: () -> Unit = { manager.withdraw() },
) : ViewModel() {

    private val _state = MutableStateFlow(ConsentUiState(text))
    val state: StateFlow<ConsentUiState> = _state.asStateFlow()

    fun setChecked(checked: Boolean) = _state.update { it.copy(checked = checked) }

    fun showPolicy(show: Boolean) = _state.update { it.copy(showPolicy = show) }

    fun showUploaded(show: Boolean) = _state.update { it.copy(showUploaded = show) }

    /** Returns true when consent was recorded. */
    fun onContinue(): Boolean {
        val s = _state.value
        val text = s.text ?: return false
        if (!s.canContinue || text.version != manager.currentVersion) return false
        manager.accept()
        // Untick again, so a later withdrawal shows the box unticked.
        _state.update { it.copy(checked = false) }
        return true
    }

    private val _withdrawFailed = MutableStateFlow(false)

    /** The withdrawal is not saved (a full disk) and consent still stands; shown until dismissed. */
    val withdrawFailed: StateFlow<Boolean> = _withdrawFailed.asStateFlow()

    fun dismissWithdrawFailed() {
        _withdrawFailed.value = false
    }

    /** Never throws: the caller still has to stop a running recording. */
    fun withdraw() {
        _withdrawFailed.value = try {
            onWithdraw()
            false
        } catch (e: Exception) {
            true
        }
    }

    /**
     * Asked before the upload switch goes on. While a withdrawal is not saved nothing is
     * sent, so the switch stays off and the rider is told why.
     */
    fun mayEnableUploads(): Boolean {
        if (!manager.withdrawalUnsaved) return true
        _withdrawFailed.value = true
        return false
    }
}
