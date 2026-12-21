package com.rzailabs.receptionmonitor.recorder.session

import com.rzailabs.receptionmonitor.model.RecordingParams
import com.rzailabs.receptionmonitor.recorder.clock.RecorderClock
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
) {
    private class Active(val id: String) {
        lateinit var job: Job
        val stopReason = AtomicReference<EndReason?>(null)
        val ending = AtomicBoolean(false)
    }

    private val mutex = Mutex()
    private val active = AtomicReference<Active?>(null)
    private val _status = MutableStateFlow<RecorderStatus>(RecorderStatus.Idle())
    val status: StateFlow<RecorderStatus> = _status.asStateFlow()

    /** Starts a recording, or returns the id of the one already running. */
    suspend fun start(): String = mutex.withLock {
        active.get()?.let { running ->
            if (!running.ending.get()) return running.id
            running.job.join()
        }
        _status.value = RecorderStatus.Starting
        try {
            store.closeInterrupted()
            val id = idFactory()
            val startElapsed = clock.elapsedMs()
            val startWall = clock.wallMs()
            store.createRecording(id, startWall, startElapsed)
            val run = Active(id)
            val session = RecordingSession(
                recordingId = id,
                startElapsedMs = startElapsed,
                startWallMs = startWall,
                store = store,
                clock = clock,
                sources = sourcesFactory(),
                params = params,
                judge = judgeFactory(),
                onStatus = { s -> publishTick(id, s) },
            )
            run.job = scope.launch(start = CoroutineStart.LAZY) { runSession(run, session) }
            active.set(run)
            _status.value = RecorderStatus.Recording(
                recordingId = id, startedWallMs = startWall, runningS = 0, tickCount = 0,
                freshFixTicks = 0, lastFix = null, lastFixAgeS = null, gps = GpsState.WAITING,
            )
            run.job.start()
            id
        } catch (e: Exception) {
            if (e is CancellationException) throw e
            _status.value = RecorderStatus.Idle(EndReason.ERROR)
            throw e
        }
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
                store.finishRecording(run.id, clock.wallMs(), clock.elapsedMs(), reason)
                _status.value = RecorderStatus.Idle(reason)
            }
        }
    }

    /** Closes recordings a dead process left open and purges raw ticks past retention. */
    suspend fun housekeeping() = mutex.withLock {
        store.closeInterrupted(listOfNotNull(active.get()?.id))
        store.purgeTicksBefore(clock.wallMs() - params.rawTickRetentionDays * DAY_MS)
    }

    private suspend fun runSession(run: Active, session: RecordingSession) {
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
                    store.finishRecording(run.id, clock.wallMs(), clock.elapsedMs(), reason)
                } finally {
                    active.compareAndSet(run, null)
                    _status.value = RecorderStatus.Idle(reason)
                }
            }
        }
    }

    private fun publishTick(id: String, status: RecorderStatus.Recording) {
        _status.update { if (it is RecorderStatus.Recording && it.recordingId == id) status else it }
    }

    private companion object {
        const val DAY_MS = 24L * 60 * 60 * 1000
    }
}
