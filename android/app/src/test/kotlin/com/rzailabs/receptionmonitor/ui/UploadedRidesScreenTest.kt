package com.rzailabs.receptionmonitor.ui

import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.assertIsDisplayed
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
import com.rzailabs.receptionmonitor.recorder.session.RecorderStatus
import com.rzailabs.receptionmonitor.upload.UploadTestApp
import com.rzailabs.receptionmonitor.upload.queue.IngestCall
import com.rzailabs.receptionmonitor.upload.queue.QueuedRide
import com.rzailabs.receptionmonitor.upload.queue.RideStatus
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/**
 * Decision 28: without consent the app shows only the consent screen, and from there the
 * rider can still see and delete the rides on the server. Runs the real activity.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36], application = UploadTestApp::class, qualifiers = "en-w411dp-h2400dp")
class UploadedRidesScreenTest {
    @get:Rule val compose: ComposeTestRule = createEmptyComposeRule()

    private val app = ApplicationProvider.getApplicationContext<UploadTestApp>()
    private var scenario: ActivityScenario<MainActivity>? = null

    @After fun close() { scenario?.close() }

    private fun open() { scenario = ActivityScenario.launch(MainActivity::class.java) }
    private fun text(id: Int, vararg args: Any) = app.getString(id, *args)
    private fun waitForText(s: String) = compose.waitUntil(10_000) { compose.onAllNodesWithText(s).fetchSemanticsNodes().isNotEmpty() }
    private fun waitForEntry() = compose.waitUntil(10_000) { compose.onAllNodesWithTag(ENTRY).fetchSemanticsNodes().isNotEmpty() }
    private fun openList() {
        waitForEntry()
        compose.onNodeWithTag(ENTRY).performClick()
    }
    private fun shows(ride: QueuedRide) {
        waitForText(text(R.string.upload_ride_id, ride.rideId))
        compose.onNodeWithText(text(R.string.upload_code, ride.rideSecret)).assertIsDisplayed()
    }

    /** None of the app's own screens, and no way to them. */
    private fun assertNothingElseOpens() {
        for (id in listOf(R.string.tab_status, R.string.tab_rides, R.string.tab_settings, R.string.start_ride, R.string.upload_switch)) {
            compose.onAllNodesWithText(text(id)).assertCountEquals(0)
        }
        assertFalse(app.container.consent.isGranted())
    }

    @Test
    fun afterWithdrawingTheRiderDeletesAnUploadedRideWithoutAgreeingAgain() = runBlocking<Unit> {
        app.container.consent.accept()
        app.container.upload!!.setEnabled(true)
        val ride = app.addRide(1, RideStatus.UPLOADED)
        app.addRide(2, RideStatus.QUEUED)
        open()
        waitForText(text(R.string.start_ride))
        scenario!!.onActivity { app.container.withdrawConsent() }

        openList()
        shows(ride)
        compose.onNodeWithText(text(R.string.upload_done)).assertIsDisplayed()
        compose.onAllNodesWithText(text(R.string.upload_route, "FROM2", "TO2")).assertCountEquals(0)
        assertNothingElseOpens()

        compose.onNodeWithText(text(R.string.delete)).performClick()
        compose.onNodeWithTag("confirm_delete").performClick()
        waitForText(text(R.string.upload_deleting))
        shows(ride)

        app.container.upload!!.cycle.runOnce()
        assertEquals("the owed delete goes out, nothing else", listOf(ride.order to IngestCall.DELETE), app.transport.calls)
        waitForText(text(R.string.uploaded_rides_none))
        assertNothingElseOpens()

        compose.onNodeWithText(text(R.string.back)).performClick()
        compose.onNodeWithTag("consent_continue").assertExists()
        compose.onAllNodesWithTag(ENTRY).assertCountEquals(0)
        assertNothingElseOpens()
        assertTrue(app.container.recordingManager.status.value is RecorderStatus.Idle)
        assertTrue(app.container.store.recordings().first().isEmpty())
    }

    @Test
    fun owedAndFailedDeletesAreListedWithTheirCode() = runBlocking<Unit> {
        val owed = app.addRide(1, RideStatus.DELETED) { it.copy(attempted = true, deletePending = true, deleteNextAt = 0, deleteOrder = 1, waitingUpdate = true) }
        val failed = app.addRide(2, RideStatus.DELETE_FAILED) { it.copy(attempted = true, reason = "403") }
        open()
        openList()
        shows(owed)
        shows(failed)
        compose.onNodeWithText(text(R.string.upload_deleting_needs_update)).assertIsDisplayed()
        compose.onNodeWithText(text(R.string.upload_delete_failed, "403")).assertIsDisplayed()
        compose.onAllNodesWithText(text(R.string.delete)).assertCountEquals(0)
        assertNothingElseOpens()
    }

    @Test
    fun systemBackReturnsToTheConsentScreen() = runBlocking<Unit> {
        app.addRide(1, RideStatus.UPLOADED)
        open()
        openList()
        waitForText(text(R.string.back))
        scenario!!.onActivity { it.onBackPressedDispatcher.onBackPressed() }
        compose.onNodeWithTag("consent_continue").assertExists()
        waitForEntry()
    }

    @Test
    fun noEntryWhenTheServerHoldsNothing() = runBlocking<Unit> {
        app.addRide(1, RideStatus.DELETED) { it.copy(attempted = true, reason = "user") }
        app.addRide(2, RideStatus.QUEUED)
        open()
        compose.onNodeWithTag("consent_continue").assertExists()
        // The same list arrives with an uploaded ride; only then is there an entry.
        compose.onAllNodesWithTag(ENTRY).assertCountEquals(0)
        app.addRide(3, RideStatus.UPLOADED)
        waitForEntry()
        compose.onNodeWithTag(ENTRY).performClick()
        waitForText(text(R.string.upload_route, "FROM3", "TO3"))
        compose.onAllNodesWithText(text(R.string.upload_route, "FROM1", "TO1")).assertCountEquals(0)
        compose.onAllNodesWithText(text(R.string.upload_route, "FROM2", "TO2")).assertCountEquals(0)
    }

    @Test
    @Config(qualifiers = "iw-w411dp-h2400dp")
    fun theListIsInHebrewOnAHebrewPhone() = runBlocking<Unit> {
        val ride = app.addRide(1, RideStatus.UPLOADED)
        open()
        waitForText("נסיעות שהועלו")
        openList()
        waitForText("מזהה נסיעה: ${ride.rideId}")
        compose.onNodeWithText("קוד מחיקה: ${ride.rideSecret}").assertIsDisplayed()
        compose.onNodeWithText("הועלה").assertIsDisplayed()
        compose.onNodeWithText("מחיקה").assertIsDisplayed()
    }

    private companion object {
        const val ENTRY = "uploaded_rides"
    }
}
