package com.rzailabs.receptionmonitor.ui

import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsOff
import androidx.compose.ui.test.isToggleable
import androidx.compose.ui.test.junit4.ComposeTestRule
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import com.rzailabs.receptionmonitor.R
import com.rzailabs.receptionmonitor.recorder.service.RecorderService
import com.rzailabs.receptionmonitor.upload.PhoneDisk
import com.rzailabs.receptionmonitor.upload.UploadTestApp
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config

/** What the rider sees when a withdrawal is not saved. Runs the real activity. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = UploadTestApp::class, qualifiers = "en-w411dp-h2400dp")
class WithdrawFailedScreenTest {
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

    private fun openSettings() {
        app.container.consent.accept()
        app.container.upload!!.setEnabled(true)
        scenario = ActivityScenario.launch(MainActivity::class.java)
        waitForText(text(R.string.tab_settings))
        compose.onNodeWithText(text(R.string.tab_settings)).performClick()
        waitForText(text(R.string.withdraw))
    }

    private fun withdraw() {
        compose.onNodeWithText(text(R.string.withdraw)).performClick()
        compose.onNodeWithTag("confirm_withdraw").performClick()
    }

    private fun assertNothingLooksDone() {
        compose.onAllNodesWithTag("consent_continue").assertCountEquals(0)
        compose.onNodeWithText(text(R.string.withdraw)).assertExists()
    }

    @Test
    fun theRiderIsToldAndCanTryAgain() {
        openSettings()
        shadowOf(app).clearStartedServices()
        disk.full()
        withdraw()
        waitForText(text(R.string.withdraw_not_saved))
        compose.onNodeWithText(text(R.string.withdraw_not_saved)).assertIsDisplayed()
        assertNothingLooksDone()
        assertEquals("a running recording stops all the same", RecorderService.ACTION_STOP, shadowOf(app).nextStartedService?.action)
        compose.onNodeWithText(text(R.string.ok)).performClick()
        compose.onAllNodesWithText(text(R.string.withdraw_not_saved)).assertCountEquals(0)
        assertNothingLooksDone()

        // The upload switch does not go on, and the rider is told why.
        compose.onNode(isToggleable()).assertIsOff().performClick()
        waitForText(text(R.string.withdraw_not_saved))
        assertFalse(app.container.upload!!.enabled.value)
        compose.onNodeWithText(text(R.string.ok)).performClick()
        compose.onNode(isToggleable()).assertIsOff()

        withdraw()
        waitForText(text(R.string.withdraw_not_saved))
        compose.onNodeWithText(text(R.string.ok)).performClick()

        disk.free()
        withdraw()
        compose.waitUntil(10_000) { compose.onAllNodesWithTag("consent_continue").fetchSemanticsNodes().isNotEmpty() }
        compose.onAllNodesWithText(text(R.string.withdraw_not_saved)).assertCountEquals(0)
        assertFalse(disk.consentGiven || disk.uploadsOn)
    }

    @Test
    @Config(qualifiers = "iw-w411dp-h2400dp")
    fun theDialogIsInHebrewOnAHebrewPhone() {
        openSettings()
        disk.full()
        withdraw()
        waitForText(text(R.string.withdraw_not_saved))
        assertTrue(text(R.string.withdraw_not_saved).startsWith("ביטול ההסכמה לא נשמר"))
        assertNothingLooksDone()
    }
}
