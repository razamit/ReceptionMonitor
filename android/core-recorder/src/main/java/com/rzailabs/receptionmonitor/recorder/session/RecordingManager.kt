package com.rzailabs.receptionmonitor.recorder.session

import com.rzailabs.receptionmonitor.model.RecordingParams
import com.rzailabs.receptionmonitor.recorder.clock.RecorderClock
import com.rzailabs.receptionmonitor.recorder.store.RecordingOrigin
import com.rzailabs.receptionmonitor.recorder.store.RideStore
import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

/**
 * Owns the one recording that may run at a time. Lives as long as the process; the
 * foreground service calls [start] and [stop] and follows [status].
 *
 * Concurrency rules:
 * - [start] and [stop] are serialised by [mutex].
 * - The session job never takes [mutex]. Whatever ends the session (its own stop
 *   rule, a Stop, an error), the job's finally block writes the end to the store, and
 *   only then sets [status] to Idle and clears [active]. So [stop] can hold the
 *   mutex while it joins the job without a deadlock, and after [stop] returns the
 *   recording is closed in the store. A job cancelled before its body started is
 *   closed by [stop] itself.
 * - Status updates from the tick loop only replace a Recording status of the same
 *   recording, so a late tick cannot overwrite Stopping or Idle.
 */
class RecordingManager(
    private val store: RideStore,
    private val clock: RecorderClock,
    private val scope: CoroutineScope,
    private val sourcesFactory: () -> TickSources,
    private val params: RecordingParams = RecordingParams.DEFAULT,
    private val judgeFactory: () -> TrackJudge = { UsableFixJudge(params) },
    private val idFactory: () -> String = { UUID.randomUUID().toString() },
    /** Store failures while closing or purging; they never end the process. */
    private val onError: (Throwable) -> Unit = {},
    /** Read at every start and stored with the recording. */
    private val origin: () -> RecordingOrigin? = { null },
) {
    private class Active(val id: String, val sources: TickSources) {
        lateinit var job: Job
        val stopReason = AtomicReference<EndReason?>(null)
        val ending = AtomicBoolean(false)
    }

    private val mutex = Mutex()
    private val active = AtomicReference<Active?>(null)
    private val _status = MutableStateFlow<RecorderStatus>(RecorderStatus.Idle())
    val status: StateFlow<RecorderStatus> = _status.asStateFlow()

    /**
     * Starts a recording, or returns the id of the one already running.
     *
     * Once past the wait for a recording that is ending, the start runs to its end even
     * when the caller is cancelled (the service destroyed while the store is slow), so
     * the status never stays at Starting. A recording started that way is stopped by
     * whoever cancelled the caller (the service's onDestroy).
     */
    suspend fun start(): String = mutex.withLock {
        active.get()?.let { running ->
            if (!running.ending.get()) return running.id
            running.job.join()
        }
        withContext(NonCancellable) { startLocked() }
    }

    private suspend fun startLocked(): String {
        _status.value = RecorderStatus.Starting
        try {
            store.closeInterrupted()
            val id = idFactory()
            val startElapsed = clock.elapsedMs()
            val startWall = clock.wallMs()
            store.createRecording(id, startWall, startElapsed, origin())
            val sources = sourcesFactory()
            val run = Active(id, sources)
            val session = RecordingSession(
                recordingId = id,
                startElapsedMs = startElapsed,
                startWallMs = startWall,
                store = store,
                clock = clock,
                sources = sources,
                params = params,
                judge = judgeFactory(),
                onStatus = { s -> publishTick(id, s) },
            )
            run.job = scope.launch(start = CoroutineStart.LAZY) { runSession(run, session, startWall, startElapsed) }
            active.set(run)
            _status.value = RecorderStatus.Recording(
                recordingId = id, startedWallMs = startWall, runningS = 0, tickCount = 0,
                freshFixTicks = 0, lastFix = null, lastFixAgeS = null, gps = GpsState.WAITING,
            )
            run.job.start()
            return id
        } catch (e: Exception) {
            _status.value = RecorderStatus.Idle(EndReason.ERROR)
            throw e
        }
    }

    /**
     * Records that the service could not start a recording at all (no permission, the
     * platform refused the foreground start). Only an Idle status changes.
     */
    fun startRefused() {
        _status.update { if (it is RecorderStatus.Idle) RecorderStatus.Idle(EndReason.ERROR) else it }
    }

    /** Stops the running recording, if any, and returns once it is closed in the store. */
    suspend fun stop(reason: EndReason = EndReason.USER) = mutex.withLock {
        val run = active.get() ?: return@withLock
        run.stopReason.compareAndSet(null, reason)
        _status.update { if (it is RecorderStatus.Recording && it.recordingId == run.id) RecorderStatus.Stopping else it }
        run.job.cancel()
        run.job.join()
        // A job cancelled before its body ever ran has no finally block to close the
        // recording. The body clears [active] when it ran, so this branch only runs
        // for that case, and only after the job is complete.
        if (active.compareAndSet(run, null)) {
            withContext(NonCancellable) {
                guarded { run.sources.netTests.close() }
                guarded { store.finishRecording(run.id, clock.wallMs(), clock.elapsedMs(), reason) }
                _status.value = RecorderStatus.Idle(reason)
            }
        }
    }

    /** Closes recordings a dead process left open and purges raw ticks past retention. */
    suspend fun housekeeping() = mutex.withLock {
        store.closeInterrupted(listOfNotNull(active.get()?.id))
        purgeRawTicks(wallClockTrusted = true)
    }

    /**
     * Deletes raw ticks past retention (plan section 2: 7 days). Skipped when the phone's
     * date is before [RideStore.MIN_PLAUSIBLE_WALL_MS] or [wallClockTrusted] is false; the
     * store also keeps rides whose own times are implausible.
     */
    private suspend fun purgeRawTicks(wallClockTrusted: Boolean) {
        val now = clock.wallMs()
        if (!wallClockTrusted || now < RideStore.MIN_PLAUSIBLE_WALL_MS) return
        store.purgeTicksBefore(now - params.rawTickRetentionDays * DAY_MS)
    }

    private suspend fun runSession(run: Active, session: RecordingSession, startWall: Long, startElapsed: Long) {
        var reason = EndReason.ERROR
        try {
            reason = session.run()
        } catch (e: CancellationException) {
            reason = run.stopReason.get() ?: EndReason.USER
        } catch (e: Exception) {
            reason = EndReason.ERROR
        } finally {
            run.ending.set(true)
            withContext(NonCancellable) {
                try {
                    // A failure here leaves the row open; the next start closes it as
                    // interrupted. It must not end the process.
                    guarded { store.finishRecording(run.id, clock.wallMs(), clock.elapsedMs(), reason) }
                    // The wall clock is trusted for the purge only when it moved with
                    // the monotonic clock during the ride.
                    val drift = (clock.wallMs() - startWall) - (clock.elapsedMs() - startElapsed)
                    guarded { purgeRawTicks(wallClockTrusted = kotlin.math.abs(drift) <= MAX_WALL_DRIFT_MS) }
                } finally {
                    active.compareAndSet(run, null)
                    _status.value = RecorderStatus.Idle(reason)
                }
            }
        }
    }

    private inline fun guarded(block: () -> Unit) {
        try {
            block()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            try {
                onError(e)
            } catch (ignored: Exception) {
                // A failing logger must not end the process either.
            }
        }
    }

    private fun publishTick(id: String, status: RecorderStatus.Recording) {
        _status.update { if (it is RecorderStatus.Recording && it.recordingId == id) status else it }
    }

    private companion object {
        const val DAY_MS = 24L * 60 * 60 * 1000

        /** Wall and monotonic time may part by this much in one ride before the purge is skipped. */
        const val MAX_WALL_DRIFT_MS = 60L * 60 * 1000
    }
}
