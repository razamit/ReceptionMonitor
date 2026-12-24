package com.rzailabs.receptionmonitor.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.rzailabs.receptionmonitor.upload.queue.QueuedRide
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

/** What My rides shows of one ride in the upload queue. */
data class UploadRow(
    val order: Long,
    val fromStation: String,
    val toStation: String,
    val startedHour: String,
    val status: RideStatus,
    /** HTTP code, `expired`, `user`, `withdrawn`, `server` or a builder reason. */
    val reason: String?,
    /** Null for a ride that never got an ID (refused before upload). */
    val rideId: String?,
    /** The ride secret, the code for the delete form on the privacy page. */
    val deletionCode: String?,
    val waitingUpdate: Boolean,
    val deletePending: Boolean,
    /** See [QueuedRide.mayBeOnServer]. */
    val onServer: Boolean,
) {
    val canDelete: Boolean get() = status != RideStatus.DELETED && status != RideStatus.DELETE_FAILED && rideId != null

    /** Ride ID and deletion code stay in sight until the server confirmed the delete. */
    val showCode: Boolean get() = rideId != null && (status != RideStatus.DELETED || deletePending)
}

data class UploadsUiState(
    /** False when this build has no ingest service. */
    val available: Boolean,
    val enabled: Boolean = false,
    val rows: List<UploadRow> = emptyList(),
) {
    /** What the consent screen lists: the rides the server may still hold. */
    val onServer: List<UploadRow> get() = rows.filter { it.onServer }
}

/** Which way the rider moved the upload switch when it could not be saved. */
enum class SwitchNotSaved {
    /** The next process may upload again. */
    OFF,
    /** Uploads stay off, also in the next process. */
    ON,
}

/** The upload switch and the queue for My rides and Settings. Holds no upload logic. */
class UploadsViewModel(
    private val available: Boolean,
    enabled: Flow<Boolean> = flowOf(false),
    rides: Flow<List<QueuedRide>> = flowOf(emptyList()),
    /** Throws IOException when the switch is not saved. */
    private val onSetEnabled: (Boolean) -> Unit = {},
    private val switchOffUnsaved: () -> Boolean = { false },
    private val onDelete: suspend (Long) -> Unit = {},
) : ViewModel() {

    val state: StateFlow<UploadsUiState> = combine(enabled, rides) { on, list ->
        UploadsUiState(available = available, enabled = on, rows = list.sortedByDescending { it.order }.map(::toRow))
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), UploadsUiState(available))

    private val _switchNotSaved = MutableStateFlow<SwitchNotSaved?>(null)

    /** The switch is not saved (a full disk) and uploads are off for now; shown until dismissed. */
    val switchNotSaved: StateFlow<SwitchNotSaved?> = _switchNotSaved.asStateFlow()

    fun dismissSwitchNotSaved() {
        _switchNotSaved.value = null
    }

    fun setEnabled(on: Boolean) {
        if (!available) return
        _switchNotSaved.value = try {
            onSetEnabled(on)
            null
        } catch (e: IOException) {
            // A switch off that is still not saved matters more than the failed switching on.
            if (switchOffUnsaved()) SwitchNotSaved.OFF else SwitchNotSaved.ON
        }
    }

    private val _deleteFailed = MutableStateFlow(false)

    /** A delete could not be stored (a full disk, a database error); shown until dismissed. */
    val deleteFailed: StateFlow<Boolean> = _deleteFailed.asStateFlow()

    fun dismissDeleteFailed() {
        _deleteFailed.value = false
    }

    fun delete(order: Long) {
        viewModelScope.launch {
            try {
                onDelete(order)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // Never the end of the process: a recording may be running in it.
                _deleteFailed.value = true
            }
        }
    }

    companion object {
        fun toRow(r: QueuedRide): UploadRow {
            val id = r.rideId.takeIf { it.isNotEmpty() }
            return UploadRow(
                order = r.order, fromStation = r.fromStation, toStation = r.toStation, startedHour = r.startedHour,
                status = r.status, reason = r.reason, rideId = id,
                deletionCode = r.rideSecret.takeIf { id != null && it.isNotEmpty() },
                waitingUpdate = r.waitingUpdate, deletePending = r.deletePending,
                onServer = r.mayBeOnServer,
            )
        }
    }
}
