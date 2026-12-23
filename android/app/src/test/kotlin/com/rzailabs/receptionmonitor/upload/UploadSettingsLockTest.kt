package com.rzailabs.receptionmonitor.upload

import androidx.test.core.app.ApplicationProvider
import java.io.IOException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/**
 * The two locks of the upload settings, each with a second thread that comes in the middle
 * of a write. From the T0027 Android withdrawal review, finding 4.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = RecheckApp::class)
class UploadSettingsLockTest {
    private val app = ApplicationProvider.getApplicationContext<RecheckApp>()
    private val disk = PhoneDisk(app)

    @After fun endDisk() = disk.end()

    /** Until [other] is done, or stands still for a while because a lock holds it. */
    private fun letRun(other: Thread) = other.join(500)

    /** Waits inside the "off" write, as a slow disk does. */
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

    /** The lock of [UploadSettings]: the retry must not undo a newer choice of the rider. */
    @Test
    fun aRetryThatIsStillWritingCannotUndoASwitchOnThatCameAfterIt() {
        val store = SlowStore()
        val settings = UploadSettings(store) { 100 }
        assertThrows(IOException::class.java) { settings.setEnabled(false) }
        assertTrue(settings.switchOffUnsaved)

        store.failOff = false
        val retry = thread { settings.saveSwitchOff() }
        assertTrue(store.inside.await(20, TimeUnit.SECONDS))
        val on = thread { settings.setEnabled(true) }
        letRun(on)
        store.release.countDown()
        retry.join(20_000)
        on.join(20_000)

        assertTrue("the rider's last word was on", settings.enabled.value)
        assertEquals("and that is what the store holds", 100L, store.since)
        assertFalse(settings.switchOffUnsaved)
    }

    /**
     * The lock of [PrefsUploadSettingsStore]. A switch on fails and is still in memory. The
     * background run notes the app version at that moment, on a disk that takes it again. The
     * write takes the whole file, so without the lock it switches uploads on, on the disk.
     */
    @Test
    fun aWriteOfTheAppVersionCannotCarryAFailedSwitchOnToTheDisk() {
        lateinit var store: PrefsUploadSettingsStore
        lateinit var version: Thread
        var onDiskInBetween = false
        var failed = false
        val context = WatchedPrefsContext(app) { saved ->
            if (!saved && !failed) {
                failed = true
                disk.free()
                version = thread { store.setLastVersionCode(99) }
                letRun(version)
                onDiskInBetween = disk.uploadsOn
                // Taking the failed value back would hide it, so that write fails too.
                disk.full()
            }
        }
        store = PrefsUploadSettingsStore(context)
        store.setLastVersionCode(98)
        disk.full()
        assertThrows(IOException::class.java) { store.setEnabledSince(1_000) }
        disk.free()
        version.join(20_000)
        assertFalse("a process that ends here comes back with uploads on", onDiskInBetween)

        store.setLastVersionCode(100)
        assertFalse(disk.uploadsOn)
        assertEquals(null, store.enabledSinceWallMs())
    }
}
