package com.rzailabs.receptionmonitor.recorder.session

import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.model.RecordingParams
import com.rzailabs.receptionmonitor.model.TickReadings
import com.rzailabs.receptionmonitor.recorder.clock.RecorderClock
import com.rzailabs.receptionmonitor.recorder.location.LocationSource
import com.rzailabs.receptionmonitor.recorder.readings.DeviceStateSource
import com.rzailabs.receptionmonitor.recorder.readings.NetTestFeed
import com.rzailabs.receptionmonitor.recorder.readings.RadioSampler
import com.rzailabs.receptionmonitor.recorder.store.RideStore
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull

/** The producers a session reads at every tick. */
class TickSources(
    val location: LocationSource,
    val device: DeviceStateSource,
    val radio: RadioSampler = RadioSampler.NONE,
    val netTests: NetTestFeed = NetTestFeed.NONE,
)

/**
 * The tick loop of one recording. Every [RecordingParams.tickS] seconds on the
 * monotonic clock it takes the newest fix and the readings, stores one raw tick, and
 * checks the stop rules. Fixes arrive on another thread and only replace
 * [latestFix]; the loop itself is one coroutine, so ticks are written in order and
 * never overlap.
 *
 * [run] returns the reason the recording ended by itself. A Stop by the rider is a
 * cancellation of [run]; the caller then finishes the recording.
 */
class RecordingSession(
    private val recordingId: String,
    private val startElapsedMs: Long,
    private val startWallMs: Long,
    private val store: RideStore,
    private val clock: RecorderClock,
    private val sources: TickSources,
    private val params: RecordingParams = RecordingParams.DEFAULT,
    private val judge: TrackJudge = UsableFixJudge(params),
    private val stopPolicy: StopPolicy = StopPolicy(params),
    private val radioTimeoutMs: Long = 2_000,
    private val onStatus: (RecorderStatus.Recording) -> Unit = {},
) {
    private val latestFix = AtomicReference<RawFix?>(null)

    private var index = 0

    /** The time stored with the last tick, null before the first one. */
    private var lastTickElapsedMs: Long? = null
    private var freshFixTicks = 0
    private var lastOnTrackFixElapsedMs: Long? = null
    private var hadFix = false

    suspend fun run(): EndReason = coroutineScope {
        val fixJob = launch { sources.location.fixes().collect { latestFix.set(it) } }
        try {
            sources.radio.start()
            sources.netTests.start()
            loop()
        } finally {
            fixJob.cancel()
            // Runs also after a cancel (a Stop), so the stop hooks may suspend. Each is
            // bounded, so a stuck one cannot hold the end of the recording.
            withContext(NonCancellable) {
                withTimeoutOrNull(STOP_HOOK_TIMEOUT_MS) { sources.netTests.close() }
            }
            sources.radio.stop()
        }
    }

    private suspend fun loop(): EndReason {
        val tickMs = params.tickMs
        var slot = 0L
        while (true) {
            val wait = startElapsedMs + slot * tickMs - clock.elapsedMs()
            if (wait > 0) delay(wait)
            // Checked before the tick, so a tick due at 5 hours is never stored.
            if (stopPolicy.reachedMaxDuration(startElapsedMs, clock.elapsedMs())) return EndReason.MAX_DURATION
            // A stalled tick can end just before this slot. Two ticks less than a second
            // apart may get the same whole-second offset, and the server refuses such a
            // ride, so this slot is skipped. A tick's stored time is never before this check.
            val last = lastTickElapsedMs
            if (last != null && clock.elapsedMs() - last < MIN_TICK_GAP_MS) {
                slot++
                continue
            }
            val reason = tick()
            if (reason != null) return reason
            // After a stall (a frozen process, a slow store), skip the missed slots
            // instead of writing a burst of ticks with the same values.
            val elapsed = clock.elapsedMs() - startElapsedMs
            slot = maxOf(slot + 1, (elapsed + tickMs - 1) / tickMs)
        }
    }

    /** Builds, stores and judges one tick. Returns a reason when the recording must end. */
    private suspend fun tick(): EndReason? {
        val radio = withTimeoutOrNull(radioTimeoutMs) { sources.radio.sample() }
        val tests = sources.netTests.takeFinished()
        val device = sources.device.read()
        val nowElapsed = clock.elapsedMs()
        // Asked again on the time that is stored: the readings above can block past 5 hours,
        // and the filter refuses the whole recording for one tick after that.
        if (stopPolicy.reachedMaxDuration(startElapsedMs, nowElapsed)) return EndReason.MAX_DURATION
        val fix = latestFix.get()
        val tick = RawTick(
            index = index,
            elapsedMs = nowElapsed,
            wallMs = clock.wallMs(),
            fix = fix,
            readings = TickReadings(
                radio = radio?.radio,
                network = radio?.network,
                probe = tests.probe,
                throughput = tests.throughput,
                device = device,
            ),
        )
        val fresh = fix != null && nowElapsed - fix.elapsedMs <= params.f1MaxFixAgeS * 1000L
        if (!store.appendTick(recordingId, tick, fresh)) return EndReason.ERROR
        index++
        lastTickElapsedMs = nowElapsed
        if (fresh) freshFixTicks++
        if (fix != null) {
            hadFix = true
            // The fix's own time counts, so an old fix repeated at later ticks does
            // not keep the recording alive.
            if (judge.isOnTrack(fix)) {
                lastOnTrackFixElapsedMs = maxOf(lastOnTrackFixElapsedMs ?: fix.elapsedMs, fix.elapsedMs)
            }
        }
        onStatus(status(nowElapsed, fix, tick.readings))
        return stopPolicy.check(startElapsedMs, nowElapsed, lastOnTrackFixElapsedMs, device)
    }

    private fun status(nowElapsed: Long, fix: RawFix?, readings: TickReadings): RecorderStatus.Recording {
        val ageMs = fix?.let { (nowElapsed - it.elapsedMs).coerceAtLeast(0) }
        val usable = fix != null && ageMs!! <= params.f1MaxFixAgeS * 1000L && judge.isOnTrack(fix)
        return RecorderStatus.Recording(
            recordingId = recordingId,
            startedWallMs = startWallMs,
            runningS = (nowElapsed - startElapsedMs) / 1000,
            tickCount = index,
            freshFixTicks = freshFixTicks,
            lastFix = fix,
            lastFixAgeS = ageMs?.div(1000),
            gps = when {
                usable -> GpsState.FIX
                hadFix -> GpsState.LOST
                else -> GpsState.WAITING
            },
            readings = readings,
        )
    }

    private companion object {
        /** The least time between the stored times of two ticks (ticket 0041). */
        const val MIN_TICK_GAP_MS = 1_000L

        /** How long the end of a recording waits for the active tests to stop. */
        const val STOP_HOOK_TIMEOUT_MS = 3_000L
    }
}
