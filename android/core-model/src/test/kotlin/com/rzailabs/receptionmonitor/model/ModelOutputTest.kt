package com.rzailabs.receptionmonitor.model

import java.io.File
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.boolean
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Test

/** Objects built in Kotlin (not decoded from fixtures) also pass the schema. */
class ModelOutputTest {

    private val fullReadings = TickReadings(
        radio = RadioReading(
            rat = Rat.NR, inService = true, dataState = DataState.CONNECTED, transport = Transport.CELLULAR,
            displayOverride = DisplayOverride.NR_NSA, rsrp = -104, rsrq = -13, rssi = -75, sinr = 4, cqi = 9,
            timingAdvance = 12, nrSsRsrp = -98, nrSsRsrq = -11, nrSsSinr = 7, pci = 211, tac = 31042,
            arfcn = 1850, band = 3, bandwidthKhz = 20000, neighbourCount = 4, cellInfoAgeMs = 900, cellId = 123456789,
        ),
        probe = ProbeReading(probeOk = true, latencyMs = 84.0, connReused = true, colo = "TLV", asnGroup = "cellcom"),
        throughput = ThroughputReading(downKbps = 18432.5, downBytes = 1048576, downMs = 455),
        device = DeviceReading(batteryPct = 71, charging = false, screenOn = false),
    )

    @Test
    fun assembledSampleMatchesTheFullFixture() {
        val sample = SampleAssembler.assemble(
            0, PlacedPosition(32.79412, 35.00231, LocSource.GPS, accuracyM = 12.0, speedMps = 21.4), fullReadings,
        )
        val json = ModelJson.encodeToString(sample)
        assertEquals(emptyList<String>(), ContractSchemas.errors("sample", json))
        val fixture = ModelJson.parseToJsonElement(
            File(ContractSchemas.fixtureDir, "sample/valid/android-full.json").readText(),
        ).jsonObject
        val ours = ModelJson.parseToJsonElement(json).jsonObject
        // Every value we set equals the fixture's value for that field.
        for (key in ours.keys) {
            assertNull(key, ContractSchemas.difference(fixture[key]!!, ours[key]!!, key))
        }
    }

    @Test
    fun interpolatedSampleDropsAccuracy() {
        val sample = SampleAssembler.assemble(
            5, PlacedPosition(32.8, 35.0, LocSource.INTERPOLATED, accuracyM = 30.0), fullReadings,
        )
        assertNull(sample.accuracyM)
        assertEquals(emptyList<String>(), ContractSchemas.errors("sample", ModelJson.encodeToString(sample)))
    }

    @Test
    fun aTickWithoutARadioReadingGivesAValidSampleWithNoRadioValues() {
        val json = ModelJson.encodeToString(SampleAssembler.assemble(0, PlacedPosition(32.8, 35.0, LocSource.GPS, 5.0), TickReadings()))
        assertEquals(emptyList<String>(), ContractSchemas.errors("sample", json))
        assertEquals(
            setOf("t_offset_s", "lat", "lon", "loc_source", "accuracy_m"),
            ModelJson.parseToJsonElement(json).jsonObject.keys,
        )
    }

    private val radioFields = setOf(
        "rat", "in_service", "data_state", "transport", "display_override", "rsrp", "rsrq", "rssi", "sinr", "cqi",
        "timing_advance", "nr_ss_rsrp", "nr_ss_rsrq", "nr_ss_sinr", "pci", "tac", "arfcn", "band", "bandwidth_khz",
        "neighbour_count", "cell_info_age_ms", "cell_id",
    )

    private fun wire(readings: TickReadings): JsonObject {
        val json = ModelJson.encodeToString(SampleAssembler.assemble(0, PlacedPosition(32.8, 35.0, LocSource.GPS, 5.0), readings))
        assertEquals(emptyList<String>(), ContractSchemas.errors("sample", json))
        return ModelJson.parseToJsonElement(json).jsonObject
    }

    @Test
    fun testsAndDeviceValuesStayInASampleWithoutARadioReading() {
        val full = wire(fullReadings)
        assertEquals("the full reading sets every radio field", radioFields, full.keys intersect radioFields)
        val unread = wire(fullReadings.copy(radio = null))
        assertEquals(full - radioFields, unread.toMap())
    }

    /** "Not read" leaves the group out; "no service" is a value of it. */
    @Test
    fun noServiceIsSentAndNotTheSameAsNotRead() {
        val out = wire(TickReadings(radio = RadioReading(Rat.NONE, false, DataState.UNKNOWN, Transport.NONE)))
        assertEquals(setOf("rat", "in_service", "data_state", "transport"), out.keys intersect radioFields)
        assertFalse(out["in_service"]!!.jsonPrimitive.boolean)
        assertEquals("NONE", out["rat"]!!.jsonPrimitive.content)
    }

    /** A tick stored by a build before ticket 0027: in service, and no type was found. */
    @Test
    fun aStoredReadingInServiceWithoutATypeIsSentAsNotRead() {
        val stored = fullReadings.copy(radio = fullReadings.radio!!.copy(rat = Rat.NONE))
        val back = ModelJson.decodeFromString<TickReadings>(ModelJson.encodeToString(stored))
        assertEquals(emptySet<String>(), wire(back).keys intersect radioFields)
    }

    @Test
    fun builtChunkPassesAndOmitsNulls() {
        val header = RideHeader(
            geomVersion = "2026-12-28.1", platform = Platform.ANDROID, appVersion = "0.1.0", osVersion = "16",
            filterVersion = 1, budgetProfile = BudgetProfile.LIGHT, consentVersion = 1,
            deviceMaker = HeaderText.device("Google"), deviceModel = HeaderText.device("Pixel 9"),
            operatorMccmnc = "42502", operatorName = HeaderText.operator("Cellcom"), operatorSource = OperatorSource.API,
            roaming = false, multiSim = false, startedHour = "2027-01-05T07:00:00+02:00",
            durationS = 0, sampleCount = 1, testBytesDown = 0, testBytesUp = 0,
        )
        val sample = SampleAssembler.assemble(
            0, PlacedPosition(32.79412, 35.00231, LocSource.GPS, 12.0),
            TickReadings(radio = RadioReading(Rat.LTE, true, DataState.CONNECTED, Transport.CELLULAR)),
        )
        val chunk = ChunkRequest(
            rideId = "6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f10",
            rideSecret = "A".repeat(42) + "w",
            seq = 0, ride = header, samples = listOf(sample),
        )
        val json = ModelJson.encodeToString(chunk)
        assertEquals(emptyList<String>(), ContractSchemas.errors("chunk", json))
        assertFalse("null written", json.contains("null"))
        val ride = ModelJson.parseToJsonElement(json).jsonObject["ride"] as JsonObject
        assertEquals(1, ride["schema_version"]!!.jsonPrimitive.int)
        assertFalse(ride["roaming"]!!.jsonPrimitive.boolean)
    }

    @Test
    fun recordingParamsEqualParamsJson() {
        val params = ModelJson.parseToJsonElement(File(ContractSchemas.schemaDir, "params.json").readText()).jsonObject
        val rec = params["recording"]!!.jsonObject
        val filter = params["filter"]!!.jsonObject
        val d = RecordingParams.DEFAULT
        assertEquals(filter["tick_s"]!!.jsonPrimitive.int, d.tickS)
        assertEquals(filter["f1_max_accuracy_m"]!!.jsonPrimitive.int, d.f1MaxAccuracyM)
        assertEquals(filter["f1_max_fix_age_s"]!!.jsonPrimitive.int, d.f1MaxFixAgeS)
        assertEquals(filter["f1_reject_mock"]!!.jsonPrimitive.boolean, d.f1RejectMock)
        assertEquals(rec["end_after_no_fix_once_fixed_s"]!!.jsonPrimitive.int, d.endAfterNoFixOnceFixedS)
        assertEquals(rec["end_after_no_fix_from_start_s"]!!.jsonPrimitive.int, d.endAfterNoFixFromStartS)
        assertEquals(rec["max_recording_s"]!!.jsonPrimitive.int, d.maxRecordingS)
        assertEquals(rec["raw_tick_retention_days"]!!.jsonPrimitive.int, d.rawTickRetentionDays)
        assertEquals(rec["battery_stop_tests_pct"]!!.jsonPrimitive.int, d.batteryStopTestsPct)
        assertEquals(rec["battery_stop_ride_pct"]!!.jsonPrimitive.int, d.batteryStopRidePct)
        assertEquals(6, rec.size)
    }

    @Test
    fun rawTickRoundTrips() {
        val tick = RawTick(
            index = 3, elapsedMs = 15_000, wallMs = 1_800_000_000_000,
            fix = RawFix(32.1, 34.8, 8f, 20f, 90f, 30.0, 14_500, 1_799_999_999_500, isMock = false),
            readings = fullReadings,
        )
        assertEquals(tick, ModelJson.decodeFromString<RawTick>(ModelJson.encodeToString(tick)))
    }
}
