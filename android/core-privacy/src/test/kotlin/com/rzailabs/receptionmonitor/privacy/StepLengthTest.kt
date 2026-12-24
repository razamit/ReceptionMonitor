package com.rzailabs.receptionmonitor.privacy

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Test

/**
 * The length of a step over a junction is added up from node to node, as the model does. Here
 * the sum of the two stretches is another double than the model's length, by one last bit.
 */
class StepLengthTest {

    @Test
    fun aStepOverAJunctionHasTheLengthOfTheModel() {
        val bundle = CaseFiles.bundle("2026-12-20.3")
        fun at(line: String, m: Double) = TrackPos(bundle.lines.indexOfFirst { it.id == line }, m)

        val step = TrackGraph(bundle).step(at("petah-tikva", 232.6316300913926), at("east", 37133.274886713145))!!

        assertEquals(5497.356743378248, step.length, 0.0)
        assertNotEquals(5497.356743378248, step.stretches.sumOf { it.length }, 0.0)
    }
}
