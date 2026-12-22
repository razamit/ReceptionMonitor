package com.rzailabs.receptionmonitor.permissions

import org.junit.Assert.assertEquals
import org.junit.Test

class PermissionPlannerTest {
    private val none = PermissionFacts(
        fineLocation = false, coarseLocation = false, notificationsRequired = true, notifications = false,
        locationAsked = false, locationRationale = false, notificationsAsked = false,
    )

    @Test
    fun locationComesFirst() {
        assertEquals(PermissionStep.EXPLAIN_LOCATION, PermissionPlanner.next(none))
    }

    @Test
    fun deniedOnceCanBeAskedAgain() {
        assertEquals(PermissionStep.EXPLAIN_LOCATION, PermissionPlanner.next(none.copy(locationAsked = true, locationRationale = true)))
    }

    @Test
    fun dontAskAgainSendsToSettings() {
        assertEquals(PermissionStep.LOCATION_BLOCKED, PermissionPlanner.next(none.copy(locationAsked = true)))
        assertEquals(
            PermissionStep.LOCATION_BLOCKED,
            PermissionPlanner.next(none.copy(coarseLocation = true, locationAsked = true)),
        )
    }

    @Test
    fun approximateOnlyAsksForPrecise() {
        assertEquals(PermissionStep.EXPLAIN_PRECISE, PermissionPlanner.next(none.copy(coarseLocation = true, locationAsked = true, locationRationale = true)))
    }

    @Test
    fun notificationsAfterLocationAndOnlyOnce() {
        val fine = none.copy(fineLocation = true, coarseLocation = true, locationAsked = true)
        assertEquals(PermissionStep.EXPLAIN_NOTIFICATIONS, PermissionPlanner.next(fine))
        assertEquals(PermissionStep.READY, PermissionPlanner.next(fine.copy(notificationsAsked = true)))
        assertEquals(PermissionStep.READY, PermissionPlanner.next(fine.copy(notifications = true)))
        assertEquals(PermissionStep.READY, PermissionPlanner.next(fine.copy(notificationsRequired = false)))
    }

    @Test
    fun missingLocationIsNeverReadyWhateverTheRest() {
        for (asked in listOf(true, false)) for (rat in listOf(true, false)) for (coarse in listOf(true, false)) for (n in listOf(true, false)) {
            val f = none.copy(coarseLocation = coarse, locationAsked = asked, locationRationale = rat, notifications = n, notificationsAsked = n)
            check(PermissionPlanner.next(f) != PermissionStep.READY) { f.toString() }
        }
    }
}
