package com.rzailabs.receptionmonitor.recorder.store

import android.content.Context
import com.rzailabs.receptionmonitor.model.ModelJson
import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.model.TickReadings
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

class RoomRideStore(private val dao: RecorderDao) : RideStore {

    companion object {
        /** The app's store, in the database file [RecorderDatabase.FILE_NAME]. */
        fun open(context: Context): RideStore = RoomRideStore(RecorderDatabase.open(context).dao())
    }

    override suspend fun createRecording(
        id: String,
        startedWallMs: Long,
        startedElapsedMs: Long,
        origin: RecordingOrigin?,
    ) {
        dao.insertRecording(
            RecordingEntity(
                id = id,
                startedWallMs = startedWallMs,
                startedElapsedMs = startedElapsedMs,
                state = RecordingState.RECORDING.storedName,
                consentVersion = origin?.consentVersion,
                appVersion = origin?.appVersion,
                osVersion = origin?.osVersion,
            ),
        )
    }

    override suspend fun appendTick(recordingId: String, tick: RawTick, freshFix: Boolean): Boolean =
        dao.appendTick(tick.toEntity(recordingId), hasFix = freshFix)

    override suspend fun finishRecording(
        id: String,
        endedWallMs: Long,
        endedElapsedMs: Long,
        reason: EndReason,
    ): Boolean = dao.finish(id, endedWallMs, endedElapsedMs, reason.storedName) > 0

    override suspend fun closeInterrupted(keepIds: Collection<String>): Int =
        dao.closeOpen(EndReason.INTERRUPTED.storedName, keepIds.toList())

    override fun recordings(): Flow<List<RecordingSummary>> =
        dao.observeRecordings().map { list -> list.map { it.toSummary() } }

    override suspend fun recording(id: String): RecordingSummary? = dao.recording(id)?.toSummary()

    override suspend fun ticks(recordingId: String): List<RawTick> = dao.ticks(recordingId).map { it.toRawTick() }

    override suspend fun purgeTicksBefore(cutoffWallMs: Long): Int = dao.purgeBefore(cutoffWallMs, RideStore.MIN_PLAUSIBLE_WALL_MS)

    override suspend fun deleteRecording(id: String): Boolean = dao.deleteRecording(id) > 0
}

internal fun RawTick.toEntity(recordingId: String) = TickEntity(
    recordingId = recordingId,
    idx = index,
    elapsedMs = elapsedMs,
    wallMs = wallMs,
    lat = fix?.lat,
    lon = fix?.lon,
    accuracyM = fix?.accuracyM,
    speedMps = fix?.speedMps,
    bearingDeg = fix?.bearingDeg,
    altitudeM = fix?.altitudeM,
    fixElapsedMs = fix?.elapsedMs,
    fixWallMs = fix?.wallMs,
    fixMock = fix?.isMock,
    readingsJson = ModelJson.encodeToString(TickReadings.serializer(), readings),
)

internal fun TickEntity.toRawTick(): RawTick {
    val fix = if (lat != null && lon != null && fixElapsedMs != null && fixWallMs != null) {
        RawFix(
            lat = lat, lon = lon, accuracyM = accuracyM, speedMps = speedMps, bearingDeg = bearingDeg,
            altitudeM = altitudeM, elapsedMs = fixElapsedMs, wallMs = fixWallMs, isMock = fixMock == true,
        )
    } else {
        null
    }
    return RawTick(
        index = idx,
        elapsedMs = elapsedMs,
        wallMs = wallMs,
        fix = fix,
        readings = ModelJson.decodeFromString(TickReadings.serializer(), readingsJson),
    )
}

internal fun RecordingEntity.toSummary() = RecordingSummary(
    id = id,
    startedWallMs = startedWallMs,
    endedWallMs = endedWallMs,
    durationS = endedElapsedMs?.let { (it - startedElapsedMs) / 1000 },
    state = RecordingState.fromStored(state),
    endReason = EndReason.fromStored(endReason),
    tickCount = tickCount,
    fixCount = fixCount,
    ticksPurged = ticksPurged,
    startedElapsedMs = startedElapsedMs,
    origin = if (consentVersion != null && appVersion != null && osVersion != null) {
        RecordingOrigin(consentVersion, appVersion, osVersion)
    } else {
        null
    },
)
