package com.rzailabs.receptionmonitor.privacy

import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.RawTick
import java.io.File
import java.lang.management.ManagementFactory
import org.junit.Test

/**
 * Review probe (docs/reviews/W11-leg-port-tests, S2a). It asserts nothing; it writes to
 * /tmp/w11rev/s2a/privacy.txt:
 * - how long PhonePrivacy.load() takes (the first call of this JVM, then the next five),
 * - what one filter call on the longest stored real recording (g0007, 3,600 ticks) allocates,
 * - what the filter and keepForUpload answer when that recording's last tick is moved so the
 *   ticks span exactly 18,000,000 ms, one ms more, and 5,100 ms late.
 */
class S2aProbeTest {
    private val out = File(System.getProperty("s2aOut") ?: "/tmp/w11rev/s2a").also { it.mkdirs() }.resolve("privacy.txt")

    private fun say(s: String) = out.appendText(s + "\n")

    @Test
    fun loadTimeAllocationAndTheFiveHourEdge() {
        out.delete()
        val loads = (0 until 6).map {
            val t = System.nanoTime()
            val p = PhonePrivacy.load() ?: error("no bundled files")
            check(p.geomVersion.isNotEmpty())
            (System.nanoTime() - t) / 1_000_000.0
        }
        say("PhonePrivacy.load() ms: first %.1f, next five %s".format(loads[0], loads.drop(1).joinToString(" ") { "%.1f".format(it) }))

        val phone = PhonePrivacy.load()!!
        val case = CaseFiles.read(File(CaseFiles.fixtureDir, "cases/g0007.json"))
        val rec = case.recording
        val ticks = rec.ticks!!
        val t0 = ticks.first().tMs!!
        say("g0007: ${ticks.size} ticks, first t ${t0}, last t ${ticks.last().tMs}, span ${ticks.last().tMs!! - t0}")

        val bean = ManagementFactory.getThreadMXBean() as com.sun.management.ThreadMXBean
        val id = Thread.currentThread().id
        repeat(3) { n ->
            val a = bean.getThreadAllocatedBytes(id)
            val t = System.nanoTime()
            val r = phone.filter.filter(rec)
            val ms = (System.nanoTime() - t) / 1_000_000.0
            val mb = (bean.getThreadAllocatedBytes(id) - a) / 1_048_576.0
            say("filter call ${n + 1} on g0007: %.0f ms, %.1f MB allocated, ok=${r.ok}, rides=${r.rides.map { "${it.fromStation}>${it.toStation}:${it.sampleCount}" }}".format(ms, mb))
        }

        for ((label, lastT) in listOf(
            "as stored" to ticks.last().tMs!!,
            "span exactly 18,000,000" to t0 + 18_000_000L,
            "span 18,000,001" to t0 + 18_000_001L,
            "last tick 5,100 ms late" to ticks.last().tMs!! + 5_100L,
        )) {
            val moved = ticks.dropLast(1) + ticks.last().copy(tMs = lastT)
            val r = phone.filter.filter(rec.copy(ticks = moved))
            val startElapsed = 7_000_000L
            val wall = rec.wallMsAtT0!!
            val raw = moved.mapIndexed { i, t ->
                RawTick(
                    index = i, elapsedMs = startElapsed + t.tMs!!, wallMs = wall + t.tMs,
                    fix = t.fix?.let { f ->
                        RawFix(
                            lat = f.lat!!, lon = f.lon!!, accuracyM = f.accM!!.toFloat(),
                            speedMps = if (f.speedPresent) f.speedMps!!.toFloat() else null,
                            elapsedMs = startElapsed + f.fixTMs!!, wallMs = wall + f.fixTMs, isMock = f.mock!!,
                        )
                    },
                )
            }
            val kept = phone.keepForUpload(raw, startElapsed, wall)
            say("$label: filter ok=${r.ok} error=${r.error} rides=${r.rides.size} samples=${r.rides.sumOf { it.sampleCount }}; " +
                "keepForUpload error=${kept.error} rides=${kept.rides.size} samples=${kept.rides.sumOf { it.sampleCount }}")
        }
    }
}
