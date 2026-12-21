package com.rzailabs.receptionmonitor.nettest.http

import java.io.IOException
import java.io.InterruptedIOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import okhttp3.Call
import okhttp3.Response

/** How a call ended. */
sealed interface CallResult<out T> {
    data class Done<T>(val value: T) : CallResult<T>

    /** [timedOut] is true when our own timer cancelled the call. */
    data class Failed(val error: IOException, val timedOut: Boolean) : CallResult<Nothing>
}

/**
 * Runs a blocking OkHttp call on an IO thread with a hard time limit, and never waits
 * for that thread past the limit.
 *
 * - After [timeoutMs] the call is cancelled. Socket reads and writes end at once on a
 *   cancel; a name lookup does not (`Network.getAllByName` ignores both cancel and
 *   interrupts). So the result is taken from the thread only if it ends within
 *   [CANCEL_GRACE_MS] of the cancel; otherwise the result is [CallResult.Failed] with
 *   `timedOut = true` and the late thread's result is dropped (review W13 should-fix 2).
 * - When the calling coroutine is cancelled (the recording stopped), the call is
 *   cancelled too and the cancellation propagates at once, also during a hung lookup.
 * - [block] reads the response on the IO thread; anything it saved before a failure
 *   is still in the caller's hands.
 */
suspend fun <T> runCall(call: Call, timeoutMs: Long, block: (Response) -> T): CallResult<T> {
    val outcome = CompletableDeferred<Result<T>>()
    CallThreads.scope.launch {
        outcome.complete(runCatching { call.execute().use(block) })
    }
    try {
        val inTime = withTimeoutOrNull(timeoutMs) { outcome.await() }
        val result = inTime ?: run {
            call.cancel()
            withTimeoutOrNull(CANCEL_GRACE_MS) { outcome.await() }
                ?: return CallResult.Failed(InterruptedIOException("no answer within $timeoutMs ms"), timedOut = true)
        }
        return result.fold(
            onSuccess = { CallResult.Done(it) },
            onFailure = { e -> if (e is IOException) CallResult.Failed(e, timedOut = inTime == null) else throw e },
        )
    } catch (e: CancellationException) {
        // A cancel caused by the recording stopping is not a test result.
        call.cancel()
        throw e
    }
}

/** How long a cancelled call may take to hand back what it read. */
const val CANCEL_GRACE_MS = 500L

/** The threads calls run on. Detached, so a hung lookup never holds a caller. */
private object CallThreads {
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
}
