package com.rzailabs.receptionmonitor.nettest.schedule

/** Why a due throughput test runs or not. */
enum class ThroughputDecision { RUN, SKIP_BATTERY, SKIP_ROAMING, SKIP_BUDGET }

/**
 * Whether a throughput test may run in its slot (plan section 3, same rules as the
 * iPhone app's `ThroughputGate`): none under [batteryStopTestsPct] percent battery unless
 * the phone is charging, none while roaming unless the rider allowed it, none when the
 * Budget Manager's window has no room for the planned bytes.
 *
 * Bad coverage is never a reason to skip: a failed test is a result, and skipping
 * would bias the data upward. An unknown battery level or roaming state does not skip.
 */
class ThroughputPolicy(
    private val batteryStopTestsPct: Int,
    private val allowWhenRoaming: Boolean,
) {
    fun decide(batteryPct: Int?, charging: Boolean?, roaming: Boolean?, budgetAllows: Boolean): ThroughputDecision = when {
        batteryPct != null && batteryPct < batteryStopTestsPct && charging != true -> ThroughputDecision.SKIP_BATTERY
        roaming == true && !allowWhenRoaming -> ThroughputDecision.SKIP_ROAMING
        !budgetAllows -> ThroughputDecision.SKIP_BUDGET
        else -> ThroughputDecision.RUN
    }
}
