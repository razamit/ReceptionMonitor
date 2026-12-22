package com.rzailabs.receptionmonitor.upload

import com.rzailabs.receptionmonitor.privacy.PhonePrivacy
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import com.rzailabs.receptionmonitor.recorder.store.RideStore
import com.rzailabs.receptionmonitor.upload.chunk.HeaderContext
import com.rzailabs.receptionmonitor.upload.queue.QueuedRide
import com.rzailabs.receptionmonitor.upload.work.UploadCycle
import com.rzailabs.receptionmonitor.upload.work.UploadGate
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first

/**
 * Connects the recorder's rides, the privacy filter and the upload queue.
 *
 * A finished recording that started after the switch went on is run through
 * [PhonePrivacy.keepForUpload] and handed to the queue once. Uploads wait while a
 * recording runs. [schedule] asks WorkManager for a run soon (switch on, delete,
 * recording ended).
 */
class UploadCoordinator(
    private val service: UploadService,
    private val settings: UploadSettings,
    private val rides: RideStore,
    private val privacy: () -> PhonePrivacy?,
    private val recording: () -> Boolean,
    private val consent: () -> Boolean,
    private val appVersionCode: Int,
    private val header: () -> HeaderContext,
    private val schedule: () -> Unit,
) {
    private val manager get() = service.manager

    val cycle = UploadCycle(
        manager = service.manager,
        gate = { UploadGate(uploadsOn = settings.enabled.value, consent = consent(), recording = recording()) },
        noteAppVersion = { settings.onNewVersion(appVersionCode) { service.manager.appUpdate() } },
        prepareFinished = ::prepareFinished,
    )

    val enabled get() = settings.enabled

    fun observe(): Flow<List<QueuedRide>> = service.store.observe()

    fun setEnabled(on: Boolean) {
        settings.setEnabled(on)
        schedule()
    }

    suspend fun deleteUpload(order: Long) {
        manager.delete(order)
        schedule()
    }

    /** The rider deleted a recording from the phone: its rides are deleted everywhere. */
    suspend fun deleteRecording(recordingId: String) {
        manager.deleteRecording(recordingId)
        schedule()
    }

    suspend fun prepareFinished() {
        val since = settings.enabledSinceWallMs() ?: return
        val p = privacy() ?: return
        for (s in rides.recordings().first()) {
            if (!eligible(s, since) || manager.isPrepared(s.id)) continue
            val kept = p.keepForUpload(rides.ticks(s.id), s.startedElapsedMs, s.startedWallMs)
            manager.prepare(s.id, kept, header())
        }
    }

    companion object {
        /** A finished recording with its raw ticks, started after the switch went on. */
        fun eligible(s: RecordingSummary, enabledSinceWallMs: Long): Boolean =
            s.endedWallMs != null && !s.ticksPurged && s.startedWallMs >= enabledSinceWallMs
    }
}
