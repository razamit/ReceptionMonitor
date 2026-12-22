package com.rzailabs.receptionmonitor.consent

import android.Manifest
import android.app.Activity
import android.os.Looper
import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.ReceptionMonitorApp
import com.rzailabs.receptionmonitor.recorder.service.RecorderLauncher
import com.rzailabs.receptionmonitor.recorder.service.RecorderService
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.session.RecorderStatus
import com.rzailabs.receptionmonitor.ui.MainActivity
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config

/** Recording is impossible without consent to the current text (plan section 4, item 2). */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36])
class ConsentGateTest {

    private val app = ApplicationProvider.getApplicationContext<ReceptionMonitorApp>()

    private fun grantLocation() = shadowOf(app).grantPermissions(
        Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION,
    )

    @Test
    @Config(qualifiers = "iw")
    fun theShippedConsentTextLoadsAndSetsTheVersion() {
        assertEquals(1, app.container.texts.consentVersion())
        assertEquals(1, app.container.consent.currentVersion)
        val text = app.container.texts.consent()!!
        assertEquals("he", text.lang)
        assertNotNull(text.checkboxLabel)
        assertNotNull(app.container.texts.privacyPolicy())
    }

    @Test
    @Config(qualifiers = "en")
    fun englishPhonesGetTheEnglishText() {
        assertEquals("en", app.container.texts.consent()!!.lang)
    }

    @Test
    @Config(qualifiers = "de")
    fun otherLanguagesGetHebrewTheDefault() {
        assertEquals("he", app.container.texts.consent()!!.lang)
        assertEquals("he", app.getString(com.rzailabs.receptionmonitor.R.string.text_lang))
    }

    @Test
    fun noConsentIsTheDefault() {
        assertFalse(app.container.consent.isGranted())
        assertFalse(app.recordingAllowed())
    }

    @Test
    fun launcherStartsNothingWithoutConsentEvenWithLocation() {
        grantLocation()
        val activity = Robolectric.buildActivity(Activity::class.java).setup().get()
        assertFalse(RecorderLauncher.start(activity))
        assertNull(shadowOf(app).nextStartedService)
    }

    @Test
    fun serviceStartedDirectlyWithoutConsentRecordsNothing() {
        grantLocation()
        val controller = Robolectric.buildService(
            RecorderService::class.java,
            android.content.Intent(app, RecorderService::class.java).setAction(RecorderService.ACTION_START),
        ).create().startCommand(0, 1)
        shadowOf(Looper.getMainLooper()).idle()
        assertNull("never foreground", shadowOf(controller.get()).lastForegroundNotification)
        assertEquals(RecorderStatus.Idle(EndReason.ERROR), app.container.recordingManager.status.value)
        val recordings = runBlocking { app.container.store.recordings().first() }
        assertTrue("no recording row", recordings.isEmpty())
    }

    @Test
    fun withConsentTheLauncherStartsTheService() {
        grantLocation()
        app.container.consent.accept()
        val activity = Robolectric.buildActivity(Activity::class.java).setup().get()
        assertTrue(RecorderLauncher.start(activity))
        assertEquals(RecorderService.ACTION_START, shadowOf(activity).nextStartedService.action)
    }

    @Test
    fun withdrawingBlocksTheNextStart() {
        grantLocation()
        app.container.consent.accept()
        app.container.consent.withdraw()
        val activity = Robolectric.buildActivity(Activity::class.java).setup().get()
        assertFalse(RecorderLauncher.start(activity))
    }

    @Test
    fun consentSurvivesARestartOfTheManager() {
        app.container.consent.accept()
        val again = ConsentManager(PrefsConsentStore(app), app.container.consent.currentVersion)
        assertTrue(again.isGranted())
    }

    @Test
    fun mainActivityOpensWithAndWithoutConsent() {
        Robolectric.buildActivity(MainActivity::class.java).setup().get()
        app.container.consent.accept()
        Robolectric.buildActivity(MainActivity::class.java).setup().get()
    }
}
