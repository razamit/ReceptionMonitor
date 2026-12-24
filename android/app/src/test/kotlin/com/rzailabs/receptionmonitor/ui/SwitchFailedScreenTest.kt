package com.rzailabs.receptionmonitor.ui

import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsOff
import androidx.compose.ui.test.assertIsOn
import androidx.compose.ui.test.isToggleable
import androidx.compose.ui.test.junit4.ComposeTestRule
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.R
import com.rzailabs.receptionmonitor.upload.PhoneDisk
import com.rzailabs.receptionmonitor.upload.UploadTestApp
import org.junit.After
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** What the rider sees when the upload switch is not saved. Runs the real activity. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = UploadTestApp::class, qualifiers = "en-w411dp-h2400dp")
class SwitchFailedScreenTest {
    @get:Rule val compose: ComposeTestRule = createEmptyComposeRule()

    private val app = ApplicationProvider.getApplicationContext<UploadTestApp>()
    private val disk = PhoneDisk(app)
    private var scenario: ActivityScenario<MainActivity>? = null

    @After fun close() {
        disk.free()
        scenario?.close()
        disk.end()
    }

    private fun text(id: Int) = app.getString(id)
    private fun waitForText(s: String) = compose.waitUntil(10_000) { compose.onAllNodesWithText(s).fetchSemanticsNodes().isNotEmpty() }

    private fun openSettings(uploadsOn: Boolean) {
        app.container.consent.accept()
        app.container.upload!!.setEnabled(uploadsOn)
        scenario = ActivityScenario.launch(MainActivity::class.java)
        waitForText(text(R.string.tab_settings))
        compose.onNodeWithText(text(R.string.tab_settings)).performClick()
        waitForText(text(R.string.withdraw))
    }

    private fun tapSwitch() = compose.onNode(isToggleable()).performClick()

    private fun readAndClose(id: Int) {
        waitForText(text(id))
        compose.onNodeWithText(text(id)).assertIsDisplayed()
        compose.onNodeWithText(text(R.string.ok)).performClick()
        compose.onAllNodesWithText(text(id)).assertCountEquals(0)
        compose.onNode(isToggleable()).assertIsOff()
    }

    @Test
    fun theRiderIsToldThatSwitchingOffWasNotSaved() {
        openSettings(uploadsOn = true)
        compose.onNode(isToggleable()).assertIsOn()
        disk.full()
        tapSwitch()
        readAndClose(R.string.upload_off_not_saved)
        // Switching on again fails too. What matters is still the switch off that is not saved.
        tapSwitch()
        readAndClose(R.string.upload_off_not_saved)
        disk.free()
        tapSwitch()
        compose.waitUntil(10_000) { app.container.upload!!.enabled.value }
        compose.onNode(isToggleable()).assertIsOn()
        tapSwitch()
        compose.onNode(isToggleable()).assertIsOff()
        compose.onAllNodesWithText(text(R.string.upload_off_not_saved)).assertCountEquals(0)
        assertFalse(disk.uploadsOn)
    }

    @Test
    fun theRiderIsToldThatSwitchingOnWasNotSaved() {
        openSettings(uploadsOn = false)
        disk.full()
        tapSwitch()
        readAndClose(R.string.upload_on_not_saved)
        assertFalse(app.container.upload!!.enabled.value || disk.uploadsOn)
        disk.free()
        tapSwitch()
        compose.waitUntil(10_000) { app.container.upload!!.enabled.value }
        compose.onAllNodesWithText(text(R.string.upload_on_not_saved)).assertCountEquals(0)
        assertTrue(disk.uploadsOn)
    }

    @Test
    @Config(qualifiers = "iw-w411dp-h2400dp")
    fun theDialogsAreInHebrewOnAHebrewPhone() {
        assertTrue(text(R.string.upload_on_not_saved).startsWith("הפעלת ההעלאות לא נשמרה"))
        openSettings(uploadsOn = true)
        disk.full()
        tapSwitch()
        waitForText(text(R.string.upload_off_not_saved))
        assertTrue(text(R.string.upload_off_not_saved).startsWith("כיבוי ההעלאות לא נשמר"))
    }
}
