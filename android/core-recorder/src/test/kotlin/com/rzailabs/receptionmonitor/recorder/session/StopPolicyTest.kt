package com.rzailabs.receptionmonitor.recorder.session

import com.rzailabs.receptionmonitor.model.DeviceReading
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class StopPolicyTest {
    private val policy = StopPolicy()
    private val start = 10_000L
    private val ok = DeviceReading(batteryPct = 50, charging = false)
    private fun min(m: Int) = m * 60_000L

    @Test fun keepsRunningNormally() = assertNull(policy.check(start, start + min(10), start + min(9), ok))

    @Test fun noFixFromStartEndsAtExactly30Min() {
        assertNull(policy.check(start, start + min(30) - 1, null, ok))
        assertEquals(EndReason.NO_FIX_FROM_START, policy.check(start, start + min(30), null, ok))
    }

    @Test fun noFixAfterFixEndsAt15MinAfterLastOnTrackFix() {
        val last = start + min(40)
        assertNull(policy.check(start, last + min(15) - 1, last, ok))
        assertEquals(EndReason.NO_FIX_AFTER_FIX, policy.check(start, last + min(15), last, ok))
    }

    @Test fun aFixKeepsALongStartAlive() =
        assertNull(policy.check(start, start + min(35), start + min(29), ok))

    @Test fun maxDurationAt5Hours() {
        assertNull(policy.check(start, start + min(300) - 1, start + min(299), ok))
        assertEquals(EndReason.MAX_DURATION, policy.check(start, start + min(300), start + min(300), ok))
    }

    @Test fun reachedMaxDurationIsTrueFromExactly5Hours() {
        assertFalse(policy.reachedMaxDuration(start, start + min(300) - 1))
        assertTrue(policy.reachedMaxDuration(start, start + min(300)))
    }

    @Test fun lowBatteryUnder10UnlessCharging() {
        assertNull(policy.check(start, start + 1, start, DeviceReading(batteryPct = 10, charging = false)))
        assertEquals(EndReason.LOW_BATTERY, policy.check(start, start + 1, start, DeviceReading(batteryPct = 9, charging = false)))
        assertNull(policy.check(start, start + 1, start, DeviceReading(batteryPct = 9, charging = true)))
        assertNull(policy.check(start, start + 1, start, DeviceReading(batteryPct = null)))
        assertNull(policy.check(start, start + 1, start, null))
    }
}
