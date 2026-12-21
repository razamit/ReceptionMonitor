package com.rzailabs.receptionmonitor.recorder.radio

import com.rzailabs.receptionmonitor.recorder.FakeClock
import com.rzailabs.receptionmonitor.recorder.ManualClock
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

class CellInfoPacerTest {

    private val port = FakeTelephonyPort()

    private fun cells(pci: Int) = CellResult.Cells(listOf(Cells.lte(0, pci = pci)))
    private fun CellSet?.pci() = this?.cells?.single()?.pci

    @Test
    fun answeredAtOnceGivesOneRequestPerTick() = runTest {
        val clock = FakeClock(testScheduler)
        val pacer = CellInfoPacer(port, clock)
        port.immediate = cells(1)
        repeat(5) {
            assertEquals(1, pacer.fresh(1).pci())
            advanceTimeBy(5_000)
        }
        assertEquals(5, port.requests.get())
        assertEquals(5L, pacer.answers)
    }

    @Test
    fun waitsForALateAnswerUpToTheLimit() = runTest {
        val clock = FakeClock(testScheduler)
        val pacer = CellInfoPacer(port, clock)
        val result = async { pacer.fresh(1) }
        advanceTimeBy(1_000)
        port.answerNext(cells(7))
        runCurrent()
        assertEquals(7, result.await().pci())
        assertEquals(1_000L, testScheduler.currentTime)
    }

    @Test
    fun noAnswerInTimeGivesTheNewestKnownAndNoSecondRequest() = runTest {
        val clock = FakeClock(testScheduler)
        val pacer = CellInfoPacer(port, clock)
        port.immediate = cells(1)
        pacer.fresh(1)
        port.immediate = null
        advanceTimeBy(5_000)

        val start = testScheduler.currentTime
        assertEquals("waited, then the older set", 1, pacer.fresh(1).pci())
        assertEquals(1_500L, testScheduler.currentTime - start)
        assertEquals(2, port.requests.get())

        advanceTimeBy(5_000)
        assertEquals(1, pacer.fresh(1).pci())
        assertEquals("still in flight: no new request", 2, port.requests.get())

        port.answerNext(cells(2))
        advanceTimeBy(5_000)
        port.immediate = cells(3)
        assertEquals("the late answer was kept; a new request went out", 3, pacer.fresh(1).pci())
        assertEquals(3, port.requests.get())
    }

    @Test
    fun aRequestUnansweredForTenSecondsIsLost() = runTest {
        val clock = FakeClock(testScheduler)
        val pacer = CellInfoPacer(port, clock)
        assertNull(pacer.fresh(1))
        advanceTimeBy(4_000)
        pacer.fresh(1)
        assertEquals(1, port.requests.get())
        advanceTimeBy(6_000)
        pacer.fresh(1)
        assertEquals("10 s after the first, a new one", 2, port.requests.get())
    }

    @Test
    fun requestsAreSpacedByTheMinimumInterval() = runTest {
        val clock = FakeClock(testScheduler)
        val pacer = CellInfoPacer(port, clock)
        port.immediate = cells(1)
        pacer.fresh(1)
        advanceTimeBy(3_999)
        pacer.fresh(1)
        assertEquals(1, port.requests.get())
        advanceTimeBy(1)
        pacer.fresh(1)
        assertEquals(2, port.requests.get())
    }

    @Test
    fun anOlderAnswerNeverReplacesANewerOne() = runTest {
        val clock = FakeClock(testScheduler)
        val pacer = CellInfoPacer(port, clock)
        pacer.fresh(1)
        advanceTimeBy(10_000)
        pacer.fresh(1)
        assertEquals(2, port.pending.size)
        val second = port.pending[1]
        val first = port.pending[0]
        second(cells(2))
        first(cells(1))
        advanceTimeBy(4_000)
        port.immediate = null
        assertEquals(2, pacer.fresh(1).pci())
    }

    @Test
    fun answersFromBeforeAResetAreDropped() = runTest {
        val clock = FakeClock(testScheduler)
        val pacer = CellInfoPacer(port, clock)
        val waiting = async { pacer.fresh(1) }
        runCurrent()
        pacer.reset()
        assertNull("reset releases the waiting tick", waiting.await())
        port.answerNext(cells(9))
        port.immediate = cells(4)
        assertEquals("a reset also lifts the spacing", 4, pacer.fresh(2).pci())
        assertEquals(listOf(1, 2), port.requestSubs.toList())
    }

    @Test
    fun aThrowingPortCountsAsAFailure() = runTest {
        val clock = FakeClock(testScheduler)
        val pacer = CellInfoPacer(port, clock)
        port.immediate = cells(1)
        pacer.fresh(1)
        advanceTimeBy(5_000)
        port.throwOnRequest = SecurityException("location revoked")
        assertEquals(1, pacer.fresh(1).pci())
        assertEquals(1L, pacer.failures)
        assertEquals("no wait after a failure", 5_000L, testScheduler.currentTime)
        port.throwOnRequest = null
        port.immediate = CellResult.Failed("MODEM_ERROR")
        advanceTimeBy(5_000)
        assertEquals(1, pacer.fresh(1).pci())
        assertEquals(2L, pacer.failures)
    }

    @Test
    fun answersFromOtherThreadsWhileTicksRun() {
        // Real threads: ticks on this thread, answers from a pool, the clock moved by hand.
        val clock = ManualClock()
        val pacer = CellInfoPacer(port, clock, RadioSamplerConfig(cellWaitMs = 1, minRequestIntervalMs = 0, lostAfterMs = 20))
        val pool = Executors.newFixedThreadPool(4)
        val stop = AtomicBoolean(false)
        val answered = CountDownLatch(4)
        repeat(4) {
            pool.execute {
                var n = 0
                while (!stop.get()) {
                    // A snapshot iterator: firstOrNull() on a list that shrinks meanwhile can throw.
                    val next = port.pending.iterator().let { if (it.hasNext()) it.next() else null }
                    if (next != null && port.pending.remove(next)) next(cells(n++ % 1000))
                }
                answered.countDown()
            }
        }
        runBlocking {
            repeat(2_000) { i ->
                clock.elapsed += 7
                pacer.fresh(1)
                if (i % 97 == 0) pacer.reset()
            }
        }
        stop.set(true)
        assertTrue(answered.await(5, TimeUnit.SECONDS))
        pool.shutdown()
        assertTrue("requests ${port.requests.get()}", port.requests.get() in 1..2_000)
        assertTrue(pacer.answers <= port.requests.get())
    }

    @Test
    fun aWaitingTickSeesTheAnswerThatReleasedIt() = runTest {
        val clock = FakeClock(testScheduler)
        val pacer = CellInfoPacer(port, clock)
        val tick = async { pacer.fresh(1) }
        runCurrent()
        val answer = cells(5)
        port.answerNext(answer)
        assertSame(answer.cells, tick.await()!!.cells)
    }
}
