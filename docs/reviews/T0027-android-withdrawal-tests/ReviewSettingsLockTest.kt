package com.rzailabs.receptionmonitor.upload

import java.io.IOException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * T0027 Android withdrawal review. The retry of a switch off must not undo a newer choice
 * of the rider. The store here waits inside the "off" write, as a slow disk does.
 */
class ReviewSettingsLockTest {
    private class SlowStore : UploadSettingsStore {
        @Volatile var since: Long? = 5
        @Volatile var failOff = true
        val inside = CountDownLatch(1)
        val release = CountDownLatch(1)

        override fun enabledSinceWallMs() = since
        override fun setEnabledSince(wallMs: Long?) {
            if (wallMs == null) {
                if (failOff) throw IOException("disk full")
                inside.countDown()
                check(release.await(20, TimeUnit.SECONDS))
            }
            since = wallMs
        }
        override fun lastVersionCode(): Int? = null
        override fun setLastVersionCode(code: Int) {}
        override fun withdrawalPending() = false
        override fun setWithdrawn() {}
        override fun clearWithdrawal() {}
    }

    @Test
    fun aRetryThatIsStillWritingCannotUndoASwitchOnThatCameAfterIt() {
        val store = SlowStore()
        val settings = UploadSettings(store) { 100 }
        assertThrows(IOException::class.java) { settings.setEnabled(false) }
        assertTrue(settings.switchOffUnsaved)

        store.failOff = false
        val retry = thread { settings.saveSwitchOff() }
        assertTrue(store.inside.await(20, TimeUnit.SECONDS))
        // The rider switches on while the background run is inside its write.
        val on = thread { settings.setEnabled(true) }
        Thread.sleep(500)
        store.release.countDown()
        retry.join(20_000)
        on.join(20_000)

        assertTrue("the rider's last word was on", settings.enabled.value)
        assertEquals("and that is what the store holds", 100L, store.since)
        assertFalse(settings.switchOffUnsaved)
    }
}
