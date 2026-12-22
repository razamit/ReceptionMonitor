package com.rzailabs.receptionmonitor.recorder.session

import com.rzailabs.receptionmonitor.model.RecordingParams
import com.rzailabs.receptionmonitor.recorder.FakeClock
import com.rzailabs.receptionmonitor.recorder.FakeDevice
import com.rzailabs.receptionmonitor.recorder.FakeLocationSource
import com.rzailabs.receptionmonitor.recorder.FakeRideStore
import com.rzailabs.receptionmonitor.recorder.ManualClock
import com.rzailabs.receptionmonitor.recorder.store.RecordingOrigin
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
                        params: RecordingParams = RecordingParams.DEFAULT,
                        errors: MutableList<Throwable> = mutableListOf(),
                        sources: () -> TickSources = { TickSources(FakeLocationSource(), FakeDevice()) }): RecordingManager {
        val ids = AtomicInteger()
        return RecordingManager(
            store = store, clock = clock, scope = scope, params = params,
            sourcesFactory = sources,
            idFactory = { "rec-${ids.incrementAndGet()}" },
            onError = { errors += it },
        )
    }

    /** Review W09 should-fix 2: a start cancelled in a slow store write never sticks at Starting. */
    @Test
    fun cancelledStartDoesNotLeaveStarting() = runTest {
        val store = FakeRideStore(createDelayMs = 5_000)
        val m = manager(backgroundScope, store, FakeClock(testScheduler))
        val caller = launch { m.start() }
        advanceTimeBy(1_000); runCurrent()
        assertEquals(RecorderStatus.Starting, m.status.value)
        caller.cancel()
        advanceTimeBy(5_000); runCurrent()
        assertTrue("was ${m.status.value}", m.status.value is RecorderStatus.Recording)
        m.stop(EndReason.SERVICE_DESTROYED)
        assertEquals(RecorderStatus.Idle(EndReason.SERVICE_DESTROYED), m.status.value)
        assertEquals(EndReason.SERVICE_DESTROYED, store.recs.values.single().endReason)
        val next = m.start()
        assertEquals("rec-2", next)
        m.stop()
    }

    /** Review W12 should-fix 4: what the ride header will say is fixed when the recording starts. */
    @Test
    fun everyRecordingKeepsTheOriginOfItsStart() = runTest {
        val store = FakeRideStore()
        var now = RecordingOrigin(consentVersion = 1, appVersion = "0.1.0", osVersion = "15")
        val ids = AtomicInteger()
        val m = RecordingManager(
            store = store, clock = FakeClock(testScheduler), scope = backgroundScope,
            sourcesFactory = { TickSources(FakeLocationSource(), FakeDevice()) },
            idFactory = { "rec-${ids.incrementAndGet()}" }, origin = { now },
        )
        m.start()
        val first = now
        now = RecordingOrigin(consentVersion = 2, appVersion = "0.2.0", osVersion = "16")
        advanceTimeBy(6_000); runCurrent()
        m.stop()
        m.start()
        m.stop()
        assertEquals(listOf(first, now), store.recs.values.map { it.origin })
    }

    /** Review W09 should-fix 3: a store failure while closing is reported, not thrown. */
    @Test
    fun storeFailureOnFinishDoesNotThrow() = runTest {
        val store = FakeRideStore()
        val errors = mutableListOf<Throwable>()
        val m = manager(backgroundScope, store, FakeClock(testScheduler), errors = errors)
        m.start()
        advanceTimeBy(6_000); runCurrent()
        store.finishError = IllegalStateException("disk full")
        m.stop()
        assertEquals(RecorderStatus.Idle(EndReason.USER), m.status.value)
        assertEquals(1, errors.size)
        // The row stays open; the next start closes it as interrupted.
        store.finishError = null
        m.start()
        assertEquals(EndReason.INTERRUPTED, store.recs["rec-1"]!!.endReason)
        m.stop()
    }

    @Test
    fun storeFailureWhenTheSessionEndsByItselfDoesNotThrow() = runTest {
        val store = FakeRideStore()
        val errors = mutableListOf<Throwable>()
        val m = manager(backgroundScope, store, FakeClock(testScheduler), errors = errors)
        m.start()
        store.finishError = IllegalStateException("disk full")
        advanceTimeBy(30 * 60_000L); runCurrent()
        assertEquals(RecorderStatus.Idle(EndReason.NO_FIX_FROM_START), m.status.value)
        assertEquals(1, errors.size)
    }

    /** Review W09 should-fix 5: raw ticks are purged at the end of every recording. */
    @Test
    fun everyRecordingEndPurgesOldTicks() = runTest {
        val store = FakeRideStore()
        val clock = FakeClock(testScheduler)
        val m = manager(backgroundScope, store, clock)
        m.start()
        advanceTimeBy(10_000); runCurrent()
        m.stop()
        assertEquals(listOf(clock.wallMs() - 7 * 86_400_000L), store.purgeCutoffs)
    }

    /** Review W09 should-fix 6: no purge when the phone's date is wrong. */
    @Test
    fun noPurgeWithAnImplausibleOrJumpingWallClock() = runTest {
        val store = FakeRideStore()
        val epoch = ManualClock(elapsed = 1_000, wall = 60_000)
        val m = manager(backgroundScope, store, epoch)
        m.housekeeping()
        assertTrue("1970 clock", store.purgeCutoffs.isEmpty())

        val jumping = ManualClock(elapsed = 1_000, wall = 1_800_000_000_000L)
        val m2 = manager(backgroundScope, store, jumping)
        m2.start()
        jumping.elapsed += 10_000
        jumping.wall += 30L * 86_400_000L  // date set a month ahead during the ride
        m2.stop()
        assertTrue("clock jumped in the ride", store.purgeCutoffs.isEmpty())
        m2.housekeeping()
        assertEquals("housekeeping still trusts a plausible clock", 1, store.purgeCutoffs.size)
    }

    /** W13 start/close hooks: the feed of a recording that ran is started once and closed once. */
    @Test
    fun netTestFeedIsStartedAndClosedWithTheRecording() = runTest {
        val feed = CountingFeed()
        val m = manager(backgroundScope, FakeRideStore(), FakeClock(testScheduler),
            sources = { TickSources(FakeLocationSource(), FakeDevice(), netTests = feed) })
        m.start()
        runCurrent()
        assertEquals(1, feed.starts.get())
        assertEquals(0, feed.closes.get())
        advanceTimeBy(12_000); runCurrent()
        m.stop()
        assertEquals(1, feed.starts.get())
        assertEquals(1, feed.closes.get())
        assertTrue("no poll after close", feed.pollsAfterClose.get() == 0)
    }

    private class CountingFeed : com.rzailabs.receptionmonitor.recorder.readings.NetTestFeed {
        val starts = AtomicInteger()
        val closes = AtomicInteger()
        val pollsAfterClose = AtomicInteger()
        override suspend fun start() { starts.incrementAndGet() }
        override fun takeFinished(): com.rzailabs.receptionmonitor.recorder.readings.NetTestResults {
            if (closes.get() > 0) pollsAfterClose.incrementAndGet()
            return com.rzailabs.receptionmonitor.recorder.readings.NetTestResults()
        }
        override suspend fun close() { closes.incrementAndGet() }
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
