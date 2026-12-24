package com.rzailabs.receptionmonitor.privacy

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * F5 rule 1, a tie that goes on after G's last fix: the earliest of the tied fixes wins, and
 * then the later of it and G's last fix. In every stored `e-turntie-*` case "the latest fix
 * wins" gives the same legs; here it would give the way in the first fast fix of the way back.
 */
class ReversalTieTest {

    @Test
    fun aTiedFixOfTheWayBackDoesNotMoveTheSplit() {
        val case = CaseFiles.read(File(CaseFiles.fixtureDir, "cases/e-turntie-nahariya.json"))
        val wayIn = case.recording.ticks!!.take(LAST_OF_WAY_IN + 1) // ends with fast fixes past the line's end
        val pastTheEnd = wayIn.last().fix!!
        val fixes = wayIn.map { it.fix } +
            List(2) { pastTheEnd.copy(speedMps = 3.0) } + // stands there
            List(2) { pastTheEnd } + // fast, still at the line's end: the first fixes of the way back
            (LAST_OF_WAY_IN - 2 downTo FIRST_MOVING).map { wayIn[it].fix }
        val ticks = fixes.mapIndexed { i, fix -> FilterTick(i * 5000L, fix?.copy(fixTMs = i * 5000L)) }

        val got = CaseFiles.filter(case.geometry).filter(case.recording.copy(ticks = ticks))

        assertEquals(listOf(FIRST_MOVING to LAST_OF_WAY_IN, 181 to ticks.lastIndex), got.legs.map { it.firstTick to it.lastTick })
    }

    private companion object {
        const val FIRST_MOVING = 6
        const val LAST_OF_WAY_IN = 178
    }
}
