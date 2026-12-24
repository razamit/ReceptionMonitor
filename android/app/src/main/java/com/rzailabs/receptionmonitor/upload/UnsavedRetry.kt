package com.rzailabs.receptionmonitor.upload

import kotlin.time.Duration
import kotlin.time.Duration.Companion.seconds
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Tries again, inside this process and without a network, to save a switch off or a
 * withdrawal that a full disk did not take. The background run of WorkManager does the same
 * but waits for a network, which can be hours on a train.
 *
 * It sleeps until [ask] and ends its tries once nothing is [unsaved]. The waits are 5, 10,
 * 20 and 40 seconds and then a minute each. They hold no wake lock: while the phone sleeps
 * or the process is frozen no time passes here, and the next try comes after that.
 *
 * [save] runs in [scope], which must not be the main thread. It must save only what is
 * still the rider's choice at that moment.
 */
class UnsavedRetry(
    scope: CoroutineScope,
    private val unsaved: () -> Boolean,
    private val save: suspend () -> Unit,
) {
    /** Holds one request, so one that comes while the last try ends is not lost. */
    private val asked = Channel<Unit>(Channel.CONFLATED)

    init {
        scope.launch { for (request in asked) tryUntilSaved() }
    }

    /**
     * Starts the tries, the first one after [FIRST_WAIT]. During a wait it ends that wait, so
     * the next try comes at once. Does nothing when nothing is unsaved.
     */
    fun ask() {
        if (unsaved()) asked.trySend(Unit)
    }

    private suspend fun tryUntilSaved() {
        var wait = FIRST_WAIT
        while (unsaved()) {
            val askedAgain = withTimeoutOrNull(wait) { asked.receive() } != null
            wait = if (askedAgain) FIRST_WAIT else minOf(wait * 2, LONGEST_WAIT)
            // The rider may have settled it during the wait.
            if (!unsaved()) return
            // This try also answers a second request that came before it.
            asked.tryReceive()
            try {
                save()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // Still unsaved: the loop goes on.
            }
        }
    }

    private companion object {
        val FIRST_WAIT: Duration = 5.seconds
        val LONGEST_WAIT: Duration = 60.seconds
    }
}
