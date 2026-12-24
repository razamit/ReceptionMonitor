package com.rzailabs.receptionmonitor.upload

import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import java.io.File
import java.io.IOException
import java.util.concurrent.locks.LockSupport
import kotlin.concurrent.thread
import kotlin.random.Random
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.fail
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.util.ReflectionHelpers

/**
 * T0027 Android withdrawal review, re-check of the fix round (57027dd). The retry inside the
 * app is one more thread that writes the upload settings. Here it tries as often as it can,
 * while the rider taps and the disk goes full and free at any moment between two writes, not inside
 * a write. The real container, the real retry, real threads and the real preferences files.
 *
 * After every round the disk is free and the retry has saved. Then:
 * - the switch on the screen, the copy in memory and the disk say what the rider said last
 *   (a tap that failed counts as off), so an old "off" did not undo a newer "on" and an old
 *   "on" did not come back;
 * - a switch that is on has the time of the rider's last tap on it, not an older one;
 * - a background run sends a ride only when the rider's last word is consent and switch on.
 *
 * REVIEW_ROUNDS (default 300) and REVIEW_SEED choose the run.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = RecheckApp::class)
class ReviewRetryRaceTest {
    private val app = ApplicationProvider.getApplicationContext<RecheckApp>()
    private val container get() = app.container
    private val upload get() = container.upload!!
    private val disk = PhoneDisk(app)
    private val dir = File(app.dataDir, "shared_prefs")
    /** The same file and the same copy in memory as the app's own store. */
    private val store = PrefsUploadSettingsStore(app)

    /**
     * The disk changes only between two writes of a file, never inside one: a full disk
     * refuses a write as a whole. A change inside a write can leave the backup file next to
     * a write that reported success, which a full disk does not do (seen in the first runs
     * of this test: failures that were the test's own).
     */
    private val settingsWrite: Any = ReflectionHelpers.getField(app.getSharedPreferences("upload_settings", 0), "mWritingToDiskLock")
    private val consentWrite: Any = ReflectionHelpers.getField(app.getSharedPreferences("consent", 0), "mWritingToDiskLock")

    @Volatile private var stop = false
    @Volatile private var flicker = false

    @After fun end() {
        stop = true
        flicker = false
        dir.setWritable(true)
        disk.end()
    }

    /** What the next process would read: the backup when there is one, as SharedPreferences does. */
    private fun onDisk(name: String): String {
        repeat(3) {
            val backup = File(dir, "$name.bak")
            val file = File(dir, name)
            try {
                if (backup.isFile) return backup.readText()
                if (file.isFile) return file.readText()
            } catch (e: IOException) {
                // Renamed or deleted between the look and the read: look again.
            }
        }
        return ""
    }

    private val diskOn get() = "enabled_since_wall_ms" in onDisk("upload_settings.xml")
    private val unsaved get() = upload.switchOffUnsaved || store.withdrawalPending()
    private fun uploadsStarted() = app.transport.started.count { it.second != IngestCall.DELETE }

    private fun waitUntil(ms: Long, done: () -> Boolean): Boolean {
        val end = System.nanoTime() + ms * 1_000_000
        while (!done()) {
            if (System.nanoTime() > end) return false
            Thread.sleep(1)
        }
        return true
    }

    @Test
    fun theRetryNeverUndoesTheRidersLastWord() {
        val rounds = System.getenv("REVIEW_ROUNDS")?.toInt() ?: 300
        val seed = System.getenv("REVIEW_SEED")?.toLong() ?: System.nanoTime()
        val random = Random(seed)
        var consentWanted = true
        var switchWanted = true
        var switchedOnAt = System.currentTimeMillis()
        container.consent.accept()
        upload.setEnabled(true)

        // Every request during a wait of the retry ends that wait, so it tries at once.
        val asker = thread {
            while (!stop) {
                upload.retryUnsaved()
                LockSupport.parkNanos(100_000)
            }
        }
        val flickerRandom = Random(seed + 1)
        val disks = thread {
            while (!stop) {
                // Under the lock, so the last change of a round cannot land after the disk was freed.
                synchronized(settingsWrite) { synchronized(consentWrite) { synchronized(dir) { if (flicker) dir.setWritable(flickerRandom.nextBoolean()) } } }
                if (!flicker) Thread.sleep(1)
                LockSupport.parkNanos(flickerRandom.nextLong(1, 400_000))
            }
        }
        var rideNo = 1
        var failedTaps = 0
        var sends = 0
        var triesSeen = 0

        for (round in 1..rounds) {
            val taps = mutableListOf<String>()
            fun bad(what: String): Nothing {
                stop = true
                throw AssertionError("round $round seed $seed taps $taps: $what (screen ${upload.enabled.value}, memory ${store.enabledSinceWallMs()}, disk on $diskOn, unsaved off ${upload.switchOffUnsaved}, note ${store.withdrawalPending()}, granted ${container.consent.isGranted()}, withdrawal unsaved ${container.consent.withdrawalUnsaved})")
            }
            flicker = true
            repeat(random.nextInt(2, 7)) {
                LockSupport.parkNanos(random.nextLong(1, 600_000))
                val granted = container.consent.isGranted()
                when (if (granted) random.nextInt(4) else 3) {
                    0 -> {
                        val e = runCatching { upload.setEnabled(false) }.exceptionOrNull()
                        taps += if (e == null) "off" else "off!"
                        if (e != null) failedTaps++
                        switchWanted = false
                        if (upload.enabled.value) bad("off, and the switch shows on")
                    }
                    1 -> if (container.consent.withdrawalUnsaved) {
                        // MainActivity: the withdrawal dialog again, the switch stays.
                        taps += "on(held)"
                        switchWanted = false
                    } else {
                        val before = System.currentTimeMillis()
                        // A tap on a switch that is on and saved changes nothing, also not its time.
                        val wasOn = upload.enabled.value && !upload.switchOffUnsaved
                        val e = runCatching { upload.setEnabled(true) }.exceptionOrNull()
                        taps += if (e == null) "on" else "on!"
                        if (e == null) {
                            switchWanted = true
                            if (!wasOn) switchedOnAt = before
                            if (!upload.enabled.value) bad("on without a dialog, and the switch shows off")
                        } else {
                            failedTaps++
                            switchWanted = false
                            if (upload.enabled.value) bad("on failed, and the switch shows on")
                        }
                    }
                    2 -> {
                        val e = runCatching { container.withdrawConsent() }.exceptionOrNull()
                        taps += if (e == null) "withdraw" else "withdraw!"
                        consentWanted = false
                        switchWanted = false
                        if (e == null) {
                            if (container.consent.isGranted()) bad("withdrawal without a dialog, and consent shows")
                        } else {
                            failedTaps++
                            if (container.consent.maySend()) bad("withdrawal failed, and the gate is open")
                        }
                        if (upload.enabled.value) bad("withdrawn, and the switch shows on")
                    }
                    else -> {
                        container.consent.accept()
                        taps += "agree"
                        consentWanted = true
                    }
                }
            }
            if (unsaved) triesSeen++
            synchronized(dir) {
                flicker = false
                check(dir.setWritable(true))
            }

            if (!waitUntil(15_000) { !unsaved }) bad("the retry did not save on a free disk")
            val settled = { diskOn == switchWanted && upload.enabled.value == switchWanted && (store.enabledSinceWallMs() != null) == switchWanted }
            if (!waitUntil(5_000, settled)) bad("the rider's last word for the switch is $switchWanted")
            if (switchWanted && (store.enabledSinceWallMs() ?: 0) < switchedOnAt) bad("on with a switch time from before the last tap on it")
            if (!consentWanted && container.consent.isGranted() && container.consent.maySend()) bad("withdrawn, and the gate is open")

            val before = uploadsStarted()
            runBlocking {
                if (app.service.store.rides().none { !it.status.final }) {
                    app.addRide(rideNo++, RideStatus.QUEUED) { it.copy(queuedAt = System.currentTimeMillis() / 1000 - 60) }
                }
                runCatching { upload.cycle.runOnce() }
            }
            if (uploadsStarted() > before) {
                sends++
                if (!(consentWanted && switchWanted)) bad("a ride left the phone")
            }
            // A write that was still on its way must not change it afterwards.
            Thread.sleep(3)
            if (unsaved || !waitUntil(2_000, settled)) bad("it changed after it was settled")
        }
        stop = true
        asker.join(5_000)
        disks.join(5_000)
        println("REVIEW-RACE rounds=$rounds seed=$seed failed taps=$failedTaps rounds that ended with something unsaved=$triesSeen runs that sent=$sends")
        if (failedTaps == 0 || triesSeen == 0 || sends == 0) fail("the control: failed taps $failedTaps, rounds with something unsaved $triesSeen, runs that sent $sends")
    }
}
