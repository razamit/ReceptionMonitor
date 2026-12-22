package com.rzailabs.receptionmonitor.upload.work

import com.rzailabs.receptionmonitor.upload.UploadManager
import kotlinx.coroutines.CancellationException

/** What the app allows now. Asked when a run starts and before every upload request. */
data class UploadGate(
    /** The rider's "Upload rides" switch. Off by default. */
    val uploadsOn: Boolean,
    /** The rider's consent holds. Withdrawn: nothing more is sent, except deletes. */
    val consent: Boolean,
    /** A recording is running: no uploads then, so tests and uploads never share the link. */
    val recording: Boolean,
) {
    val uploadsAllowed: Boolean get() = uploadsOn && consent && !recording
}

/**
 * One background run: finish a withdrawal of consent that was cut off, prepare finished
 * recordings, then send. With uploads not allowed, owed delete calls still go out (a
 * delete is the rider's right and carries no ride data).
 */
class UploadCycle(
    private val manager: UploadManager,
    private val gate: () -> UploadGate,
    /** Lets requests that waited for an app update go, when this is a new version. */
    private val noteAppVersion: suspend () -> Unit = {},
    /**
     * Drops the rides of a withdrawn consent when that is still to be done. Until it
     * worked, [gate] must keep uploads closed.
     */
    private val finishWithdrawal: suspend () -> Unit = {},
    /** Turns finished recordings into queue entries (app side: it owns the raw ticks). */
    private val prepareFinished: suspend () -> Unit,
) {
    /** Returns the seconds until the next request is due, or null when nothing is due. */
    suspend fun runOnce(): Long? {
        noteAppVersion()
        // Neither step may hold back deletes or other rides; the worker sees the failure
        // after the run and tries again.
        val withdrawFailure = failureOf(finishWithdrawal)
        val allowed = gate().uploadsAllowed
        val prepareFailure = if (allowed) failureOf(prepareFinished) else null
        val next = manager.run(uploads = allowed, mayUpload = { gate().uploadsAllowed })
        (withdrawFailure ?: prepareFailure)?.let { throw it }
        return next?.let(manager::delayUntil)
    }

    private suspend fun failureOf(step: suspend () -> Unit): Exception? = try {
        step()
        null
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        e
    }
}

/** The application implements this so the worker can find the cycle. */
interface UploadHost {
    /** Null when this build has no ingest service. */
    val uploadCycle: UploadCycle?
}
