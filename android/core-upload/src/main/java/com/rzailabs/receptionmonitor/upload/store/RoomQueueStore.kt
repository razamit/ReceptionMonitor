package com.rzailabs.receptionmonitor.upload.store

import com.rzailabs.receptionmonitor.upload.queue.QueueStore
import com.rzailabs.receptionmonitor.upload.queue.QueuedRide
import com.rzailabs.receptionmonitor.upload.queue.RideBodies
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

/** [QueueStore] on [QueueDatabase]. Each call is one Room transaction, durable on return. */
class RoomQueueStore(private val db: QueueDatabase) : QueueStore {
    private val dao = db.dao()

    override suspend fun rides(): List<QueuedRide> = dao.rides().map { it.toModel() }

    /** For My rides. */
    fun observe(): Flow<List<QueuedRide>> = dao.observeRides().map { list -> list.map { it.toModel() } }

    override suspend fun ride(order: Long): QueuedRide? = dao.ride(order)?.toModel()

    override suspend fun insert(ride: QueuedRide, bodies: RideBodies?): Long =
        dao.insertWithBodies(ride.toEntity().copy(order = 0), bodies?.chunks.orEmpty(), bodies?.finish, bodies?.delete)

    override suspend fun update(ride: QueuedRide) {
        check(dao.ride(ride.order) != null) { "unknown ride ${ride.order}" }
        dao.updateRide(ride.toEntity())
    }

    override suspend fun bodies(order: Long): RideBodies? {
        val rows = dao.bodies(order)
        if (rows.isEmpty()) return null
        val delete = rows.firstOrNull { it.kind == QueueDao.KIND_DELETE }?.body ?: return null
        return RideBodies(
            chunks = rows.filter { it.kind == QueueDao.KIND_CHUNK }.sortedBy { it.seq }.map { it.body },
            finish = rows.firstOrNull { it.kind == QueueDao.KIND_FINISH }?.body ?: ByteArray(0),
            delete = delete,
        )
    }

    override suspend fun dropUploadBodies(order: Long) = dao.dropUploadBodies(order)

    override suspend fun nextDeleteOrder(): Long = dao.nextCounter("delete_order")

    override suspend fun preparedRecordings(): Set<String> = dao.preparedRecordings().toSet()

    override suspend fun markPrepared(recordingId: String) = dao.markPrepared(PreparedRecordingEntity(recordingId))

    fun close() = db.close()

    private fun QueuedRideEntity.toModel() = QueuedRide(
        order = order, rideId = rideId, rideSecret = rideSecret, recordingId = recordingId, legIndex = legIndex,
        chunkCount = chunkCount, sampleCount = sampleCount, status = RideStatus.entries.first { it.wire == status },
        acked = if (acked.isEmpty()) emptySet() else acked.split(',').map { it.toInt() }.toSet(),
        answer = answer, reason = reason, queuedAt = queuedAt, nextAt = nextAt, fails = fails, other5xx = other5xx,
        waitingUpdate = waitingUpdate, attempted = attempted, deletePending = deletePending,
        deleteNextAt = deleteNextAt, deleteFails = deleteFails, deleteOrder = deleteOrder,
        releaseNotBefore = releaseNotBefore, fromStation = fromStation, toStation = toStation,
        startedHour = startedHour, durationS = durationS,
    )

    private fun QueuedRide.toEntity() = QueuedRideEntity(
        order = order, rideId = rideId, rideSecret = rideSecret, recordingId = recordingId, legIndex = legIndex,
        chunkCount = chunkCount, sampleCount = sampleCount, status = status.wire,
        acked = acked.sorted().joinToString(","), answer = answer, reason = reason, queuedAt = queuedAt,
        nextAt = nextAt, fails = fails, other5xx = other5xx, waitingUpdate = waitingUpdate, attempted = attempted,
        deletePending = deletePending, deleteNextAt = deleteNextAt, deleteFails = deleteFails,
        deleteOrder = deleteOrder, releaseNotBefore = releaseNotBefore, fromStation = fromStation,
        toStation = toStation, startedHour = startedHour, durationS = durationS,
    )
}
