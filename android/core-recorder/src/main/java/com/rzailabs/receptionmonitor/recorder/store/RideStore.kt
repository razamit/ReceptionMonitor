package com.rzailabs.receptionmonitor.recorder.store

import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import kotlinx.coroutines.flow.Flow

/**
 * The local store of recordings and their raw ticks. The recorder writes, the privacy
 * filter (W11) reads [ticks] of a finished recording, the UI observes [recordings].
 */
interface RideStore {
    /** [origin] is what the ride header later says about the recording; see [RecordingOrigin]. */
    suspend fun createRecording(id: String, startedWallMs: Long, startedElapsedMs: Long, origin: RecordingOrigin? = null)

    /**
     * Appends a tick to an open recording. [freshFix] says the tick's fix is at most
     * 5 s old; it feeds the recording's fix count. False when the recording is not open.
     */
    suspend fun appendTick(recordingId: String, tick: RawTick, freshFix: Boolean): Boolean

    /** Ends an open recording. False when it was not open. */
    suspend fun finishRecording(id: String, endedWallMs: Long, endedElapsedMs: Long, reason: EndReason): Boolean

    /**
     * Ends recordings left open by a process that died, except [keepIds] (the one the
     * running recorder owns). Returns how many it closed.
     */
    suspend fun closeInterrupted(keepIds: Collection<String> = emptyList()): Int

    fun recordings(): Flow<List<RecordingSummary>>

    suspend fun recording(id: String): RecordingSummary?

    suspend fun ticks(recordingId: String): List<RawTick>

    /**
     * Deletes raw ticks of finished recordings that started and ended before
     * [cutoffWallMs]. A recording whose end time is before [MIN_PLAUSIBLE_WALL_MS] (the
     * phone's date was wrong, such as 1970 after a battery pull) is kept: its age is
     * unknown. Returns how many recordings it purged.
     */
    suspend fun purgeTicksBefore(cutoffWallMs: Long): Int

    suspend fun deleteRecording(id: String): Boolean

    companion object {
        /** 2026-01-01T00:00:00Z. No ride of this app can be older, so earlier wall times are wrong. */
        const val MIN_PLAUSIBLE_WALL_MS = 1_767_225_600_000L
    }
}

enum class RecordingState(val storedName: String) {
    RECORDING("recording"),
    RECORDED("recorded"),
    ;

    companion object {
        fun fromStored(name: String): RecordingState = entries.first { it.storedName == name }
    }
}

/**
 * What held when the recording started: the consent text the rider had agreed to, the app
 * version and the OS major version. The upload may be prepared later, after an update of
 * any of them, and must still say these.
 */
data class RecordingOrigin(val consentVersion: Int, val appVersion: String, val osVersion: String)

/** A recording without its ticks, for lists. Holds no location. */
data class RecordingSummary(
    val id: String,
    val startedWallMs: Long,
    val endedWallMs: Long?,
    val durationS: Long?,
    val state: RecordingState,
    val endReason: EndReason?,
    val tickCount: Int,
    /** Ticks with a fix at most 5 s old. */
    val fixCount: Int,
    val ticksPurged: Boolean,
    /** Monotonic time of Start; time 0 of the privacy filter's input. */
    val startedElapsedMs: Long = 0,
    /** Null for a recording made before the app stored it. */
    val origin: RecordingOrigin? = null,
)
