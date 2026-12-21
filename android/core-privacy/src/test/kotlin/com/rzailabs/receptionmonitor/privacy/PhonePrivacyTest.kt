package com.rzailabs.receptionmonitor.privacy

import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.RawTick
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The bundled files, the corridor judge for the end rules, and the raw tick adapter. */
class PhonePrivacyTest {
    private val phone = PhonePrivacy.load() ?: error("bundled privacy files missing")

    @Test
    fun bundledFilesAreTheLatestGeometryAndParams() {
        val latest = File(CaseFiles.schemaDir, "geometry/LATEST").readText().trim()
        assertEquals(latest, phone.geomVersion)
        assertEquals(CaseFiles.params, phone.params)
        assertEquals(CaseFiles.bundle(latest).lines.size, phone.bundle.lines.size)
    }

    @Test
    fun judgeAcceptsOnlyUsableFixesInTheCorridor() {
        val j = phone.corridorJudge
        val coast = phone.bundle.lines.first { it.id == "coast" }
        val (lat, lon) = coast.lat[200] to coast.lon[200]
        assertTrue(j.isOnTrack(lat, lon, 10.0, false))
        assertFalse(j.isOnTrack(lat, lon, 60.0, false))
        assertFalse(j.isOnTrack(lat, lon, 10.0, true))
        assertFalse(j.isOnTrack(lat, lon, null, false))
        assertFalse(j.isOnTrack(lat, lon - 0.05, 10.0, false)) // about 5 km west, in the sea
        // Above the long a1 tunnel, far from its portals: no fix, so not on track.
        val a1 = phone.bundle.lineIndex("a1")
        val deep = phone.bundle.pointAt(TrackPos(a1, 43000.0))
        assertFalse(j.isOnTrack(deep[0], deep[1], 10.0, false))
    }

    @Test
    fun rawTicksGiveTheSameResultAsTheFixture() {
        val dir = File(CaseFiles.fixtureDir, "cases")
        val cases = dir.listFiles()!!.sorted().filter { it.name.startsWith("g") }.map { CaseFiles.read(it) }
            .filter { it.expected.toString().contains("\"kept\"") }.take(5)
        assertEquals(5, cases.size)
        for (case in cases) {
            val startElapsed = 7_000_000L
            val startWall = case.recording.wallMsAtT0!!
            val raw = case.recording.ticks!!.mapIndexed { i, t ->
                RawTick(
                    index = i,
                    elapsedMs = startElapsed + t.tMs!!,
                    wallMs = startWall + t.tMs,
                    fix = t.fix?.let { f ->
                        RawFix(
                            lat = f.lat!!, lon = f.lon!!, accuracyM = f.accM!!.toFloat(),
                            speedMps = if (f.speedPresent) f.speedMps!!.toFloat() else null,
                            elapsedMs = startElapsed + f.fixTMs!!, wallMs = startWall + f.fixTMs, isMock = f.mock!!,
                        )
                    },
                )
            }
            val rec = RawRecordingAdapter.toRecording(raw, startElapsed, startWall, phone.filterVersion, case.recording.geomVersion!!)
            val got = CaseFiles.filter(case.geometry).filter(rec)
            // Accuracy and speed pass through a Float, so compare everything else exactly.
            val diff = CaseComparison.compare(got, case.expected).filterNot { it.contains(" sample ") }
            assertEquals(case.id, emptyList<String>(), diff)
            assertEquals(case.id, CaseFiles.filter(case.geometry).filter(case.recording).rides.map { it.samples.map { s -> s.tick } },
                got.rides.map { it.samples.map { s -> s.tick } })
        }
    }

    @Test
    fun aFixWithoutAccuracyBecomesATickWithoutAFix() {
        val raw = listOf(
            RawTick(0, 1000, 5000, RawFix(32.0, 34.8, accuracyM = null, elapsedMs = 900, wallMs = 4900)),
            RawTick(1, 6000, 10000, RawFix(32.0, 34.8, accuracyM = 5f, speedMps = null, elapsedMs = 5900, wallMs = 9900)),
        )
        val rec = RawRecordingAdapter.toRecording(raw, 1000, 5000, 1, "x")
        assertEquals(listOf(0L, 5000L), rec.ticks!!.map { it.tMs })
        assertEquals(null, rec.ticks!![0].fix)
        val fx = rec.ticks!![1].fix!!
        assertEquals(4900L, fx.fixTMs)
        assertFalse(fx.speedPresent)
        assertEquals(5000L, rec.wallMsAtT0)
    }
}
