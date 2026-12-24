package com.rzailabs.receptionmonitor.upload

import android.database.sqlite.SQLiteDatabase
import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.consent.ConsentManager
import com.rzailabs.receptionmonitor.consent.PrefsConsentStore
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import java.io.File
import java.io.IOException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.util.ReflectionHelpers

/**
 * T0027 Android withdrawal review. Every order of the rider's taps, the background steps, a
 * process end and four states of the disk, up to REVIEW_DEPTH steps (default 5), on the real
 * preference files, ConsentManager, UploadSettings, UploadCoordinator, cycle and queue.
 *
 * Not the real AppContainer: a new one per sequence would open two databases each time. So
 * [withdraw] is a copy of AppContainer.withdrawConsent, with its launched job as the step
 * FINISH, and [on] has the guard of MainActivity.onToggleUpload.
 *
 * Since the fix round (57027dd) the coordinator has a retry of its own. Its loop gets a scope
 * that is already cancelled here, so it never runs by the clock. One try of it is the step
 * RETRY, which may come whenever something is unsaved: the same call as the loop's, on the
 * walking thread. The loop's waits and its thread are in ReviewRetryRaceTest.
 *
 * Checked after every step, against what the rider was told:
 * - A chunk or finish call starts only while the last word of the rider is consent given and
 *   switch on. A tap that failed counts as off.
 * - A tap that ends without a dialog is on the disk.
 * - The dialog for "on" (uploads stay off) is shown only when the disk says off.
 * - While uploads are on, the switch time is not from before the last off.
 * - A process end brings uploads or consent back only when a dialog warned of it.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = RecheckApp::class)
class ReviewExploreTest {
    private val app = ApplicationProvider.getApplicationContext<RecheckApp>()
    private val dir = File(app.dataDir, "shared_prefs")
    private val consentFile = File(dir, "consent.xml")
    private val settingsFile = File(dir, "upload_settings.xml")

    enum class Mode { FREE, FULL, CONSENT_STUCK, SETTINGS_STUCK }
    enum class Act { OFF, ON, WITHDRAW, FINISH, ACCEPT, RUN, RETRY, KILL, VERSION, FREE, FULL, CONSENT_STUCK, SETTINGS_STUCK }

    private var mode = Mode.FREE
    private var now = 1_000L
    private var version = 100
    private var rideNo = 1
    private lateinit var p: Proc
    private lateinit var m: Model
    private var sql: SQLiteDatabase? = null
    private var dirty = false

    private inner class Proc {
        val consent = ConsentManager(PrefsConsentStore(app), 1)
        val settings = UploadSettings(PrefsUploadSettingsStore(app)) { now++ }
        val upload = UploadCoordinator(
            service = app.service, settings = settings, rides = app.container.store, privacy = { null },
            recording = { false }, consent = { consent.maySend() }, appVersionCode = 7,
            header = { error("unused") }, scope = CoroutineScope(Job().apply { cancel() }), schedule = {},
        )
        var finishPending = false
    }

    /** What the rider said last, and what the dialogs warned of. */
    private class Model(
        var consentWanted: Boolean = true,
        var switchWanted: Boolean = true,
        var warnedSwitch: Boolean = false,
        var warnedWithdraw: Boolean = false,
        var sinceFloor: Long = 0,
    ) { val warned get() = warnedSwitch || warnedWithdraw }

    @After fun freeDisk() {
        setMode(Mode.FREE)
        sql?.close()
    }

    // ---- the disk ----------------------------------------------------------------------

    private fun bak(f: File) = File(f.path + ".bak")
    /** As after a write that failed half way: the old file is the backup, the file cannot be made. */
    private fun stick(f: File) { check(f.isFile && f.renameTo(bak(f))); check(File(f, "x").mkdirs()) }
    private fun unstick(f: File) { check(f.deleteRecursively()); check(bak(f).renameTo(f)) }

    private fun setMode(to: Mode) {
        when (mode) {
            Mode.FULL -> check(dir.setWritable(true))
            Mode.CONSENT_STUCK -> unstick(consentFile)
            Mode.SETTINGS_STUCK -> unstick(settingsFile)
            Mode.FREE -> {}
        }
        mode = Mode.FREE
        when (to) {
            Mode.FULL -> check(dir.setWritable(false) && !dir.canWrite()) { "still writable, is this root?" }
            Mode.CONSENT_STUCK -> stick(consentFile)
            Mode.SETTINGS_STUCK -> stick(settingsFile)
            Mode.FREE -> {}
        }
        mode = to
    }

    private fun disk(f: File) = when {
        f.isFile -> f.readText()
        bak(f).isFile -> bak(f).readText()
        else -> ""
    }
    private val diskUploadsOn get() = "enabled_since_wall_ms" in disk(settingsFile)
    private val diskNote get() = "withdrawal_pending" in disk(settingsFile)
    private val diskConsent get() = "accepted_version" in disk(consentFile)

    private fun newProc(): Proc {
        ReflectionHelpers.setStaticField(Class.forName("android.app.ContextImpl"), "sSharedPrefsCache", null)
        return Proc()
    }

    private fun reset() {
        setMode(Mode.FREE)
        dir.listFiles()?.forEach { it.deleteRecursively() }
        if (dirty) {
            val db = sql ?: SQLiteDatabase.openDatabase(app.getDatabasePath("upload_queue.db").path, null, SQLiteDatabase.OPEN_READWRITE).also { sql = it }
            db.execSQL("DELETE FROM ride_bodies")
            db.execSQL("DELETE FROM queued_rides")
            db.execSQL("DELETE FROM prepared_recordings")
            dirty = false
        }
        app.transport.started.clear()
        now = 1_000L
        p = newProc()
        p.consent.accept()
        p.upload.setEnabled(true)
        PrefsUploadSettingsStore(app).setLastVersionCode(7)
        check(diskConsent && diskUploadsOn)
        m = Model()
    }

    // ---- the steps ---------------------------------------------------------------------

    private fun uploadsStarted() = app.transport.started.count { it.second != IngestCall.DELETE }

    /** Returns what went wrong in this step, or null. */
    private fun step(a: Act): String? {
        when (a) {
            Act.OFF -> {
                m.switchWanted = false
                m.sinceFloor = now++
                val e = runCatching { p.upload.setEnabled(false) }.exceptionOrNull()
                when {
                    e == null -> {
                        if (diskUploadsOn && !m.warnedWithdraw) return "off ended without a dialog and the disk says on"
                        m.warnedSwitch = false
                    }
                    e is IOException -> {
                        if (!p.upload.switchOffUnsaved) return "off failed and the dialog is the one for on"
                        m.warnedSwitch = true
                    }
                    else -> return "off threw $e"
                }
            }
            Act.ON -> if (p.consent.withdrawalUnsaved) {
                // MainActivity: the withdrawal dialog again, the switch stays.
                m.switchWanted = false
                m.sinceFloor = now++
                m.warnedWithdraw = true
            } else {
                val e = runCatching { p.upload.setEnabled(true) }.exceptionOrNull()
                when {
                    e == null -> {
                        if (!diskUploadsOn || !p.upload.enabled.value) return "on ended without a dialog and is not on"
                        m.switchWanted = true
                        m.warnedSwitch = false
                    }
                    e is IOException -> {
                        m.switchWanted = false
                        m.sinceFloor = now++
                        if (p.upload.enabled.value) return "on failed and the switch shows on"
                        if (p.upload.switchOffUnsaved) m.warnedSwitch = true else {
                            if (diskUploadsOn) return "told that uploads stay off, and the disk says on"
                            m.warnedSwitch = false
                        }
                    }
                    else -> return "on threw $e"
                }
            }
            Act.WITHDRAW -> {
                m.consentWanted = false
                m.switchWanted = false
                m.sinceFloor = now++
                // AppContainer.withdrawConsent, with the launched job as the step FINISH.
                val e = runCatching {
                    if (!p.consent.isGranted()) return@runCatching
                    try {
                        p.consent.withdraw(first = { p.upload.markWithdrawn() })
                    } finally {
                        p.finishPending = true
                    }
                }.exceptionOrNull()
                if (e == null) {
                    if (p.consent.isGranted()) return "withdrawal ended without a dialog and consent shows as given"
                    if (diskConsent || diskUploadsOn || !diskNote) return "withdrawal ended without a dialog and is not on the disk"
                    m.warnedWithdraw = false
                    m.warnedSwitch = false
                } else {
                    if (!p.consent.isGranted()) return "withdrawal failed and the consent screen shows"
                    if (p.consent.maySend()) return "withdrawal failed and the gate is open"
                    m.warnedWithdraw = true
                }
            }
            Act.FINISH -> {
                runBlocking { runCatching { p.upload.finishWithdrawal() } }
                p.finishPending = false
            }
            Act.ACCEPT -> {
                p.consent.accept()
                if (!p.consent.isGranted()) return "agreed and consent does not show"
                m.consentWanted = true
            }
            Act.RUN -> runBlocking<String?> {
                if (app.service.store.rides().none { !it.status.final }) {
                    app.addRide(rideNo++, RideStatus.QUEUED) { it.copy(queuedAt = System.currentTimeMillis() / 1000 - 60) }
                    dirty = true
                }
                val before = uploadsStarted()
                runCatching { p.upload.cycle.runOnce() }
                if (uploadsStarted() > before) {
                    sends++
                    if (!(m.consentWanted && m.switchWanted)) return@runBlocking "a ride left the phone"
                }
                null
            }?.let { return it }
            Act.RETRY -> {
                val shown = p.upload.enabled.value to p.consent.isGranted()
                val e = runBlocking { runCatching { p.upload.finishWithdrawal() }.exceptionOrNull() }
                retries++
                if (shown != (p.upload.enabled.value to p.consent.isGranted())) return "a retry changed what the screen shows"
                if (e == null) {
                    if (p.upload.switchOffUnsaved || p.settings.withdrawalPending) return "a retry ended well and something is still unsaved"
                    if (diskUploadsOn != p.upload.enabled.value) return "a retry saved, and the disk does not say what the switch shows"
                    if (diskNote) return "a retry saved, and the note of the withdrawal is still on the disk"
                    // The switch is on the disk now, so a process end may not bring it back.
                    m.warnedSwitch = false
                    retriesSaved++
                } else if (e !is IOException) return "a retry threw $e"
            }
            Act.KILL -> {
                // The next process finds the old file under its backup name and takes it.
                if (mode == Mode.CONSENT_STUCK || mode == Mode.SETTINGS_STUCK) setMode(Mode.FREE)
                p = newProc()
                val on = p.upload.enabled.value
                val granted = p.consent.isGranted()
                if (!m.warned) {
                    if (granted && on && !(m.consentWanted && m.switchWanted)) return "the next process uploads, and no dialog warned of it"
                    if (granted && !m.consentWanted) return "the next process has consent again, and no dialog warned of it"
                    if (on && !m.switchWanted) return "the next process has the switch on again, and no dialog warned of it"
                    if (on && (p.settings.enabledSinceWallMs() ?: -1) < m.sinceFloor) return "the next process has a switch time from before the last off"
                }
                m = Model(granted, on, sinceFloor = if (on) p.settings.enabledSinceWallMs() ?: 0 else now++)
            }
            Act.VERSION -> PrefsUploadSettingsStore(app).setLastVersionCode(version++)
            Act.FREE -> setMode(Mode.FREE)
            Act.FULL -> setMode(Mode.FULL)
            Act.CONSENT_STUCK -> setMode(Mode.CONSENT_STUCK)
            Act.SETTINGS_STUCK -> setMode(Mode.SETTINGS_STUCK)
        }
        if (p.upload.enabled.value) {
            val since = p.settings.enabledSinceWallMs() ?: return "the switch shows on and there is no switch time"
            if (since < m.sinceFloor) return "uploads are on with a switch time from before the last off"
            if (p.upload.switchOffUnsaved) return "on, and a switch off is still waiting to be saved"
        }
        return null
    }

    private fun isModeChange(a: Act?) = a == Act.FREE || a == Act.FULL || a == Act.CONSENT_STUCK || a == Act.SETTINGS_STUCK

    private fun applicable(last: Act?): List<Act> = Act.entries.filter { a ->
        when (a) {
            Act.OFF, Act.ON, Act.WITHDRAW -> p.consent.isGranted()
            Act.ACCEPT -> !p.consent.isGranted()
            Act.FINISH -> p.finishPending
            Act.RETRY -> last != a && (p.upload.switchOffUnsaved || p.settings.withdrawalPending)
            Act.RUN, Act.KILL, Act.VERSION -> last != a
            Act.FREE -> mode != Mode.FREE && !isModeChange(last)
            // From a free disk only: another kind of failure comes after it was free again.
            Act.FULL, Act.CONSENT_STUCK, Act.SETTINGS_STUCK -> mode == Mode.FREE && !isModeChange(last)
        }
    }

    private var nodes = 0
    private var leaves = 0
    private var sends = 0
    private var retries = 0
    private var retriesSaved = 0
    private var cut = false
    private val found = linkedMapOf<String, Pair<List<Act>, Int>>()
    private var deadline = 0L

    private fun explore(prefix: List<Act>, depth: Int) {
        if (System.nanoTime() > deadline) { cut = true; return }
        nodes++
        reset()
        var bad: String? = null
        for ((i, a) in prefix.withIndex()) {
            bad = step(a)
            if (bad != null) { check(i == prefix.lastIndex) { "not repeatable: $prefix at $i: $bad" }; break }
        }
        if (bad != null) {
            val old = found[bad]
            found[bad] = (old?.first ?: prefix) to (old?.second ?: 0) + 1
            return
        }
        if (prefix.size == depth) { leaves++; return }
        for (a in applicable(prefix.lastOrNull())) explore(prefix + a, depth)
    }

    @Test
    fun everyOrderOfTapsFailuresAndProcessEnds() {
        checkNotNull(app.container.upload)
        runBlocking { app.service.store.rides() }
        val depth = System.getenv("REVIEW_DEPTH")?.toInt() ?: 5
        deadline = System.nanoTime() + (System.getenv("REVIEW_BUDGET_S")?.toLong() ?: 240) * 1_000_000_000L
        val t0 = System.nanoTime()
        explore(emptyList(), depth)
        val report = buildString {
            appendLine("REVIEW-EXPLORE depth=$depth nodes=$nodes full sequences=$leaves runs that sent=$sends retries=$retries of which saved=$retriesSaved cut by time=$cut seconds=${(System.nanoTime() - t0) / 1_000_000_000}")
            for ((what, v) in found) appendLine("REVIEW-EXPLORE FOUND ${v.second}x: $what, first after ${v.first}")
        }
        println(report)
        assertTrue("the control: with consent and the switch on a run sends", sends > 0)
        assertTrue("the control: a retry saves", retriesSaved > 0)
        assertTrue(report, found.isEmpty())
    }
}
