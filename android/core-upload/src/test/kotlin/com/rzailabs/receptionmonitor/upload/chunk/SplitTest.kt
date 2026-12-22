package com.rzailabs.receptionmonitor.upload.chunk

import com.rzailabs.receptionmonitor.model.BudgetProfile
import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.DisplayOverride
import com.rzailabs.receptionmonitor.model.LocSource
import com.rzailabs.receptionmonitor.model.OperatorSource
import com.rzailabs.receptionmonitor.model.Platform
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.RideHeader
import com.rzailabs.receptionmonitor.model.Sample
import com.rzailabs.receptionmonitor.model.Transport
import com.rzailabs.receptionmonitor.upload.TestRides
import kotlin.random.Random
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** The split rule and the payload caps (plan section 5; the W06 chunk rule). */
class SplitTest {
    private val p = TestRides.params

    @Test
    fun everyRideLengthSplitsWithinTheLimitsAndTheServerRule() {
        for (n in 1..p.maxSamplesPerRide) {
            val k = (n + p.maxSamplesPerChunk - 1) / p.maxSamplesPerChunk
            val sizes = ChunkBuilder.split(n, k)
            assertEquals(n, sizes.sum())
            assertTrue(sizes.size <= p.maxChunks)
            assertTrue(sizes.all { it in 1..p.maxSamplesPerChunk })
            assertEquals(sizes.sortedDescending(), sizes)
            assertTrue("n=$n", n <= maxOf(500, 8 * sizes[0]))
        }
    }

    @Test
    fun theFullestRideFitsTheCapsAndValidates() {
        val r = Random(7)
        val samples = List(p.maxSamplesPerRide) { i -> fullSample(i, r) }
        val header = header(samples.size)
        val built = ChunkBuilder(p).cut(samples.map(WireRounding::apply), header, RideKeys.random(), label())
        val ride = (built as ChunkBuilder.Result.Built).ride
        assertTrue(ride.chunkCount <= p.maxChunks)
        ride.chunks.forEach {
            assertTrue(it.size <= p.maxChunkGzipBytes)
            assertTrue(Gzip.decompress(it).size <= p.maxChunkJsonBytes)
            assertEquals(emptyList<String>(), TestRides.schemaErrors("chunk", it))
        }
        val counts = ride.chunks.map { TestRides.json(it).getValue("samples").jsonArray.size }
        assertEquals(p.maxSamplesPerRide, counts.sum())
        assertEquals(counts.indices.toList(), ride.chunks.map { TestRides.json(it).getValue("seq").jsonPrimitive.int })
    }

    @Test
    fun aChunkOverTheGzipCapIsCutIntoMoreChunks() {
        val small = p.copy(maxChunkGzipBytes = 20_000)
        val r = Random(3)
        val samples = List(900) { i -> fullSample(i, r) }.map(WireRounding::apply)
        val built = ChunkBuilder(small).cut(samples, header(samples.size), RideKeys.random(), label())
        val ride = (built as ChunkBuilder.Result.Built).ride
        assertTrue(ride.chunkCount > 2)
        assertTrue(ride.chunks.all { it.size <= 20_000 })
        val tiny = p.copy(maxChunkGzipBytes = 500)
        assertEquals(ChunkBuilder.Result.Refused(ChunkBuilder.TOO_LARGE), ChunkBuilder(tiny).cut(samples, header(samples.size), RideKeys.random(), label()))
    }

    @Test
    fun roundingKeepsFewDecimals() {
        val s = WireRounding.apply(fullSample(1, Random(1)).copy(accuracyM = 12.3f.toDouble(), latencyMs = 84.123456))
        assertEquals(12.3, s.accuracyM!!, 0.0)
        assertEquals(84.1, s.latencyMs!!, 0.0)
    }

    private fun label() = RideLabel(0, "a", "b", "2026-12-22T08:00:00+02:00", 0)

    private fun header(n: Int) = RideHeader(
        geomVersion = "2026-12-20.2", platform = Platform.ANDROID, appVersion = "0.1.0", osVersion = "16",
        filterVersion = 1, budgetProfile = BudgetProfile.DETAILED, consentVersion = 1, deviceMaker = "samsung",
        deviceModel = "SM-S921B", operatorMccmnc = "42502", operatorName = "Cellcom", operatorSource = OperatorSource.API,
        simMccmnc = "42502", roaming = false, multiSim = true, startedHour = "2026-12-22T08:00:00+02:00",
        durationS = (n - 1) * 5, sampleCount = n, testBytesDown = 123_456_789, testBytesUp = 12_345_678,
        lateralP50M = 6.5, lateralP90M = 12.25,
    )

    /** Every field set, values at full width, as W07's fullest chunk probe. */
    private fun fullSample(i: Int, r: Random) = Sample(
        tOffsetS = i * 5, lat = 32.0 + r.nextInt(100_000) / 100_000.0, lon = 34.8 + r.nextInt(100_000) / 100_000.0,
        locSource = LocSource.GPS, accuracyM = r.nextDouble() * 49, speedMps = r.nextDouble() * 60,
        rat = Rat.NR, inService = true, dataState = DataState.CONNECTED, transport = Transport.CELLULAR,
        displayOverride = DisplayOverride.NR_NSA, rsrp = -140 + r.nextInt(97), rsrq = -20 + r.nextInt(17),
        rssi = -113 + r.nextInt(62), sinr = -23 + r.nextInt(63), cqi = r.nextInt(16), timingAdvance = r.nextInt(1283),
        nrSsRsrp = -140 + r.nextInt(97), nrSsRsrq = -20 + r.nextInt(17), nrSsSinr = -23 + r.nextInt(63),
        pci = r.nextInt(504), tac = r.nextInt(65_535), arfcn = r.nextInt(65_535), band = 1 + r.nextInt(70),
        bandwidthKhz = 20_000, neighbourCount = r.nextInt(30), cellInfoAgeMs = r.nextInt(30_000),
        cellId = r.nextLong(268_435_455L), latencyMs = r.nextDouble() * 3000, probeOk = true,
        connReused = false, connectMs = r.nextDouble() * 3000, colo = "TLV", asnGroup = "cellcom",
        downKbps = r.nextDouble() * 100_000, downBytes = r.nextInt(5_000_000), downMs = r.nextInt(30_000),
        upKbps = r.nextDouble() * 50_000, upBytes = r.nextInt(1_000_000), upMs = r.nextInt(30_000),
        batteryPct = r.nextInt(101), charging = true, screenOn = false,
    )
}
