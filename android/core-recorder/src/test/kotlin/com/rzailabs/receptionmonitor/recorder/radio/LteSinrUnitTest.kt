package com.rzailabs.receptionmonitor.recorder.radio

import org.junit.Assert.assertEquals
import org.junit.Test

class LteSinrUnitTest {

    @Test
    fun valuesAboveThirtyAreTenthsOfADb() {
        assertEquals(4, LteSinrUnit.toDb(35))
        assertEquals(15, LteSinrUnit.toDb(150))
        assertEquals(30, LteSinrUnit.toDb(300))
        assertEquals(3, LteSinrUnit.toDb(31))
    }

    @Test
    fun valuesUpToThirtyAreWholeDb() {
        assertEquals(30, LteSinrUnit.toDb(30))
        assertEquals(4, LteSinrUnit.toDb(4))
        assertEquals(0, LteSinrUnit.toDb(0))
        assertEquals("negative tenths cannot be told apart", -20, LteSinrUnit.toDb(-20))
    }
}
