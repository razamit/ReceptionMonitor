package com.rzailabs.receptionmonitor.permissions

/** What the platform says about the permissions, read just before a step. */
data class PermissionFacts(
    val fineLocation: Boolean,
    val coarseLocation: Boolean,
    /** Android 13 and later need POST_NOTIFICATIONS at runtime. */
    val notificationsRequired: Boolean,
    val notifications: Boolean,
    /** We asked for location before (kept in preferences). */
    val locationAsked: Boolean,
    /** shouldShowRequestPermissionRationale for fine location. */
    val locationRationale: Boolean,
    val notificationsAsked: Boolean,
)

/** The next thing the Start flow does. */
enum class PermissionStep {
    /** Everything needed is there: start the recording. */
    READY,
    /** Explain why, then ask for fine and coarse location together. */
    EXPLAIN_LOCATION,
    /** Only approximate location was granted: explain, then ask for precise again. */
    EXPLAIN_PRECISE,
    /** Location was denied with "don't ask again": only the app's settings page can grant it. */
    LOCATION_BLOCKED,
    /** Explain, then ask once for notifications. Denying them does not block a ride. */
    EXPLAIN_NOTIFICATIONS,
}

/**
 * The order Android requires: location first (a location foreground service may only
 * start with it), then notifications on Android 13+. Android 12+ shows the precise or
 * approximate choice only when fine and coarse are asked together, so they always are.
 *
 * "Don't ask again" cannot be read directly. After a denial Android shows the dialog
 * again only while shouldShowRequestPermissionRationale is true; once we have asked
 * before and the rationale is false, a request would return at once with a denial.
 */
object PermissionPlanner {
    fun next(f: PermissionFacts): PermissionStep {
        if (!f.fineLocation) {
            val canAsk = !f.locationAsked || f.locationRationale
            return when {
                !canAsk -> PermissionStep.LOCATION_BLOCKED
                f.coarseLocation -> PermissionStep.EXPLAIN_PRECISE
                else -> PermissionStep.EXPLAIN_LOCATION
            }
        }
        if (f.notificationsRequired && !f.notifications && !f.notificationsAsked) {
            return PermissionStep.EXPLAIN_NOTIFICATIONS
        }
        return PermissionStep.READY
    }
}
