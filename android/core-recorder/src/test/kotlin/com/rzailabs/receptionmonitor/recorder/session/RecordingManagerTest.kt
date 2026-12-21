package com.rzailabs.receptionmonitor.recorder.session

import com.rzailabs.receptionmonitor.model.RecordingParams
import com.rzailabs.receptionmonitor.recorder.FakeClock
import com.rzailabs.receptionmonitor.recorder.FakeDevice
import com.rzailabs.receptionmonitor.recorder.FakeLocationSource
import com.rzailabs.receptionmonitor.recorder.FakeRideStore
import com.rzailabs.receptionmonitor.recorder.ManualClock
import com.rzailabs.receptionmonitor.recorder.store.RecordingState
import java.util.concurrent.atomic.AtomicInteger
import kotlin.random.Random
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class RecordingManagerTest {

    private fun manager(scope: CoroutineScope, store: FakeRideStore, clock: com.rzailabs.receptionmonitor.recorder.clock.RecorderClock,
                        params: RecordingParams = RecordingParams.DEFAULT): RecordingManager {
        val ids = AtomicInteger()
        return RecordingManager(
            store = store, clock = clock, scope = scope, params = params,
            sourcesFactory = { TickSources(FakeLocationSource(), FakeDevice()) },
            idFactory = { "rec-${ids.incrementAndGet()}" },
        )
    }

    @Test
    fun startThenStopClosesTheRecording() = runTest {
        val store = FakeRideStore()
        val m = manager(backgroundScope, store, FakeClock(testScheduler))
        val id = m.start()
        runCurrent()
        assertTrue(m.status.value is RecorderStatus.Recording)
        advanceTimeBy(20_000); runCurrent()
        m.stop()
        assertEquals(RecorderStatus.Idle(EndReason.USER), m.status.value)
        val rec = store.recs[id]!!
        assertEquals(RecordingState.RECORDED, rec.state)
        assertEquals(EndReason.USER, rec.endReason)
        assertEquals(5, rec.ticks.size)
        advanceTimeBy(60_000); runCurrent()
        assertEquals("no tick after stop", 5, rec.ticks.size)
        assertTrue(store.violations.isEmpty())
    }

    @Test
    fun secondStartReturnsTheRunningRecording() = runTest {
        val store = FakeRideStore()
        val m = manager(backgroundScope, store, FakeClock(testScheduler))
        val a = m.start()
        val b = m.start()
        assertEquals(a, b)
        assertEquals(1, store.recs.size)
        m.stop()
        m.stop()  // no-op
        assertTrue(store.violations.isEmpty())
    }

    @Test
    fun selfEndGoesIdleWithItsReason() = runTest {
        val store = FakeRideStore()
        val m = manager(backgroundScope, store, FakeClock(testScheduler))
        val id = m.start()
        advanceTimeBy(30 * 60_000L); runCurrent()
        assertEquals(RecorderStatus.Idle(EndReason.NO_FIX_FROM_START), m.status.value)
        assertEquals(EndReason.NO_FIX_FROM_START, store.recs[id]!!.endReason)
        val next = m.start()
        assertTrue(next != id)
        m.stop()
    }

    @Test
    fun startClosesARecordingADeadProcessLeftOpen() = runTest {
        val store = FakeRideStore()
        store.createRecording("old", 0, 0)
        val m = manager(backgroundScope, store, FakeClock(testScheduler))
        m.start()
        assertEquals(EndReason.INTERRUPTED, store.recs["old"]!!.endReason)
        m.housekeeping()
        assertEquals("the running one is kept open", RecordingState.RECORDING, store.recs["rec-1"]!!.state)
        m.stop()
    }

    @Test
    fun stopDuringASlowTickWriteEndsAfterIt() = runTest {
        val store = FakeRideStore(appendDelayMs = 3_000)
        val m = manager(backgroundScope, store, FakeClock(testScheduler))
        val id = m.start()
        advanceTimeBy(1_000); runCurrent()   // tick 0 is inside its write
        m.stop()
        assertEquals(RecordingState.RECORDED, store.recs[id]!!.state)
        assertTrue(store.violations.isEmpty())
    }

    /**
     * Real threads: many callers start and stop at random while ticks are written by a
     * slow store. Invariants: never two open recordings, no tick after an end, no
     * second end, ticks in order, and the status ends Idle with everything closed.
     */
    @Test
    fun randomStartStopFromManyThreadsKeepsTheInvariants() = runBlocking {
        val params = RecordingParams.DEFAULT.copy(tickS = 1)
        repeat(20) { round ->
            val store = FakeRideStore(appendDelayMs = 3)
            val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
            val clock = object : com.rzailabs.receptionmonitor.recorder.clock.RecorderClock {
                override fun elapsedMs() = System.nanoTime() / 1_000_000
                override fun wallMs() = System.currentTimeMillis()
            }
            val m = manager(scope, store, clock, params)
            val rnd = Random(round)
            val openMax = AtomicInteger()
            val watcher = scope.launch {
                while (true) {
                    val open = synchronized(store) { store.recs.values.count { it.state == RecordingState.RECORDING } }
                    openMax.accumulateAndGet(open) { a, b -> maxOf(a, b) }
                    delay(1)
                }
            }
            withTimeout(30_000) {
                (0 until 8).map { worker ->
                    async(Dispatchers.Default) {
                        val r = Random(round * 31 + worker)
                        repeat(15) {
                            if (r.nextBoolean()) m.start() else m.stop()
                            delay(r.nextLong(0, 4))
                        }
                    }
                }.awaitAll()
                m.stop()
            }
            watcher.cancel()
            assertEquals("round $round violations", emptyList<String>(), store.violations)
            assertTrue("round $round: two open at once", openMax.get() <= 1)
            assertTrue(store.recs.values.all { it.state == RecordingState.RECORDED })
            assertTrue(m.status.value is RecorderStatus.Idle)
            scope.cancel()
            rnd.nextInt()
        }
    }
}
