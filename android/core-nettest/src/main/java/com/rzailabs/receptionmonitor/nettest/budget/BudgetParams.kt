package com.rzailabs.receptionmonitor.nettest.budget

import com.rzailabs.receptionmonitor.model.BudgetProfile

/**
 * One data budget from schema/params.json ("budgets"), plan section 3. A unit test
 * checks both profiles against the file.
 */
data class BudgetParams(
    val profile: BudgetProfile,
    val probeEveryS: Int,
    val probeTimeoutS: Int,
    val downBytes: Int,
    val downCutS: Int,
    val upBytes: Int,
    val upCutS: Int,
    val throughputEveryS: Int,
    val hardCapBytesPerHour: Long,
) {
    val probeEveryMs: Long get() = probeEveryS * 1000L
    val probeTimeoutMs: Long get() = probeTimeoutS * 1000L
    val downCutMs: Long get() = downCutS * 1000L
    val upCutMs: Long get() = upCutS * 1000L
    val throughputEveryMs: Long get() = throughputEveryS * 1000L

    companion object {
        val LIGHT = BudgetParams(
            profile = BudgetProfile.LIGHT,
            probeEveryS = 15,
            probeTimeoutS = 3,
            downBytes = 1_048_576,
            downCutS = 5,
            upBytes = 262_144,
            upCutS = 5,
            throughputEveryS = 300,
            hardCapBytesPerHour = 18_000_000,
        )

        val DETAILED = BudgetParams(
            profile = BudgetProfile.DETAILED,
            probeEveryS = 10,
            probeTimeoutS = 3,
            downBytes = 4_194_304,
            downCutS = 8,
            upBytes = 1_048_576,
            upCutS = 8,
            throughputEveryS = 240,
            hardCapBytesPerHour = 80_000_000,
        )

        /** params.json "throughput_when_roaming": the default of the rider's setting. */
        const val THROUGHPUT_WHEN_ROAMING_DEFAULT = false

        fun of(profile: BudgetProfile): BudgetParams = when (profile) {
            BudgetProfile.LIGHT -> LIGHT
            BudgetProfile.DETAILED -> DETAILED
        }
    }
}
