package com.rzailabs.receptionmonitor.privacy

import java.io.File
import org.junit.Assume.assumeTrue
import org.junit.Test

/**
 * Review probe (docs/reviews/W11-leg-port-tests): runs the port on every case file of the
 * folder in PROBE_DIR and writes its result to `out/<case>.json` there, with the broken
 * invariants and non-interference properties in `props`. It compares with nothing.
 */
class ProbeTest {
    @Test
    fun dumpThePortsResults() {
        val dir = System.getProperty("probeDir")?.let(::File)
        assumeTrue("PROBE_DIR not set", dir != null && dir.isDirectory)
        val out = File(dir, "out").also { it.mkdirs() }
        val files = dir!!.listFiles { f -> f.name.endsWith(".json") }!!.sorted()
        val props = System.getProperty("probeProps") != "0"
        for ((i, f) in files.withIndex()) {
            val case = CaseFiles.read(f)
            val filter = CaseFiles.filter(case.geometry)
            val res = filter.filter(case.recording)
            val bad = if (props) Invariants.check(case, filter) + NonInterference.check(case, filter, 1000L + i) else emptyList()
            File(out, f.name).writeText(json(res, bad))
        }
        println("probe: ${files.size} cases")
    }

    private fun q(s: String) = "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\""

    private fun json(r: FilterResult, bad: List<String>): String {
        val legs = r.legs.joinToString(",") { l ->
            val f7 = listOfNotNull(
                l.f7Start?.let { ",\"f7_start\":{\"station\":${q(it.station)},\"mode\":${q(it.mode)}}" },
                l.f7End?.let { ",\"f7_end\":{\"station\":${q(it.station)},\"mode\":${q(it.mode)}}" },
            ).joinToString("")
            "{\"first_tick\":${l.firstTick},\"last_tick\":${l.lastTick},\"outcome\":${q(l.outcome.wire)}$f7}"
        }
        val rides = r.rides.joinToString(",\n") { ride ->
            val samples = ride.samples.joinToString(",\n") { s ->
                "[${s.tick},${s.tOffsetS},${s.lat},${s.lon},${q(s.locSource.wire)},${q(s.line)},${s.m},${s.accuracyM},${s.speedMps}]"
            }
            "{\"from_station\":${q(ride.fromStation)},\"to_station\":${q(ride.toStation)},\"started_hour\":${q(ride.startedHour)}," +
                "\"duration_s\":${ride.durationS},\"sample_count\":${ride.sampleCount},\"samples\":[\n$samples\n]}"
        }
        val status = if (r.ok) "ok" else "error"
        val err = r.error?.let { ",\"error\":${q(it)}" } ?: ""
        return "{\"status\":${q(status)}$err,\"props\":[${bad.joinToString(",") { q(it) }}],\"legs\":[$legs],\"rides\":[\n$rides\n]}\n"
    }
}
