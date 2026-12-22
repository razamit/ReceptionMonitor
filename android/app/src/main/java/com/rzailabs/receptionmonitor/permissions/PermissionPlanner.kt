package com.rzailabs.receptionmonitor.permissions

/** What the platform says about the permissions, read just before a step. */
data class PermissionFacts(
    val fineLocation: Boolean,
    val coarseLocation: Boolean,
    /** Android 13 and later need POST_NOTIFICATIONS at runtime. */
    val notificationsRequired: Boolean,
    val notifications: Boolean,
    /**
     * The last location request came back denied at once, with no dialog shown (kept in
     * preferences). That is how "don't ask again" shows itself; a dialog closed with
     * back, or an "Only this time" grant that expired, does not set it.
     */
    val locationBlocked: Boolean,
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
 * "Don't ask again" cannot be read directly, and a false rationale flag alone is not
 * enough: it is also false after the dialog was dismissed or a one-time grant expired.
 * So the app asks, and treats a denial that returns at once without a dialog as
 * blocked (see StartRideCoordinator). Only then the settings page is the way.
 */
object PermissionPlanner {
    fun next(f: PermissionFacts): PermissionStep {
        if (!f.fineLocation) {
            val canAsk = !f.locationBlocked || f.locationRationale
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
