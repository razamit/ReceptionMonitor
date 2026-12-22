package com.rzailabs.receptionmonitor.upload.store

import android.content.Context
import android.os.SystemClock
import android.provider.Settings
import com.rzailabs.receptionmonitor.upload.queue.ClockAnchor
import com.rzailabs.receptionmonitor.upload.queue.ClockAnchorStore
import com.rzailabs.receptionmonitor.upload.queue.MonotonicQueueClock

/** Keeps the queue clock's anchor in a private preferences file. */
class PrefsClockAnchors(context: Context) : ClockAnchorStore {
    private val prefs = context.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    override fun load(): ClockAnchor? {
        if (!prefs.contains(K_QUEUE)) return null
        return ClockAnchor(
            queueMs = prefs.getLong(K_QUEUE, 0),
            elapsedMs = prefs.getLong(K_ELAPSED, 0),
            wallMs = prefs.getLong(K_WALL, 0),
            boot = if (prefs.contains(K_BOOT)) prefs.getInt(K_BOOT, 0) else null,
        )
    }

    override fun save(anchor: ClockAnchor) {
        // commit, not apply: the anchor must hold before the request it times goes out.
        prefs.edit().apply {
            putLong(K_QUEUE, anchor.queueMs)
            putLong(K_ELAPSED, anchor.elapsedMs)
            putLong(K_WALL, anchor.wallMs)
            if (anchor.boot != null) putInt(K_BOOT, anchor.boot) else remove(K_BOOT)
        }.commit()
    }

    companion object {
        private const val FILE = "upload_clock"
        private const val K_QUEUE = "queue_ms"
        private const val K_ELAPSED = "elapsed_ms"
        private const val K_WALL = "wall_ms"
        private const val K_BOOT = "boot"

        /** The queue clock on elapsedRealtime, the wall clock and the boot count. */
        fun clock(context: Context): MonotonicQueueClock {
            val resolver = context.applicationContext.contentResolver
            return MonotonicQueueClock(
                anchors = PrefsClockAnchors(context),
                elapsedMs = SystemClock::elapsedRealtime,
                wallMs = System::currentTimeMillis,
                bootCount = {
                    try {
                        Settings.Global.getInt(resolver, Settings.Global.BOOT_COUNT)
                    } catch (e: Settings.SettingNotFoundException) {
                        null
                    }
                },
            )
        }
    }
}
