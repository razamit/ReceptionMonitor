package com.rzailabs.receptionmonitor.upload.chunk

import com.rzailabs.receptionmonitor.privacy.KeptRide
import com.rzailabs.receptionmonitor.privacy.KeptRides
import com.rzailabs.receptionmonitor.privacy.KeptSample
import com.rzailabs.receptionmonitor.upload.queue.UploadQueue
import java.lang.reflect.Modifier
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * S1 by type design: a [KeptRide] comes only from the privacy filter, a [PreparedRide]
 * only from [ChunkBuilder], and the queue takes nothing else that it could send.
 * Kotlin `internal` and `private` stop other modules at compile time; these checks make
 * sure no public JVM constructor or factory opens a way around it.
 */
class TypeDesignTest {

    /**
     * Public constructors a source file could call. Kotlin adds a synthetic one (with a
     * DefaultConstructorMarker) so the companion can reach the private constructor; javac
     * and kotlinc refuse to call synthetic members, so it does not count.
     */
    private fun publicConstructors(c: Class<*>) = c.constructors.filter { Modifier.isPublic(it.modifiers) && !it.isSynthetic }

    /** Public static or companion methods returning [c] whose name is not mangled by `internal`. */
    private fun publicFactories(c: Class<*>): List<String> {
        val holders = listOfNotNull(c, c.declaredClasses.firstOrNull { it.simpleName == "Companion" })
        return holders.flatMap { h -> h.methods.toList() }
            .filter { it.returnType == c && Modifier.isPublic(it.modifiers) && !it.isSynthetic && !it.name.contains('$') }
            .map { it.name }
    }

    @Test
    fun filterOutputTypesCannotBeMadeOutsideCorePrivacy() {
        for (c in listOf(KeptRide::class.java, KeptSample::class.java, KeptRides::class.java)) {
            assertEquals("${c.simpleName} constructors", emptyList<Any>(), publicConstructors(c))
            assertEquals("${c.simpleName} factories", emptyList<String>(), publicFactories(c))
        }
    }

    @Test
    fun preparedRidesCannotBeMadeOutsideTheBuilder() {
        assertEquals(emptyList<Any>(), publicConstructors(PreparedRide::class.java))
        assertEquals(emptyList<String>(), publicFactories(PreparedRide::class.java))
    }

    @Test
    fun theBuilderTakesOnlyKeptRidesAndTheQueueOnlyPreparedRides() {
        val build = ChunkBuilder::class.java.methods.filter { it.name == "build" }
        assertEquals(1, build.size)
        assertEquals(KeptRide::class.java, build[0].parameterTypes[0])
        // No public method of the builder or the queue takes raw ticks, samples, positions or bytes.
        val forbidden = setOf("RawTick", "RawFix", "Sample", "RideSample", "FilteredRide", "FilterResult",
            "PlacedPosition", "ChunkRequest", "byte[]", "List")
        for (c in listOf(ChunkBuilder::class.java, UploadQueue::class.java)) {
            for (m in c.methods.filter { Modifier.isPublic(it.modifiers) && !it.name.contains('$') }) {
                val bad = m.parameterTypes.map { it.simpleName }.filter { it in forbidden }
                assertTrue("${c.simpleName}.${m.name} takes $bad", bad.isEmpty())
            }
        }
        val enqueue = UploadQueue::class.java.methods.first { it.name == "enqueue" }
        assertEquals(PreparedRide::class.java, enqueue.parameterTypes[0])
    }
}
