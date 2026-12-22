package com.rzailabs.receptionmonitor.upload

import android.content.Context
import com.rzailabs.receptionmonitor.upload.chunk.ChunkBuilder
import com.rzailabs.receptionmonitor.upload.net.HttpTransport
import com.rzailabs.receptionmonitor.upload.queue.UploadQueue
import com.rzailabs.receptionmonitor.upload.store.PrefsClockAnchors
import com.rzailabs.receptionmonitor.upload.store.QueueDatabase
import com.rzailabs.receptionmonitor.upload.store.RoomQueueStore

/**
 * The upload pieces for one process: the Room queue, the HTTP transport to the ingest
 * function and the manager. [create] gives null when the build has no ingest address
 * (`receptionmonitor.ingestBase` empty), which the app shows as "upload not available".
 */
class UploadService private constructor(val store: RoomQueueStore, val manager: UploadManager) {

    companion object {
        /** The address compiled into this build, or empty. */
        val ingestBase: String get() = BuildConfig.INGEST_BASE_URL

        fun create(context: Context, base: String = ingestBase): UploadService? {
            if (base.isBlank()) return null
            val params = UploadParams.bundled()
            val store = RoomQueueStore(QueueDatabase.open(context))
            val clock = PrefsClockAnchors.clock(context)
            val queue = UploadQueue(store, HttpTransport(base), clock, params)
            return UploadService(store, UploadManager(queue, store, ChunkBuilder(params), clock))
        }
    }
}
