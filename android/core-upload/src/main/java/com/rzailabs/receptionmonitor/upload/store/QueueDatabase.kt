package com.rzailabs.receptionmonitor.upload.store

import android.content.Context
import androidx.room.ColumnInfo
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.Transaction
import androidx.room.Upsert
import kotlinx.coroutines.flow.Flow

/** One ride of the upload queue. Field meanings as in QueuedRide. */
@Entity(tableName = "queued_rides")
data class QueuedRideEntity(
    @PrimaryKey(autoGenerate = true) @ColumnInfo(name = "queue_order") val order: Long = 0,
    @ColumnInfo(name = "ride_id") val rideId: String,
    @ColumnInfo(name = "ride_secret") val rideSecret: String,
    @ColumnInfo(name = "recording_id") val recordingId: String?,
    @ColumnInfo(name = "leg_index") val legIndex: Int,
    @ColumnInfo(name = "chunk_count") val chunkCount: Int,
    @ColumnInfo(name = "sample_count") val sampleCount: Int,
    val status: String,
    /** Acknowledged seqs, comma separated. */
    val acked: String,
    val answer: String?,
    val reason: String?,
    @ColumnInfo(name = "queued_at") val queuedAt: Long,
    @ColumnInfo(name = "next_at") val nextAt: Long,
    val fails: Int,
    @ColumnInfo(name = "other_5xx") val other5xx: Boolean,
    @ColumnInfo(name = "waiting_update") val waitingUpdate: Boolean,
    val attempted: Boolean,
    @ColumnInfo(name = "delete_pending") val deletePending: Boolean,
    @ColumnInfo(name = "delete_next_at") val deleteNextAt: Long?,
    @ColumnInfo(name = "delete_fails") val deleteFails: Int,
    @ColumnInfo(name = "delete_order") val deleteOrder: Long?,
    @ColumnInfo(name = "release_not_before") val releaseNotBefore: String?,
    @ColumnInfo(name = "from_station") val fromStation: String,
    @ColumnInfo(name = "to_station") val toStation: String,
    @ColumnInfo(name = "started_hour") val startedHour: String,
    @ColumnInfo(name = "duration_s") val durationS: Int,
)

/** A gzip request body. [kind] is chunk, finish or delete; [seq] is -1 for the last two. */
@Entity(tableName = "ride_bodies", primaryKeys = ["queue_order", "kind", "seq"])
data class RideBodyEntity(
    @ColumnInfo(name = "queue_order") val order: Long,
    val kind: String,
    val seq: Int,
    @ColumnInfo(typeAffinity = ColumnInfo.BLOB) val body: ByteArray,
)

@Entity(tableName = "prepared_recordings")
data class PreparedRecordingEntity(@PrimaryKey @ColumnInfo(name = "recording_id") val recordingId: String)

@Entity(tableName = "counters")
data class CounterEntity(@PrimaryKey val name: String, val value: Long)

@Dao
interface QueueDao {
    @Query("SELECT * FROM queued_rides ORDER BY queue_order")
    suspend fun rides(): List<QueuedRideEntity>

    @Query("SELECT * FROM queued_rides ORDER BY queue_order")
    fun observeRides(): Flow<List<QueuedRideEntity>>

    @Query("SELECT * FROM queued_rides WHERE queue_order = :order")
    suspend fun ride(order: Long): QueuedRideEntity?

    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insertRide(ride: QueuedRideEntity): Long

    @Upsert
    suspend fun updateRide(ride: QueuedRideEntity)

    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insertBodies(bodies: List<RideBodyEntity>)

    @Query("SELECT * FROM ride_bodies WHERE queue_order = :order ORDER BY kind, seq")
    suspend fun bodies(order: Long): List<RideBodyEntity>

    @Query("DELETE FROM ride_bodies WHERE queue_order = :order AND kind != 'delete'")
    suspend fun dropUploadBodies(order: Long)

    /** The new state and, for an ended ride, the end of its bodies in one transaction. */
    @Transaction
    suspend fun updateState(ride: QueuedRideEntity, ended: Boolean) {
        check(ride(ride.order) != null) { "unknown ride ${ride.order}" }
        updateRide(ride)
        if (ended) dropUploadBodies(ride.order)
    }

    @Query("SELECT value FROM counters WHERE name = :name")
    suspend fun counter(name: String): Long?

    @Upsert
    suspend fun setCounter(counter: CounterEntity)

    @Transaction
    suspend fun nextCounter(name: String): Long {
        val v = (counter(name) ?: 0L) + 1
        setCounter(CounterEntity(name, v))
        return v
    }

    /** The ride and its bodies in one transaction, so a kill leaves both or neither. */
    @Transaction
    suspend fun insertWithBodies(ride: QueuedRideEntity, chunks: List<ByteArray>, finish: ByteArray?, delete: ByteArray?): Long {
        val order = insertRide(ride)
        val rows = chunks.mapIndexed { seq, b -> RideBodyEntity(order, KIND_CHUNK, seq, b) } +
            listOfNotNull(finish?.let { RideBodyEntity(order, KIND_FINISH, -1, it) }, delete?.let { RideBodyEntity(order, KIND_DELETE, -1, it) })
        if (rows.isNotEmpty()) insertBodies(rows)
        return order
    }

    companion object {
        const val KIND_CHUNK = "chunk"
        const val KIND_FINISH = "finish"
        const val KIND_DELETE = "delete"
    }

    @Query("SELECT recording_id FROM prepared_recordings")
    suspend fun preparedRecordings(): List<String>

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun markPrepared(entity: PreparedRecordingEntity)
}

/**
 * The upload queue's own database. It holds ride secrets and filtered positions, so its
 * file is excluded from Auto Backup and device transfer like the ride store (the app's
 * backup rules exclude the whole database domain; plan section 2).
 */
@Database(
    entities = [QueuedRideEntity::class, RideBodyEntity::class, PreparedRecordingEntity::class, CounterEntity::class],
    version = 1,
    exportSchema = true,
)
abstract class QueueDatabase : RoomDatabase() {
    abstract fun dao(): QueueDao

    companion object {
        const val FILE_NAME = "upload_queue.db"

        fun open(context: Context): QueueDatabase =
            Room.databaseBuilder(context.applicationContext, QueueDatabase::class.java, FILE_NAME).build()
    }
}
