package com.rzailabs.receptionmonitor.export

import androidx.test.core.app.ApplicationProvider
import com.networknt.schema.InputFormat
import com.networknt.schema.SchemaLocation
import com.networknt.schema.SchemaRegistry
import com.networknt.schema.SpecificationVersion
import com.rzailabs.receptionmonitor.ReceptionMonitorApp
import com.rzailabs.receptionmonitor.model.ChunkRequest
import com.rzailabs.receptionmonitor.model.DataState
import com.rzailabs.receptionmonitor.model.ModelJson
import com.rzailabs.receptionmonitor.model.NetworkIdentity
import com.rzailabs.receptionmonitor.model.ProbeReading
import com.rzailabs.receptionmonitor.model.RadioReading
import com.rzailabs.receptionmonitor.model.Rat
import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.model.ThroughputReading
import com.rzailabs.receptionmonitor.model.TickReadings
import com.rzailabs.receptionmonitor.model.Transport
import com.rzailabs.receptionmonitor.privacy.FilterResult
import com.rzailabs.receptionmonitor.privacy.FilterTrace
import com.rzailabs.receptionmonitor.privacy.TickClass
import com.rzailabs.receptionmonitor.privacy.FilteredRide
import com.rzailabs.receptionmonitor.privacy.LocSource
import com.rzailabs.receptionmonitor.privacy.RideSample
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.recorder.store.RecordingState
import com.rzailabs.receptionmonitor.recorder.store.RecordingSummary
import com.rzailabs.receptionmonitor.rides.FilteredRecording
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.zip.ZipInputStream
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [36])
class DebugExportTest {

    private val radio = RadioReading(Rat.LTE, true, DataState.CONNECTED, Transport.CELLULAR, rsrp = -97, pci = 12, band = 3)
    private val network = NetworkIdentity("42502", "Cellcom", "42502", roaming = false, multiSim = false)

    private fun tick(i: Int, withRadio: Boolean = true) = RawTick(
        index = i, elapsedMs = 1_000L + i * 5_000L, wallMs = 1_800_000_000_000L + i * 5_000L,
        fix = RawFix(32.0 + i * 0.001, 35.0, accuracyM = 5f, speedMps = 20f, elapsedMs = 1_000L + i * 5_000L, wallMs = 0),
        readings = TickReadings(
            radio = radio.takeIf { withRadio },
            network = network,
            probe = ProbeReading(probeOk = true, latencyMs = 50.0, connReused = true),
            throughput = if (i == 1) ThroughputReading(downKbps = 9000.0, downBytes = 250_000, downMs = 222) else null,
        ),
    )

    private val ticks = listOf(tick(0), tick(1), tick(2, withRadio = false), tick(3))
    private val ride = FilteredRide(
        fromStation = "HAIFA_HOF_HACARMEL", toStation = "BINYAMINA", startedHour = "2027-01-15T09:00:00+02:00",
        durationS = 15, sampleCount = 4, lateralP50M = 3.0, lateralP90M = 7.5,
        samples = ticks.map { RideSample(it.index, it.index * 5L, it.fix!!.lat, 35.0, if (it.index == 2) LocSource.INTERPOLATED else LocSource.GPS, "coastal", 1234.5, accuracyM = 5.0, speedMps = 20.0) },
    )
    private val ctx = HeaderContext("0.1.0", "15", "Google", "Pixel 8", 1, 1, "2026-12-21.1")

    private fun entries(bytes: ByteArray): Map<String, String> {
        val out = LinkedHashMap<String, String>()
        ZipInputStream(ByteArrayInputStream(bytes)).use { zip ->
            while (true) {
                val e = zip.nextEntry ?: break
                out[e.name] = zip.readBytes().decodeToString()
            }
        }
        return out
    }

    @Test
    fun debugBuildHasAnExporter() {
        assertNotNull(ApplicationProvider.getApplicationContext<ReceptionMonitorApp>().container.exporter)
    }

    private val summary = RecordingSummary("rec-1", 1_800_000_000_000L, 1_800_000_020_000L, 20, RecordingState.RECORDED, EndReason.NO_FIX_AFTER_FIX, 4, 4, false, 1_000L)

    @Test
    fun rawFilesAreExportedWhenTheFilterCannotRun() {
        val filter = ExportFilterStep.run(summary, ticks) { null }
        assertNotNull(filter.error)
        val buf = ByteArrayOutputStream()
        ExportZipWriter.write(buf, summary, ticks, ctx, filter, ExportExtras(sdkInt = 36))
        val files = entries(buf.toByteArray())
        assertEquals(setOf("README.txt", "recording.json", "raw_ticks.jsonl", "filter_error.txt"), files.keys)
        assertTrue("before ticket 0027, false may also mean" in files["README.txt"]!!)
        assertEquals(4, files["raw_ticks.jsonl"]!!.lines().size)
        val rec = Json.parseToJsonElement(files["recording.json"]!!).jsonObject
        assertEquals("1000", rec["started_elapsed_ms"]!!.toString())
        assertEquals("36", rec["sdk_int"]!!.toString())
        assertEquals("900", rec["recording_params"]!!.jsonObject["end_after_no_fix_once_fixed_s"]!!.toString())
    }

    @Test
    fun aThrowingFilterBecomesErrorText() {
        val filter = ExportFilterStep.run(summary, ticks) { throw IllegalStateException("bundle broken") }
        assertTrue(filter.error!!.contains("bundle broken"))
    }

    @Test
    fun openRecordingExportsRawWithANote() {
        val open = summary.copy(endedWallMs = null, durationS = null, endReason = null)
        val filter = ExportFilterStep.run(open, ticks) { error("not reached") }
        assertTrue(filter.error!!.contains("still open"))
    }

    @Test
    fun traceIsWrittenPerTick() {
        val trace = FilterTrace(
            classes = listOf(TickClass.ON, TickClass.ON, TickClass.NO_FIX, TickClass.OFF),
            usable = listOf(true, true, false, true),
            runs = listOf(0..1), runsWithKeptRide = emptyList(), movingGroupCount = 1,
            rideSpans = emptyList(),
        )
        val buf = ByteArrayOutputStream()
        ExportZipWriter.write(buf, summary, ticks, ctx, FilterOutput(FilterResult(true, null, emptyList(), emptyList()), trace))
        val files = entries(buf.toByteArray())
        assertTrue("filter_trace.json" in files.keys)
        assertFalse("filter_error.txt" in files.keys)
        val t = Json.parseToJsonElement(files["filter_trace.json"]!!).jsonObject
        val rows = t["ticks"]!!.jsonArray
        assertEquals(4, rows.size)
        assertEquals("\"no_fix\"", rows[2].jsonObject["class"]!!.toString())
        assertEquals("false", rows[2].jsonObject["f1_usable"]!!.toString())
    }

    @Test
    fun zipHoldsRawDataFilterOutputAndUploadPreview() {
        val summary = RecordingSummary("rec-1", 1_800_000_000_000L, 1_800_000_020_000L, 20, RecordingState.RECORDED, EndReason.USER, 4, 4, false, 1_000L)
        val rec = FilteredRecording(summary, ticks, FilterResult(true, null, emptyList(), listOf(ride)))
        val buf = ByteArrayOutputStream()
        ExportZipWriter.write(buf, rec, ctx)
        val files = entries(buf.toByteArray())
        assertEquals(setOf("README.txt", "recording.json", "raw_ticks.jsonl", "filter_result.json", "upload/ride_1.json"), files.keys)
        assertEquals(4, files["raw_ticks.jsonl"]!!.lines().size)
        val back = ModelJson.decodeFromString(RawTick.serializer(), files["raw_ticks.jsonl"]!!.lines()[1])
        assertEquals(ticks[1], back)

        val upload = Json.parseToJsonElement(files["upload/ride_1.json"]!!).jsonObject
        val samples = upload["samples"]!!.jsonArray
        assertEquals("a tick without radio stays", 4, samples.size)
        for ((i, s) in samples.withIndex()) {
            for (field in listOf("rat", "in_service", "data_state", "transport", "rsrp")) {
                assertEquals("sample $i, $field", i != 2, field in s.jsonObject)
            }
        }
        assertTrue(upload["_note"]!!.toString().contains("Samples without a radio reading (no radio fields): 1."))
        val rawTick = Json.parseToJsonElement(files["raw_ticks.jsonl"]!!.lines()[2]).jsonObject
        assertFalse("not read in the raw file either", "radio" in rawTick["readings"]!!.jsonObject)
        for (s in samples) {
            assertFalse("no track line on the wire", "line" in s.jsonObject)
            assertFalse("no track metre on the wire", "m" in s.jsonObject)
        }
        val header = upload["ride"]!!.jsonObject
        assertEquals("42502", header["operator_mccmnc"]!!.toString().trim('"'))
        assertEquals("250000", header["test_bytes_down"]!!.toString())
        assertEquals("4", header["sample_count"]!!.toString())
        assertTrue(files["filter_result.json"]!!.contains("\"line\""))
    }

    @Test
    fun uploadPreviewIsAValidChunkZeroOfSchemaV1() {
        val preview = UploadPreviewBuilder.build(ride, ticks, ctx)
        val chunk = ChunkRequest(
            rideId = "6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f10",
            rideSecret = "AQIDBAUGBwgJCgsMDQ4PEBESExQVFhcYGRobHB0eHyA",
            seq = 0,
            ride = preview.header,
            samples = preview.samples,
        )
        val json = ModelJson.encodeToString(ChunkRequest.serializer(), chunk)
        val dir = File(System.getProperty("schemaDir")!!, "v1")
        val docs = dir.listFiles { f -> f.name.endsWith(".schema.json") }!!
            .associate { "urn:receptionmonitor:v1:${it.name.removeSuffix(".schema.json")}" to it.readText() }
        val registry = SchemaRegistry.withDefaultDialect(SpecificationVersion.DRAFT_2020_12) { it.schemas(docs) }
        val errors = registry.getSchema(SchemaLocation.of("urn:receptionmonitor:v1:chunk")).validate(json, InputFormat.JSON)
        assertTrue(errors.joinToString("\n") { "${it.instanceLocation}: ${it.message}" }, errors.isEmpty())
        assertTrue(Json.parseToJsonElement(json) is JsonObject)
    }
}
