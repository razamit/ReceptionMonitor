package com.rzailabs.receptionmonitor.nettest.schedule

import org.junit.Assert.assertEquals
import org.junit.Test

class ThroughputPolicyTest {
    private val strict = ThroughputPolicy(batteryStopTestsPct = 20, allowWhenRoaming = false)
    private val roamer = ThroughputPolicy(batteryStopTestsPct = 20, allowWhenRoaming = true)

    @Test
    fun batteryUnderTheLimitSkipsUnlessCharging() {
        assertEquals(ThroughputDecision.SKIP_BATTERY, strict.decide(19, false, false, true))
        assertEquals(ThroughputDecision.SKIP_BATTERY, strict.decide(19, null, false, true))
        assertEquals(ThroughputDecision.RUN, strict.decide(19, true, false, true))
        assertEquals(ThroughputDecision.RUN, strict.decide(20, false, false, true))
        assertEquals(ThroughputDecision.SKIP_BATTERY, roamer.decide(5, false, true, true))
    }

    @Test
    fun roamingSkipsUnlessAllowed() {
        assertEquals(ThroughputDecision.SKIP_ROAMING, strict.decide(80, false, true, true))
        assertEquals(ThroughputDecision.RUN, roamer.decide(80, false, true, true))
    }

    @Test
    fun noRoomInTheBudgetSkips() {
        assertEquals(ThroughputDecision.SKIP_BUDGET, strict.decide(80, false, false, false))
        assertEquals(ThroughputDecision.SKIP_BATTERY, strict.decide(10, false, false, false))
    }

    @Test
    fun unknownValuesDoNotSkip() {
        assertEquals(ThroughputDecision.RUN, strict.decide(null, null, null, true))
    }
}
