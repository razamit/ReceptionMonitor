package com.rzailabs.receptionmonitor.upload.work

import com.rzailabs.receptionmonitor.upload.UploadManager

/** What the app allows at the moment a run starts. */
data class UploadGate(
    /** The rider's "Upload rides" switch. Off by default. */
    val uploadsOn: Boolean,
    /** A recording is running: no uploads then, so tests and uploads never share the link. */
    val recording: Boolean,
) {
    val uploadsAllowed: Boolean get() = uploadsOn && !recording
}

/**
 * One background run: prepare finished recordings, then send. With uploads not allowed,
 * owed delete calls still go out (a delete is the rider's right and carries no ride data).
 */
class UploadCycle(
    private val manager: UploadManager,
    private val gate: suspend () -> UploadGate,
    /** Turns finished recordings into queue entries (app side: it owns the raw ticks). */
    private val prepareFinished: suspend () -> Unit,
) {
    /** Returns the seconds until the next request is due, or null when nothing is due. */
    suspend fun runOnce(): Long? {
        val g = gate()
        if (g.uploadsAllowed) prepareFinished()
        val next = manager.run(uploads = g.uploadsAllowed) ?: return null
        return manager.delayUntil(next)
    }
}

/** The application implements this so the worker can find the cycle. */
interface UploadHost {
    /** Null when this build has no ingest service. */
    val uploadCycle: UploadCycle?
}
