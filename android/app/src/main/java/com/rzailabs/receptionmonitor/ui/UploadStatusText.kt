package com.rzailabs.receptionmonitor.ui

import androidx.annotation.StringRes
import com.rzailabs.receptionmonitor.R
import com.rzailabs.receptionmonitor.upload.queue.RideStatus

/** A string resource and the value it may show. */
data class StatusText(@StringRes val id: Int, val arg: String? = null)

/**
 * The status line of a ride. A delete held back by a 426 answer says that it is a delete
 * that waits, so the rider knows the ride is still on the server.
 */
fun UploadRow.statusText(): StatusText = when (status) {
    RideStatus.QUEUED -> StatusText(if (waitingUpdate) R.string.upload_needs_update else R.string.upload_queued)
    RideStatus.UPLOADING -> StatusText(if (waitingUpdate) R.string.upload_needs_update else R.string.upload_uploading)
    RideStatus.UPLOADED -> StatusText(R.string.upload_done)
    RideStatus.REJECTED -> StatusText(R.string.upload_rejected, reason ?: "-")
    RideStatus.TOO_SHORT -> StatusText(R.string.upload_too_short)
    RideStatus.DELETED -> StatusText(
        when {
            !deletePending -> R.string.upload_deleted
            waitingUpdate -> R.string.upload_deleting_needs_update
            else -> R.string.upload_deleting
        },
    )
    RideStatus.DELETE_FAILED -> StatusText(R.string.upload_delete_failed, reason ?: "-")
}
