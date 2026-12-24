package com.rzailabs.receptionmonitor.upload

import java.io.IOException
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.delay
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.currentTime
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** When the retry inside the process writes, and when it does not. Virtual time. */
@OptIn(ExperimentalCoroutinesApi::class)
class UnsavedRetryTest {
    private var unsaved = false
    private var fails: Exception? = IOException("disk full")
    /** The virtual second of every try. */
    private val tries = mutableListOf<Long>()

    private fun TestScope.retry() = UnsavedRetry(backgroundScope, { unsaved }) {
        tries += currentTime / 1000
        fails?.let { throw it }
        unsaved = false
    }

    private fun TestScope.pass(seconds: Long) {
        advanceTimeBy(seconds * 1000)
        runCurrent()
    }

    @Test
    fun theWaitDoublesFromFiveSecondsToAMinute() = runTest {
        val retry = retry()
        unsaved = true
        retry.ask()
        pass(255)
        assertEquals(listOf(5L, 15, 35, 75, 135, 195, 255), tries)
        pass(3_600)
        assertEquals("one a minute, for as long as the disk stays full", 7 + 60, tries.size)
    }

    @Test
    fun itStopsOnceSavedAndStartsAgainWithTheNextFailure() = runTest {
        val retry = retry()
        unsaved = true
        retry.ask()
        pass(20)
        fails = null
        pass(20)
        assertEquals(listOf(5L, 15, 35), tries)
        pass(86_400)
        assertEquals("nothing is unsaved", 3, tries.size)

        tries.clear()
        val start = currentTime / 1000
        fails = IOException("disk full")
        unsaved = true
        retry.ask()
        pass(20)
        assertEquals("from the short wait again", listOf(start + 5, start + 15), tries)
    }

    @Test
    fun itDoesNothingWhileNothingIsUnsaved() = runTest {
        val retry = retry()
        retry.ask()
        pass(3_600)
        assertTrue(tries.isEmpty())
    }

    /** The rider switched on again before the first try, and that is saved. */
    @Test
    fun itDoesNotWriteWhenTheRiderSettledItMeanwhile() = runTest {
        val retry = retry()
        unsaved = true
        retry.ask()
        pass(3)
        unsaved = false
        pass(3_600)
        assertTrue(tries.isEmpty())
    }

    @Test
    fun askingDuringAWaitTriesAtOnceAndOnlyOnce() = runTest {
        val retry = retry()
        unsaved = true
        retry.ask()
        pass(80)
        tries.clear()
        repeat(5) { retry.ask() }
        pass(4)
        assertEquals(listOf(80L), tries)
        pass(1)
        assertEquals("and the waits start over", listOf(80L, 85), tries)
    }

    /** A slow disk: the rider leaves the app while a try is still writing. */
    @Test
    fun askingDuringATryIsNotLost() = runTest {
        val retry = UnsavedRetry(backgroundScope, { unsaved }) {
            tries += currentTime / 1000
            delay(3_000)
            throw IOException("disk full")
        }
        unsaved = true
        retry.ask()
        pass(6)
        retry.ask()
        pass(3)
        assertEquals(listOf(5L, 8), tries)
    }

    /** The database can fail too, when the rides of a withdrawal are dropped. */
    @Test
    fun anyFailureKeepsItGoing() = runTest {
        val retry = retry()
        fails = IllegalStateException("database")
        unsaved = true
        retry.ask()
        pass(20)
        fails = null
        pass(20)
        assertEquals(listOf(5L, 15, 35), tries)
        assertEquals(false, unsaved)
    }
}
