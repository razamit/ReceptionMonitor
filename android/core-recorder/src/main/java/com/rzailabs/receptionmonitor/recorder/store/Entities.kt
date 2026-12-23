package com.rzailabs.receptionmonitor.recorder.store

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.PrimaryKey

/**
 * One recording: from Start to its end. Holds no location; the raw ticks do.
 * The privacy filter (W11) and the upload queue (W12) add their own tables for the
 * rides cut from a recording.
 */
@Entity(tableName = "recordings", indices = [Index("started_wall_ms")])
data class RecordingEntity(
    @PrimaryKey val id: String,
    @ColumnInfo(name = "started_wall_ms") val startedWallMs: Long,
    @ColumnInfo(name = "started_elapsed_ms") val startedElapsedMs: Long,
    @ColumnInfo(name = "ended_wall_ms") val endedWallMs: Long? = null,
    @ColumnInfo(name = "ended_elapsed_ms") val endedElapsedMs: Long? = null,
    /** [RecordingState.storedName]. */
    @ColumnInfo(name = "state") val state: String,
    /** EndReason.storedName, null while recording. */
    @ColumnInfo(name = "end_reason") val endReason: String? = null,
    @ColumnInfo(name = "tick_count") val tickCount: Int = 0,
    @ColumnInfo(name = "fix_count") val fixCount: Int = 0,
    /** Elapsed time of the last stored tick, so an interrupted recording gets an end. */
    @ColumnInfo(name = "last_tick_elapsed_ms") val lastTickElapsedMs: Long? = null,
    @ColumnInfo(name = "last_tick_wall_ms") val lastTickWallMs: Long? = null,
    /** True once the raw ticks were purged (plan section 2, 7 days). */
    @ColumnInfo(name = "ticks_purged") val ticksPurged: Boolean = false,
    /** [RecordingOrigin], since version 2. Null in a recording an older version made. */
    @ColumnInfo(name = "consent_version") val consentVersion: Int? = null,
    @ColumnInfo(name = "app_version") val appVersion: String? = null,
    @ColumnInfo(name = "os_version") val osVersion: String? = null,
)

/** One raw tick. Location columns are null when the tick had no fix. */
@Entity(
    tableName = "ticks",
    primaryKeys = ["recording_id", "idx"],
    foreignKeys = [
        ForeignKey(
            entity = RecordingEntity::class,
            parentColumns = ["id"],
            childColumns = ["recording_id"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
)
data class TickEntity(
    @ColumnInfo(name = "recording_id") val recordingId: String,
    @ColumnInfo(name = "idx") val idx: Int,
    @ColumnInfo(name = "elapsed_ms") val elapsedMs: Long,
    @ColumnInfo(name = "wall_ms") val wallMs: Long,
    @ColumnInfo(name = "lat") val lat: Double? = null,
    @ColumnInfo(name = "lon") val lon: Double? = null,
    @ColumnInfo(name = "accuracy_m") val accuracyM: Float? = null,
    @ColumnInfo(name = "speed_mps") val speedMps: Float? = null,
    @ColumnInfo(name = "bearing_deg") val bearingDeg: Float? = null,
    @ColumnInfo(name = "altitude_m") val altitudeM: Double? = null,
    @ColumnInfo(name = "fix_elapsed_ms") val fixElapsedMs: Long? = null,
    @ColumnInfo(name = "fix_wall_ms") val fixWallMs: Long? = null,
    @ColumnInfo(name = "fix_mock") val fixMock: Boolean? = null,
    /** TickReadings as JSON, so W10 and W13 can add values without a migration. */
    @ColumnInfo(name = "readings_json") val readingsJson: String,
)
