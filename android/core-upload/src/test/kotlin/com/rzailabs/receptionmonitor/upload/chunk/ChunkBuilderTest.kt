package com.rzailabs.receptionmonitor.upload.chunk

import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.RadioReading
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.TickReadings
import com.rzailabs.receptionmonitor.model.Transport
import com.rzailabs.receptionmonitor.privacy.KeptRides
import com.rzailabs.receptionmonitor.privacy.PrivacyFilter
import com.rzailabs.receptionmonitor.privacy.RawRecordingAdapter
import com.rzailabs.receptionmonitor.upload.TestRecording
import com.rzailabs.receptionmonitor.upload.TestRides
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.double
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** S1: what the chunk builder sends is the filter's output and nothing else. */
class ChunkBuilderTest {
    private val builder = ChunkBuilder(TestRides.params)
    private val keys = RideKeys("6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f10", "A".repeat(43))
    private val case = "e-grid-break-012"

    private fun kept(filter: PrivacyFilter, rec: TestRecording): KeptRides =
        filter.keepForUpload(rec.ticks, rec.startElapsedMs, rec.startWallMs)

    private fun built(r: ChunkBuilder.Result): PreparedRide = (r as? ChunkBuilder.Result.Built)?.ride ?: error("refused: $r")

    private fun samplesOf(p: PreparedRide) = p.chunks.flatMap { TestRides.json(it).getValue("samples").jsonArray.map { s -> s.jsonObject } }

    @Test
    fun chunksCarryExactlyTheFilterSamples() {
        val (filter, rec) = TestRides.fromCase(case)
        val expected = filter.filter(
            RawRecordingAdapter.toRecording(rec.ticks, rec.startElapsedMs, rec.startWallMs, 1, "2026-12-20.2"),
        )
        val rides = kept(filter, rec).rides
        assertEquals(2, rides.size)
        rides.forEachIndexed { i, ride ->
            val want = expected.rides[i]
            val p = built(builder.build(ride, TestRides.ctx, keys))
            val sent = samplesOf(p)
            assertEquals(want.sampleCount, sent.size)
            sent.zip(want.samples).forEach { (s, w) ->
                assertEquals(w.lat, s.getValue("lat").jsonPrimitive.double, 0.0)
                assertEquals(w.lon, s.getValue("lon").jsonPrimitive.double, 0.0)
                assertEquals(w.tOffsetS.toInt(), s.getValue("t_offset_s").jsonPrimitive.int)
                assertEquals(w.locSource.wire, s.getValue("loc_source").jsonPrimitive.content)
            }
            val header = TestRides.json(p.chunks[0]).getValue("ride").jsonObject
            assertEquals(want.startedHour, header.getValue("started_hour").jsonPrimitive.content)
            assertEquals(want.durationS.toInt(), header.getValue("duration_s").jsonPrimitive.int)
            assertEquals(sent.size, header.getValue("sample_count").jsonPrimitive.int)
            assertEquals("42502", header.getValue("operator_mccmnc").jsonPrimitive.content)
            // Raw positions of the recording never appear: every sent point is a snapped one.
            val raw = rec.ticks.mapNotNull { it.fix }.map { it.lat to it.lon }.toSet()
            assertTrue(sent.none { (it.getValue("lat").jsonPrimitive.double to it.getValue("lon").jsonPrimitive.double) in raw })
        }
    }

    @Test
    fun everyBodyMatchesTheSchema() {
        val (filter, rec) = TestRides.fromCase(case)
        for (ride in kept(filter, rec).rides) {
            val p = built(builder.build(ride, TestRides.ctx))
            p.chunks.forEach { assertEquals(emptyList<String>(), TestRides.schemaErrors("chunk", it)) }
            assertEquals(emptyList<String>(), TestRides.schemaErrors("finish", p.finish))
            assertEquals(emptyList<String>(), TestRides.schemaErrors("delete", p.delete))
            val finish = TestRides.json(p.finish)
            assertEquals(p.chunkCount, finish.getValue("chunk_count").jsonPrimitive.int)
            assertEquals(p.sampleCount, finish.getValue("sample_count").jsonPrimitive.int)
        }
    }

    @Test
    fun readingsOutsideTheKeptLegsDoNotChangeOneByte() {
        val (filter, rec) = TestRides.fromCase(case)
        val keptTicks = TestRides.filter("2026-12-20.2").filter(
            RawRecordingAdapter.toRecording(rec.ticks, rec.startElapsedMs, rec.startWallMs, 1, "2026-12-20.2"),
        ).rides.flatMap { r -> r.samples.map { it.tick } }.toSet()
        val (_, other) = TestRides.fromCase(case) { i ->
            if (i in keptTicks) TestRides.readingsFor(i) else TestRides.readingsFor(i + 1000, mccmnc = "42501")
        }
        val a = kept(filter, rec).rides.map { built(builder.build(it, TestRides.ctx, keys)) }
        val b = kept(filter, other).rides.map { built(builder.build(it, TestRides.ctx, keys)) }
        assertEquals(a.size, b.size)
        a.zip(b).forEach { (x, y) ->
            assertEquals(x.chunkCount, y.chunkCount)
            x.chunks.zip(y.chunks).forEach { (cx, cy) -> assertArrayEquals(cx, cy) }
            assertArrayEquals(x.finish, y.finish)
        }
    }

    @Test
    fun samplesWithoutARadioReadingAreSentAtTheirOwnPlaceAndTime() {
        val (filter, rec) = TestRides.fromCase(case)
        val full = kept(filter, rec).rides[0]
        val legTicks = TestRides.filter("2026-12-20.2").filter(
            RawRecordingAdapter.toRecording(rec.ticks, rec.startElapsedMs, rec.startWallMs, 1, "2026-12-20.2"),
        ).rides[0].samples.map { it.tick }
        // No radio on the first three samples, one in the middle and the last.
        val silent = (legTicks.take(3) + legTicks[legTicks.size / 2] + legTicks.last()).toSet()
        val (_, cut) = TestRides.fromCase(case) { i -> if (i in silent) TickReadings() else TestRides.readingsFor(i) }
        val ride = kept(filter, cut).rides[0]
        assertEquals(full.samples.map { it.tOffsetS to it.position }, ride.samples.map { it.tOffsetS to it.position })
        assertEquals(0, ride.samples.first().tOffsetS)
        assertEquals(full.startedHour, ride.startedHour)
        assertEquals(full.durationS, ride.durationS)

        val p = built(builder.build(ride, TestRides.ctx))
        p.chunks.forEach { assertEquals(emptyList<String>(), TestRides.schemaErrors("chunk", it)) }
        val sent = samplesOf(p)
        assertEquals(legTicks.size, sent.size)
        sent.forEachIndexed { k, s ->
            val unread = legTicks[k] in silent
            for (field in listOf("rat", "in_service", "data_state", "transport")) {
                assertEquals("sample $k, $field", unread, field !in s)
            }
            assertEquals("no signal value is made up for sample $k", unread, "rsrp" !in s)
        }
    }

    @Test
    fun lossOfServiceIsSentAsAValueBesideUnreadSamples() {
        val lost = RadioReading(Rat.NONE, false, DataState.DISCONNECTED, Transport.NONE)
        val (filter, rec) = TestRides.fromCase(case) { i ->
            val all = TestRides.readingsFor(i)
            when (i % 3) { 0 -> all; 1 -> all.copy(radio = lost); else -> all.copy(radio = null) }
        }
        val ride = kept(filter, rec).rides[0]
        val p = built(builder.build(ride, TestRides.ctx))
        p.chunks.forEach { assertEquals(emptyList<String>(), TestRides.schemaErrors("chunk", it)) }
        val sent = samplesOf(p).map { it["in_service"]?.jsonPrimitive?.content }
        assertEquals(ride.samples.map { it.readings.radio?.inService?.toString() }, sent)
        assertEquals(setOf("true", "false", null), sent.toSet())
    }

    /** A ride whose radio was never read is a valid ride: the operator is known without it. */
    @Test
    fun aRideThatWasNeverReadIsSent() {
        val (filter, rec) = TestRides.fromCase(case) { i -> TestRides.readingsFor(i).copy(radio = null) }
        val p = built(builder.build(kept(filter, rec).rides[0], TestRides.ctx))
        p.chunks.forEach { assertEquals(emptyList<String>(), TestRides.schemaErrors("chunk", it)) }
        assertTrue(samplesOf(p).none { "rat" in it || "in_service" in it })
        assertTrue("its tests are real", samplesOf(p).any { "latency_ms" in it })
    }

    @Test
    fun aRideWithoutAnyNetworkIsRefused() {
        val (filter, rec) = TestRides.fromCase(case) { i -> TestRides.readingsFor(i, mccmnc = null) }
        val r = builder.build(kept(filter, rec).rides[0], TestRides.ctx)
        assertEquals(ChunkBuilder.Result.Refused(ChunkBuilder.NO_OPERATOR), r)
    }

    @Test
    fun theOperatorIsTheOneSeenOnMostKeptSamples() {
        val (filter, rec) = TestRides.fromCase(case) { i ->
            TestRides.readingsFor(i, mccmnc = if (i % 3 == 0) "42503" else "42502")
        }
        val header = TestRides.json(built(builder.build(kept(filter, rec).rides[0], TestRides.ctx)).chunks[0]).getValue("ride").jsonObject
        assertEquals("42502", header.getValue("operator_mccmnc").jsonPrimitive.content)
        assertEquals(1, HeaderBuilder.mostFrequent(listOf(1, 2, 2, 1)))
    }

    @Test
    fun integerFieldsAreWrittenWithoutAFraction() {
        val (filter, rec) = TestRides.fromCase(case)
        val ints = setOf("t_offset_s", "rsrp", "rsrq", "sinr", "pci", "band", "cell_info_age_ms", "cell_id",
            "down_bytes", "down_ms", "battery_pct")
        val p = built(builder.build(kept(filter, rec).rides[0], TestRides.ctx))
        val all = samplesOf(p) + listOf(TestRides.json(p.chunks[0]).getValue("ride").jsonObject)
        var seen = 0
        for (s: JsonObject in all) for ((k, v) in s) {
            if (k in ints || k in setOf("duration_s", "sample_count", "test_bytes_down", "test_bytes_up", "filter_version", "consent_version")) {
                val text = (v as JsonPrimitive).content
                assertTrue("$k=$text", text.matches(Regex("^-?[0-9]+$")))
                seen++
            }
        }
        assertTrue(seen > 1000)
    }
}
