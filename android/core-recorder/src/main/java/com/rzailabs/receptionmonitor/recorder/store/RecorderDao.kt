package com.rzailabs.receptionmonitor.recorder.store

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Transaction
import kotlinx.coroutines.flow.Flow

@Dao
interface RecorderDao {

    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insertRecording(recording: RecordingEntity)

    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insertTick(tick: TickEntity)

    @Query(
        """UPDATE recordings SET tick_count = tick_count + 1, fix_count = fix_count + :fixAdd,
           last_tick_elapsed_ms = :elapsedMs, last_tick_wall_ms = :wallMs
           WHERE id = :id AND state = 'recording'""",
    )
    suspend fun countTick(id: String, fixAdd: Int, elapsedMs: Long, wallMs: Long): Int

    /** A tick lands only in an open recording; the count update tells. */
    @Transaction
    suspend fun appendTick(tick: TickEntity, hasFix: Boolean): Boolean {
        if (countTick(tick.recordingId, if (hasFix) 1 else 0, tick.elapsedMs, tick.wallMs) == 0) return false
        insertTick(tick)
        return true
    }

    @Query(
        """UPDATE recordings SET state = 'recorded', end_reason = :reason,
           ended_wall_ms = :endedWallMs, ended_elapsed_ms = :endedElapsedMs
           WHERE id = :id AND state = 'recording'""",
    )
    suspend fun finish(id: String, endedWallMs: Long, endedElapsedMs: Long, reason: String): Int

    /** Closes recordings a dead process left open, ending them at their last tick. */
    @Query(
        """UPDATE recordings SET state = 'recorded', end_reason = :reason,
           ended_wall_ms = COALESCE(last_tick_wall_ms, started_wall_ms),
           ended_elapsed_ms = COALESCE(last_tick_elapsed_ms, started_elapsed_ms)
           WHERE state = 'recording' AND id NOT IN (:keepIds)""",
    )
    suspend fun closeOpen(reason: String, keepIds: List<String>): Int

    @Query("SELECT * FROM recordings ORDER BY started_wall_ms DESC")
    fun observeRecordings(): Flow<List<RecordingEntity>>

    @Query("SELECT * FROM recordings WHERE id = :id")
    suspend fun recording(id: String): RecordingEntity?

    @Query("SELECT * FROM ticks WHERE recording_id = :id ORDER BY idx")
    suspend fun ticks(id: String): List<TickEntity>

    /**
     * Purge rule: finished, started and ended before the cutoff, and an end time no
     * earlier than [floorWallMs], so a ride stamped with a wrong date is never taken
     * for an old one.
     */
    @Query(
        """DELETE FROM ticks WHERE recording_id IN
           (SELECT id FROM recordings WHERE state != 'recording' AND ended_wall_ms IS NOT NULL
            AND ended_wall_ms >= :floorWallMs AND ended_wall_ms < :cutoffWallMs
            AND started_wall_ms < :cutoffWallMs)""",
    )
    suspend fun deleteTicksBefore(cutoffWallMs: Long, floorWallMs: Long): Int

    @Query(
        """UPDATE recordings SET ticks_purged = 1
           WHERE state != 'recording' AND ended_wall_ms IS NOT NULL
           AND ended_wall_ms >= :floorWallMs AND ended_wall_ms < :cutoffWallMs
           AND started_wall_ms < :cutoffWallMs AND ticks_purged = 0""",
    )
    suspend fun markPurgedBefore(cutoffWallMs: Long, floorWallMs: Long): Int

    @Transaction
    suspend fun purgeBefore(cutoffWallMs: Long, floorWallMs: Long): Int {
        deleteTicksBefore(cutoffWallMs, floorWallMs)
        return markPurgedBefore(cutoffWallMs, floorWallMs)
    }

    @Query("DELETE FROM recordings WHERE id = :id")
    suspend fun deleteRecording(id: String): Int
}
