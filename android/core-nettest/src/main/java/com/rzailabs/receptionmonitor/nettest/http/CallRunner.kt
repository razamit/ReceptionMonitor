package com.rzailabs.receptionmonitor.nettest.http

import java.io.IOException
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.runInterruptible
import okhttp3.Call
import okhttp3.Response

/** How a call ended. */
sealed interface CallResult<out T> {
    data class Done<T>(val value: T) : CallResult<T>

    /** [timedOut] is true when our own timer cancelled the call. */
    data class Failed(val error: IOException, val timedOut: Boolean) : CallResult<Nothing>
}

/**
 * Runs a blocking OkHttp call on the IO dispatcher with a hard time limit.
 *
 * - After [timeoutMs] the call is cancelled and the result is [CallResult.Failed] with
 *   `timedOut = true`, whatever exception the cancel caused.
 * - When the calling coroutine is cancelled (the recording stopped), the call is
 *   cancelled too, so no socket outlives the tests; the cancellation propagates.
 * - [block] reads the response on the IO thread; anything it saved before a failure
 *   is still in the caller's hands.
 */
suspend fun <T> runCall(call: Call, timeoutMs: Long, block: (Response) -> T): CallResult<T> = coroutineScope {
    val timedOut = AtomicBoolean(false)
    val timer = launch {
        delay(timeoutMs)
        timedOut.set(true)
        call.cancel()
    }
    // Socket reads ignore thread interrupts; cancelling the call is what unblocks them.
    val canceller = launch {
        try {
            awaitCancellation()
        } finally {
            call.cancel()
        }
    }
    try {
        CallResult.Done(runInterruptible(Dispatchers.IO) { call.execute().use(block) })
    } catch (e: IOException) {
        // A cancel caused by the recording stopping is not a test result.
        ensureActive()
        CallResult.Failed(e, timedOut.get())
    } finally {
        timer.cancel()
        canceller.cancel()
    }
}
