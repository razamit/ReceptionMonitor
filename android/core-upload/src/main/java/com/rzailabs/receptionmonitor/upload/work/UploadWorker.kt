package com.rzailabs.receptionmonitor.upload.work

import android.content.Context
import android.util.Log
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequest
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CancellationException

/**
 * Runs the upload queue in the background (WorkManager, any network). After a run it
 * schedules the next one for when the queue says a request is due, so backoff and
 * Retry-After times hold across app kills and reboots.
 */
class UploadWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val cycle = (applicationContext as? UploadHost)?.uploadCycle ?: return Result.success()
        val delayS = try {
            cycle.runOnce()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            // Never the ride data in the log: only the error type.
            Log.w(TAG, "upload run failed: ${e.javaClass.simpleName}")
            return Result.retry()
        }
        if (delayS != null) UploadScheduler.later(applicationContext, delayS, fromLaterChain = TAG_LATER in tags)
        return Result.success()
    }

    companion object {
        private const val TAG = "ReceptionMonitor"
        const val TAG_NOW = "upload-now"
        const val TAG_LATER = "upload-later"
    }
}

/**
 * Two unique works. `upload-now` runs as soon as there is a network: after a recording
 * ends, the switch goes on, or a ride is deleted. It appends to a running one, so a run
 * is never cut off and a fresh run follows it. `upload-later` is the next due time; a
 * run from the now chain replaces it, a run from the later chain appends to itself
 * (replacing it would cancel the running worker).
 */
object UploadScheduler {

    fun now(context: Context) {
        WorkManager.getInstance(context)
            .enqueueUniqueWork(UploadWorker.TAG_NOW, ExistingWorkPolicy.APPEND_OR_REPLACE, request(0, UploadWorker.TAG_NOW))
    }

    fun later(context: Context, delayS: Long, fromLaterChain: Boolean) {
        val policy = if (fromLaterChain) ExistingWorkPolicy.APPEND_OR_REPLACE else ExistingWorkPolicy.REPLACE
        WorkManager.getInstance(context)
            .enqueueUniqueWork(UploadWorker.TAG_LATER, policy, request(delayS, UploadWorker.TAG_LATER))
    }

    internal fun request(delayS: Long, tag: String): OneTimeWorkRequest =
        OneTimeWorkRequestBuilder<UploadWorker>()
            .setInitialDelay(delayS.coerceIn(0L, MAX_DELAY_S), TimeUnit.SECONDS)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .addTag(tag)
            .build()

    /** The queue's longest wait is a day; a later wake simply finds nothing due yet. */
    private const val MAX_DELAY_S = 86_400L
}
