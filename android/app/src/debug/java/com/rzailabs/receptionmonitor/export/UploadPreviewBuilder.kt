package com.rzailabs.receptionmonitor.export

import com.rzailabs.receptionmonitor.model.BudgetProfile
import com.rzailabs.receptionmonitor.model.LocSource
import com.rzailabs.receptionmonitor.model.ModelJson
import com.rzailabs.receptionmonitor.model.OperatorSource
import com.rzailabs.receptionmonitor.model.PlacedPosition
import com.rzailabs.receptionmonitor.model.Platform
import com.rzailabs.receptionmonitor.model.RawTick
import com.rzailabs.receptionmonitor.model.RideHeader
import com.rzailabs.receptionmonitor.model.Sample
import com.rzailabs.receptionmonitor.model.SampleAssembler
import com.rzailabs.receptionmonitor.privacy.FilteredRide
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** Values of the ride header that do not come from the filter or the ticks. */
data class HeaderContext(
    val appVersion: String,
    val osVersion: String,
    val deviceMaker: String,
    val deviceModel: String,
    val consentVersion: Int,
    val filterVersion: Int,
    val geomVersion: String,
    val budgetProfile: BudgetProfile = BudgetProfile.LIGHT,
)

/**
 * What would be uploaded for one filtered ride: the wire header and samples, built only
 * from the filter's output ([FilteredRide]) plus each kept tick's non-location readings.
 * Track position fields (`line`, `m`) are never copied. The ride ID, deletion secret and
 * chunking belong to the upload queue (W12), which does not exist yet, so they are absent.
 */
object UploadPreviewBuilder {

    data class Preview(val header: RideHeader, val samples: List<Sample>, val droppedNoRadio: Int)

    fun build(ride: FilteredRide, ticks: List<RawTick>, ctx: HeaderContext): Preview {
        val byIndex = ticks.associateBy { it.index }
        val kept = ride.samples.mapNotNull { s -> byIndex[s.tick]?.let { s to it } }
        val samples = kept.mapNotNull { (s, tick) ->
            SampleAssembler.assemble(
                tOffsetS = s.tOffsetS.toInt(),
                position = PlacedPosition(
                    lat = s.lat,
                    lon = s.lon,
                    locSource = LocSource.valueOf(s.locSource.name),
                    accuracyM = s.accuracyM,
                    speedMps = s.speedMps,
                ),
                readings = tick.readings,
            )
        }
        val network = kept.mapNotNull { it.second.readings.network }
            .groupingBy { it }.eachCount().maxByOrNull { it.value }?.key
        val header = RideHeader(
            geomVersion = ctx.geomVersion,
            platform = Platform.ANDROID,
            appVersion = ctx.appVersion,
            osVersion = ctx.osVersion,
            filterVersion = ctx.filterVersion,
            budgetProfile = ctx.budgetProfile,
            consentVersion = ctx.consentVersion,
            deviceMaker = ctx.deviceMaker,
            deviceModel = ctx.deviceModel,
            operatorMccmnc = network?.operatorMccmnc ?: MISSING,
            operatorName = network?.operatorName,
            operatorSource = OperatorSource.API,
            simMccmnc = network?.simMccmnc,
            roaming = network?.roaming,
            multiSim = network?.multiSim,
            startedHour = ride.startedHour,
            durationS = ride.durationS.toInt(),
            sampleCount = samples.size,
            testBytesDown = kept.sumOf { (it.second.readings.throughput?.downBytes ?: 0).toLong() },
            testBytesUp = kept.sumOf { (it.second.readings.throughput?.upBytes ?: 0).toLong() },
            lateralP50M = ride.lateralP50M,
            lateralP90M = ride.lateralP90M,
        )
        return Preview(header, samples, droppedNoRadio = kept.size - samples.size)
    }

    /** {"ride": header, "samples": [...]} in the wire JSON of schema v1. */
    fun toJson(preview: Preview): JsonObject = buildJsonObject {
        put("ride", ModelJson.encodeToJsonElement(RideHeader.serializer(), preview.header))
        put("samples", ModelJson.encodeToJsonElement(ListSerializer(Sample.serializer()), preview.samples))
        put("_note", "Preview for field tests. W12 adds ride_id, ride_secret and chunking. Samples without a radio reading are dropped: ${preview.droppedNoRadio}.")
    }

    /** Stands in for an operator the phone never reported; the server would refuse it. */
    const val MISSING = "missing"
}
