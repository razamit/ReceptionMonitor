package com.rzailabs.receptionmonitor.recorder

import com.rzailabs.receptionmonitor.model.DeviceReading
import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.recorder.clock.RecorderClock
import com.rzailabs.receptionmonitor.recorder.location.LocationSource
import com.rzailabs.receptionmonitor.recorder.readings.DeviceStateSource
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.store.RecordingOrigin
import com.rzailabs.receptionmonitor.recorder.store.RecordingState
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import com.rzailabs.receptionmonitor.recorder.store.RideStore
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.test.TestCoroutineScheduler

/**
 * Clock driven by the test scheduler's virtual time. [freeze] moves it ahead of the
 * scheduler, as when the process is frozen: a running delay then ends that much late.
 */
class FakeClock(
    private val scheduler: TestCoroutineScheduler,
    private val elapsedBase: Long = 1_000_000L,
    private val wallBase: Long = 1_800_000_000_000L,
) : RecorderClock {
    private var frozenMs = 0L

    fun freeze(ms: Long) {
        frozenMs += ms
    }

    override fun elapsedMs(): Long = elapsedBase + scheduler.currentTime + frozenMs
    override fun wallMs(): Long = wallBase + scheduler.currentTime + frozenMs
}

/** Clock the test moves by hand, for runs on real threads. */
class ManualClock(var elapsed: Long = 1_000_000L, var wall: Long = 1_800_000_000_000L) : RecorderClock {
    override fun elapsedMs(): Long = elapsed
    override fun wallMs(): Long = wall
}

class FakeLocationSource : LocationSource {
    val flow = MutableSharedFlow<RawFix>(extraBufferCapacity = 64)
    var collectors = 0
        private set

    override fun fixes(): Flow<RawFix> = kotlinx.coroutines.flow.flow {
        collectors++
        try {
            flow.collect { emit(it) }
        } finally {
            collectors--
        }
    }

    fun emit(fix: RawFix) = check(flow.tryEmit(fix))
}

class FakeDevice(var reading: DeviceReading = DeviceReading(batteryPct = 80, charging = false, screenOn = false)) :
    DeviceStateSource {
    override fun read(): DeviceReading = reading
}

fun fix(clock: RecorderClock, accuracy: Float? = 8f, mock: Boolean = false, ageMs: Long = 0) = RawFix(
    lat = 32.8, lon = 35.0, accuracyM = accuracy, speedMps = 20f,
    elapsedMs = clock.elapsedMs() - ageMs, wallMs = clock.wallMs() - ageMs, isMock = mock,
)

/**
 * In-memory store that records the order of calls and flags any write that breaks the
 * rules: a tick after the end, a tick out of order, a second end.
 */
class FakeRideStore(private val appendDelayMs: Long = 0, private val createDelayMs: Long = 0) : RideStore {
    data class Rec(
        val id: String,
        val startedWallMs: Long,
        val startedElapsedMs: Long,
        var state: RecordingState = RecordingState.RECORDING,
        var endReason: EndReason? = null,
        var endedElapsedMs: Long? = null,
        val ticks: MutableList<RawTick> = mutableListOf(),
        var fresh: Int = 0,
        val origin: RecordingOrigin? = null,
    )

    val recs = LinkedHashMap<String, Rec>()
    val violations = mutableListOf<String>()

    /** When set, finishRecording throws it (a full disk, a Room error). */
    @Volatile var finishError: Exception? = null

    /** Every cutoff purgeTicksBefore was called with. */
    val purgeCutoffs: MutableList<Long> = java.util.Collections.synchronizedList(mutableListOf())
    private val flow = MutableStateFlow<List<RecordingSummary>>(emptyList())

    @Synchronized private fun emitList() {
        flow.value = recs.values.map {
            RecordingSummary(it.id, it.startedWallMs, null, null, it.state, it.endReason, it.ticks.size, it.fresh, false)
        }
    }

    override suspend fun createRecording(id: String, startedWallMs: Long, startedElapsedMs: Long, origin: RecordingOrigin?) {
        if (createDelayMs > 0) delay(createDelayMs)
        synchronized(this) {
            if (recs.containsKey(id)) violations += "duplicate id $id"
            recs[id] = Rec(id, startedWallMs, startedElapsedMs, origin = origin)
        }
        emitList()
    }

    override suspend fun appendTick(recordingId: String, tick: RawTick, freshFix: Boolean): Boolean {
        if (appendDelayMs > 0) delay(appendDelayMs)
        synchronized(this) {
            val rec = recs[recordingId] ?: return false.also { violations += "tick for unknown $recordingId" }
            if (rec.state != RecordingState.RECORDING) return false.also { violations += "tick after end in $recordingId" }
            if (tick.index != rec.ticks.size) violations += "tick ${tick.index} out of order in $recordingId"
            rec.ticks += tick
            if (freshFix) rec.fresh++
        }
        emitList()
        return true
    }

    override suspend fun finishRecording(id: String, endedWallMs: Long, endedElapsedMs: Long, reason: EndReason): Boolean {
        finishError?.let { throw it }
        synchronized(this) {
            val rec = recs[id] ?: return false
            if (rec.state != RecordingState.RECORDING) return false.also { violations += "second end of $id" }
            rec.state = RecordingState.RECORDED
            rec.endReason = reason
            rec.endedElapsedMs = endedElapsedMs
        }
        emitList()
        return true
    }

    override suspend fun closeInterrupted(keepIds: Collection<String>): Int = synchronized(this) {
        var n = 0
        for (rec in recs.values) {
            if (rec.state == RecordingState.RECORDING && rec.id !in keepIds) {
                rec.state = RecordingState.RECORDED
                rec.endReason = EndReason.INTERRUPTED
                n++
            }
        }
        n
    }

    override fun recordings(): Flow<List<RecordingSummary>> = flow.map { it }
    override suspend fun recording(id: String): RecordingSummary? = flow.value.firstOrNull { it.id == id }
    override suspend fun ticks(recordingId: String): List<RawTick> = synchronized(this) { recs[recordingId]!!.ticks.toList() }
    override suspend fun purgeTicksBefore(cutoffWallMs: Long): Int {
        purgeCutoffs += cutoffWallMs
        return 0
    }
    override suspend fun deleteRecording(id: String): Boolean = synchronized(this) { recs.remove(id) != null }
}
