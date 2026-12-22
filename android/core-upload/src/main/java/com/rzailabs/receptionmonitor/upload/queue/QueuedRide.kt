package com.rzailabs.receptionmonitor.upload.queue

/**
 * Phone states of a ride (plan section 2; the model's client.py). `recorded` and
 * `filtered` happen before the queue; [QUEUED] means no chunk acknowledged since the last
 * start from seq 0.
 */
enum class RideStatus(val wire: String, val final: Boolean) {
    QUEUED("queued", false),
    UPLOADING("uploading", false),
    UPLOADED("uploaded", true),
    REJECTED("rejected", true),
    TOO_SHORT("too_short", true),
    DELETED("deleted", true),
    DELETE_FAILED("delete_failed", true),
}

/**
 * One ride in the upload queue, everything the queue persists apart from the bodies.
 * Times are seconds on the [QueueClock]. [order] is the queue order (insert order);
 * [deleteOrder] orders owed delete calls by when they became owed.
 */
data class QueuedRide(
    val order: Long,
    val rideId: String,
    val rideSecret: String,
    val recordingId: String?,
    val legIndex: Int,
    val chunkCount: Int,
    val sampleCount: Int,
    val status: RideStatus,
    val acked: Set<Int> = emptySet(),
    /** Server answer to the finish call: `accepted` or `quarantined`. */
    val answer: String? = null,
    /** Why the ride ended: an HTTP code, `expired`, `user`, `withdrawn`, `server`, or a builder reason. */
    val reason: String? = null,
    val queuedAt: Long,
    val nextAt: Long,
    val fails: Int = 0,
    val other5xx: Boolean = false,
    val waitingUpdate: Boolean = false,
    /** A chunk of this ride was handed to the transport at least once. */
    val attempted: Boolean = false,
    val deletePending: Boolean = false,
    val deleteNextAt: Long? = null,
    val deleteFails: Int = 0,
    val deleteOrder: Long? = null,
    val releaseNotBefore: String? = null,
    val fromStation: String = "",
    val toStation: String = "",
    val startedHour: String = "",
    val durationS: Int = 0,
) {
    /**
     * The server may hold something of this ride: a part of it was sent and no answer has
     * said that it is gone. True for every uploaded ride and every owed or failed delete.
     */
    val mayBeOnServer: Boolean
        get() = when (status) {
            RideStatus.DELETED -> deletePending
            RideStatus.UPLOADED, RideStatus.DELETE_FAILED -> true
            // A ride given up after a part was sent owes a delete; without one it is confirmed.
            RideStatus.REJECTED -> deletePending || (attempted && reason != UploadQueue.REASON_EXPIRED)
            else -> attempted
        }
}

/** The request bodies of one ride, gzip. Chunk bodies are dropped once the ride is final. */
class RideBodies(val chunks: List<ByteArray>, val finish: ByteArray, val delete: ByteArray)
