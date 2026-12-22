package com.rzailabs.receptionmonitor.upload.queue

/**
 * Where the queue keeps its rides. Every write is durable when the call returns, so an
 * app kill after it loses nothing (the model's "persisted before the next request").
 */
interface QueueStore {
    /** All rides in queue order. */
    suspend fun rides(): List<QueuedRide>
    suspend fun ride(order: Long): QueuedRide?
    /** Adds a ride with its bodies and returns its [QueuedRide.order]. */
    suspend fun insert(ride: QueuedRide, bodies: RideBodies?): Long
    /**
     * Stores the state of a ride. When its status is final, its chunk and finish bodies go
     * in the same write, so no kill or full disk leaves positions of an ended ride behind;
     * the delete body stays for a later delete.
     */
    suspend fun update(ride: QueuedRide)
    suspend fun bodies(order: Long): RideBodies?
    /** Next value for [QueuedRide.deleteOrder]. */
    suspend fun nextDeleteOrder(): Long
    /** Recordings already turned into queue entries (or refused), so they are prepared once. */
    suspend fun preparedRecordings(): Set<String>
    suspend fun markPrepared(recordingId: String)
}

/** For tests: survives a new queue object, as a database survives an app kill. */
class InMemoryQueueStore : QueueStore {
    private val rides = sortedMapOf<Long, QueuedRide>()
    private val bodies = mutableMapOf<Long, RideBodies>()
    private val prepared = mutableSetOf<String>()
    private var nextOrder = 1L
    private var nextDelete = 1L
    private val lock = Any()

    override suspend fun rides() = synchronized(lock) { rides.values.toList() }
    override suspend fun ride(order: Long) = synchronized(lock) { rides[order] }
    override suspend fun insert(ride: QueuedRide, bodies: RideBodies?): Long = synchronized(lock) {
        val order = nextOrder++
        rides[order] = ride.copy(order = order)
        bodies?.let { this.bodies[order] = it }
        order
    }
    override suspend fun update(ride: QueuedRide) {
        synchronized(lock) {
            check(rides.containsKey(ride.order)) { "unknown ride ${ride.order}" }
            rides[ride.order] = ride
            if (ride.status.final) bodies[ride.order]?.let { bodies[ride.order] = RideBodies(emptyList(), ByteArray(0), it.delete) }
        }
    }
    override suspend fun bodies(order: Long) = synchronized(lock) { bodies[order] }
    override suspend fun nextDeleteOrder() = synchronized(lock) { nextDelete++ }
    override suspend fun preparedRecordings() = synchronized(lock) { prepared.toSet() }
    override suspend fun markPrepared(recordingId: String) { synchronized(lock) { prepared += recordingId } }
}
