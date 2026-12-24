package com.rzailabs.receptionmonitor.recorder.radio

import com.networknt.schema.InputFormat
import com.networknt.schema.SchemaLocation
import com.networknt.schema.SchemaRegistry
import com.networknt.schema.SpecificationVersion
import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.DisplayOverride
import com.rzailabs.receptionmonitor.model.LocSource
import com.rzailabs.receptionmonitor.model.ModelJson
import com.rzailabs.receptionmonitor.model.PlacedPosition
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.Sample
import com.rzailabs.receptionmonitor.model.SampleAssembler
import com.rzailabs.receptionmonitor.model.TickReadings
import com.rzailabs.receptionmonitor.model.Transport
import java.io.File
import kotlin.random.Random
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Samples built from sampler readings, through the W09 SampleAssembler, against the
 * shared v1 sample schema and its fixtures (schema/).
 */
class SampleSchemaTest {

    private val schemaDir = File(System.getProperty("schemaDir") ?: error("schemaDir not set"))
    private val schema by lazy {
        val docs = File(schemaDir, "v1").listFiles { f -> f.name.endsWith(".schema.json") }!!
            .associate { "urn:receptionmonitor:v1:${it.name.removeSuffix(".schema.json")}" to it.readText() }
        SchemaRegistry.withDefaultDialect(SpecificationVersion.DRAFT_2020_12) { it.schemas(docs) }
            .getSchema(SchemaLocation.of("urn:receptionmonitor:v1:sample"))
    }

    private fun errors(sample: Sample): List<String> =
        schema.validate(ModelJson.encodeToString(Sample.serializer(), sample), InputFormat.JSON)
            .map { "${it.keyword} at ${it.instanceLocation}: ${it.message}" }

    private fun fixture(name: String): Pair<Sample, JsonObject> {
        val text = File(schemaDir, "fixtures/v1/sample/valid/$name").readText()
        return ModelJson.decodeFromString(Sample.serializer(), text) to Json.parseToJsonElement(text).jsonObject
    }

    private val now = 50_000_000L
    private val gpsPosition = PlacedPosition(32.79412, 35.00231, LocSource.GPS, accuracyM = 12.0, speedMps = 21.4)

    /** Rebuilds a fixture from sampler inputs: the radio part must come out equal. */
    private fun rebuild(fixtureName: String, cells: List<CellSnapshot>?, listeners: ListenerState, transport: Transport) {
        val (expected, json) = fixture(fixtureName)
        val radio = RadioReadingBuilder.build(cells?.let { CellSet(it, now) }, listeners, transport, now)!!
        val position = PlacedPosition(
            expected.lat, expected.lon, expected.locSource, expected.accuracyM, expected.speedMps,
        )
        val built = SampleAssembler.assemble(expected.tOffsetS, position, TickReadings(radio = radio))
        // Probe, throughput and device values belong to W13 and the recorder; copy them over.
        val withOthers = built.copy(
            latencyMs = expected.latencyMs, probeOk = expected.probeOk, probeErr = expected.probeErr,
            connReused = expected.connReused, connectMs = expected.connectMs, colo = expected.colo,
            asnGroup = expected.asnGroup, downKbps = expected.downKbps, downBytes = expected.downBytes,
            downMs = expected.downMs, upKbps = expected.upKbps, upBytes = expected.upBytes, upMs = expected.upMs,
            testErr = expected.testErr, batteryPct = expected.batteryPct, charging = expected.charging,
            screenOn = expected.screenOn,
        )
        assertEquals(fixtureName, expected, withOthers)
        assertEquals(json.keys, Json.parseToJsonElement(ModelJson.encodeToString(Sample.serializer(), withOthers)).jsonObject.keys)
        assertEquals(emptyList<String>(), errors(withOthers))
    }

    @Test
    fun rebuildsTheAndroidFullFixture() {
        val cells = listOf(Cells.lte(now - 900), Cells.nr(now - 900)) + List(4) { Cells.neighbour(now - 900, 300 + it) }
        val listeners = ListenerState(
            service = ServiceSnapshot(true, Rat.LTE, receivedAtMs = now - 10_000),
            data = DataConnectionSnapshot(DataState.CONNECTED, Rat.LTE, now - 10_000),
            display = DisplaySnapshot(DisplayOverride.NR_NSA, now - 10_000),
        )
        rebuild("android-full.json", cells, listeners, Transport.CELLULAR)
    }

    @Test
    fun rebuildsTheTunnelFixture() {
        val listeners = ListenerState(
            service = ServiceSnapshot(false, receivedAtMs = now - 60_000),
            data = DataConnectionSnapshot(DataState.DISCONNECTED, null, now - 60_000),
        )
        rebuild("tunnel-no-service.json", null, listeners, Transport.NONE)
    }

    @Test
    fun rebuildsTheMinimalFixture() {
        val listeners = ListenerState(service = ServiceSnapshot(true, Rat.LTE, receivedAtMs = now))
        rebuild("minimal.json", null, listeners, Transport.OTHER)
    }

    /** Random, partly hostile radio input never gives a sample the schema refuses. */
    @Test
    fun randomReadingsAlwaysPassTheSchema() {
        val rnd = Random(20261221)
        val hostile = intArrayOf(Int.MAX_VALUE, Int.MIN_VALUE, 0, -1, 1, 255, 65535, 1_000_000)
        fun int(lo: Int, hi: Int): Int? = when (rnd.nextInt(6)) {
            0 -> null
            1 -> hostile[rnd.nextInt(hostile.size)]
            else -> rnd.nextInt(lo, hi + 1)
        }
        fun cell(role: CellRole) = CellSnapshot(
            rat = CellRat.entries[rnd.nextInt(CellRat.entries.size)],
            role = role,
            cellId = if (rnd.nextBoolean()) rnd.nextLong(-5, 1L shl 37) else null,
            pci = int(-5, 1100), tac = int(-5, 17_000_000), arfcn = int(-5, 3_300_000), band = int(-5, 1100),
            bandwidthKhz = int(-5, 410_000), rsrp = int(-170, -20), rsrq = int(-50, 25), rssi = int(-130, -20),
            sinr = int(-30, 45), cqi = int(-2, 17), timingAdvance = int(-2, 4000), ssRsrp = int(-170, -20),
            ssRsrq = int(-50, 25), ssSinr = int(-30, 45),
            timestampMs = if (rnd.nextInt(5) == 0) null else now - rnd.nextLong(-1_000, 4_000_000),
        )
        repeat(3_000) { i ->
            val cells = if (rnd.nextInt(4) == 0) null else List(rnd.nextInt(0, 8)) {
                cell(CellRole.entries[rnd.nextInt(CellRole.entries.size)])
            }
            val listeners = ListenerState(
                signal = if (rnd.nextBoolean()) null else SignalSnapshot(
                    int(-170, -20), int(-50, 25), int(-130, -20), int(-30, 45), int(-2, 17), int(-2, 4000),
                    int(-170, -20), int(-50, 25), int(-30, 45), int(-130, -20), now - rnd.nextLong(0, 100_000),
                ),
                service = if (rnd.nextBoolean()) null else ServiceSnapshot(
                    rnd.nextBoolean(), Rat.entries.random(rnd).takeIf { rnd.nextBoolean() }, int(-5, 500_000), now,
                    voiceOnly = rnd.nextBoolean(),
                ),
                data = if (rnd.nextBoolean()) null else DataConnectionSnapshot(
                    DataState.entries.random(rnd), Rat.entries.random(rnd).takeIf { rnd.nextBoolean() }, now,
                ),
                display = if (rnd.nextBoolean()) null else DisplaySnapshot(DisplayOverride.entries.random(rnd), now),
            )
            val radio = RadioReadingBuilder.build(cells?.let { CellSet(it, now) }, listeners, Transport.entries.random(rnd), now)
            // "Not read" and "no service" stay apart: false only from the platform, and no NONE in service.
            // A loss of voice only (Android 10) is overruled by connected mobile data.
            val mobileData = listeners.data?.let { it.state == DataState.CONNECTED && it.rat != null && it.rat != Rat.NONE } == true
            val reported = listeners.service?.let { it.inService || (it.voiceOnly && mobileData) }
            if (radio == null) {
                assertTrue("case $i: a reported loss of service must go out", reported != false)
                return@repeat
            }
            assertEquals("case $i: $radio", radio.rat == Rat.NONE, !radio.inService)
            assertEquals("case $i: $radio", reported == false, !radio.inService)
            val sample = SampleAssembler.assemble(i % 18_000, gpsPosition, TickReadings(radio = radio))
            assertEquals("case $i: $radio", emptyList<String>(), errors(sample))
        }
    }

    @Test
    fun boundsEqualTheSchemaFile() {
        val props = Json.parseToJsonElement(File(schemaDir, "v1/sample.schema.json").readText())
            .jsonObject["properties"]!!.jsonObject
        fun range(field: String): Pair<Long, Long> {
            val p = props[field]!!.jsonObject
            return p["minimum"].toString().toLong() to p["maximum"].toString().toLong()
        }
        val ours = mapOf(
            "rsrp" to RadioBounds.RSRP, "rsrq" to RadioBounds.RSRQ, "rssi" to RadioBounds.RSSI,
            "sinr" to RadioBounds.SINR, "cqi" to RadioBounds.CQI, "timing_advance" to RadioBounds.TIMING_ADVANCE,
            "nr_ss_rsrp" to RadioBounds.RSRP, "nr_ss_rsrq" to RadioBounds.RSRQ, "nr_ss_sinr" to RadioBounds.SINR,
            "pci" to RadioBounds.PCI, "tac" to RadioBounds.TAC, "arfcn" to RadioBounds.ARFCN,
            "band" to RadioBounds.BAND, "bandwidth_khz" to RadioBounds.BANDWIDTH_KHZ,
            "neighbour_count" to RadioBounds.NEIGHBOUR_COUNT,
        )
        for ((field, r) in ours) assertEquals(field, range(field), r.first.toLong() to r.last.toLong())
        assertEquals(range("cell_info_age_ms"), RadioBounds.CELL_INFO_AGE_MS.first to RadioBounds.CELL_INFO_AGE_MS.last)
        assertEquals(range("cell_id"), RadioBounds.CELL_ID.first to RadioBounds.CELL_ID.last)
        assertTrue(ours.size + 2 >= 17)
    }
}
