package com.rzailabs.receptionmonitor.upload

import com.rzailabs.receptionmonitor.privacy.PhonePrivacy
import com.rzailabs.receptionmonitor.recorder.store.RecordingOrigin
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import com.rzailabs.receptionmonitor.recorder.store.RideStore
import com.rzailabs.receptionmonitor.upload.chunk.HeaderContext
import com.rzailabs.receptionmonitor.upload.queue.QueuedRide
import com.rzailabs.receptionmonitor.upload.work.UploadCycle
import com.rzailabs.receptionmonitor.upload.work.UploadGate
import java.io.IOException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

/**
 * Connects the recorder's rides, the privacy filter and the upload queue.
 *
 * A finished recording that started after the switch went on is run through
 * [PhonePrivacy.keepForUpload] and handed to the queue once. Uploads wait while a
 * recording runs. [schedule] asks WorkManager for a run soon (switch on, delete,
 * recording ended).
 *
 * A delete or a withdrawal runs to its end once started, also when the screen that asked
 * for it goes away.
 *
 * What a full disk did not take is tried again in two ways: [UnsavedRetry] in [scope], and
 * the background run, which outlives the process but needs a network.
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
    /** Lives as long as the process, and is not the main thread. */
    scope: CoroutineScope,
    private val schedule: () -> Unit,
) {
    private val manager get() = service.manager
    private val withdrawLock = Mutex()

    val cycle = UploadCycle(
        manager = service.manager,
        gate = {
            UploadGate(
                uploadsOn = settings.enabled.value && !settings.withdrawalPending,
                consent = consent(),
                recording = recording(),
            )
        },
        noteAppVersion = { settings.onNewVersion(appVersionCode) { service.manager.appUpdate() } },
        finishWithdrawal = ::finishSwitchingOff,
        prepareFinished = ::prepareFinished,
    )

    private val retry = UnsavedRetry(
        scope = scope,
        unsaved = { settings.switchOffUnsaved || settings.withdrawalPending },
        save = {
            finishSwitchingOff()
            // For the owed deletes: a full disk may not have taken the job asked for then.
            schedule()
        },
    )

    /** The app comes to the foreground or leaves it: a good moment to save what is not saved. */
    fun retryUnsaved() = retry.ask()

    val enabled get() = settings.enabled

    /** The rider switched uploads off and it is not on the disk. It is tried again, see the class. */
    val switchOffUnsaved: Boolean get() = settings.switchOffUnsaved

    fun observe(): Flow<List<QueuedRide>> = service.store.observe()

    /** Throws IOException when it is not on the disk; uploads are then off in this process. */
    fun setEnabled(on: Boolean) {
        try {
            settings.setEnabled(on)
        } finally {
            retry.ask()
            schedule()
        }
    }

    /**
     * The rider withdraws consent (decision 28), first half: uploads are off when this
     * returns, also after an app kill. When it throws they are off in this process only.
     * [finishWithdrawal] drops the rides.
     */
    fun markWithdrawn() = settings.markWithdrawn()

    /** Second half. The background run does it when this was cut off or failed. */
    suspend fun finishWithdrawal() = withContext(NonCancellable) {
        try {
            finishSwitchingOff()
        } finally {
            // Sends the owed deletes, and both try again when the step above failed.
            retry.ask()
            schedule()
        }
    }

    /** What a full disk left undone when the rider switched uploads off or withdrew consent. */
    private suspend fun finishSwitchingOff() {
        val unsaved = try {
            settings.saveSwitchOff()
            null
        } catch (e: IOException) {
            e
        }
        // Not held back by the switch: the rides of a withdrawal are dropped either way.
        dropWithdrawnRides()
        unsaved?.let { throw it }
    }

    private suspend fun dropWithdrawnRides() = withdrawLock.withLock {
        if (!settings.withdrawalPending) return@withLock
        manager.withdraw(rides.recordings().first().map { it.id })
        settings.withdrawalFinished()
    }

    suspend fun deleteUpload(order: Long) = withContext(NonCancellable) {
        manager.delete(order)
        schedule()
    }

    /** The rider deleted a recording from the phone: its rides are deleted everywhere. */
    suspend fun deleteRecording(recordingId: String) = withContext(NonCancellable) {
        manager.deleteRecording(recordingId)
        schedule()
    }

    suspend fun prepareFinished() {
        val since = settings.enabledSinceWallMs() ?: return
        val p = privacy() ?: return
        for (s in rides.recordings().first()) {
            if (!eligible(s, since) || manager.isPrepared(s.id)) continue
            val kept = p.keepForUpload(rides.ticks(s.id), s.startedElapsedMs, s.startedWallMs)
            manager.prepare(s.id, kept, headerFor(header(), s.origin))
        }
    }

    companion object {
        /** A finished recording with its raw ticks, started after the switch went on. */
        fun eligible(s: RecordingSummary, enabledSinceWallMs: Long): Boolean =
            s.endedWallMs != null && !s.ticksPurged && s.startedWallMs >= enabledSinceWallMs

        /**
         * The header of a recording says the consent text, app and OS version it was made
         * under, not those of now. A recording from before they were stored gets today's.
         */
        fun headerFor(now: HeaderContext, origin: RecordingOrigin?): HeaderContext = if (origin == null) now else {
            now.copy(consentVersion = origin.consentVersion, appVersion = origin.appVersion, osVersion = origin.osVersion)
        }
    }
}
