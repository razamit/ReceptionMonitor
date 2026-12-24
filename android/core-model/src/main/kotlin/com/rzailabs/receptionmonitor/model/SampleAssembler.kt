package com.rzailabs.receptionmonitor.model

/** A tick placed on the track by the privacy filter (F8, F9). */
data class PlacedPosition(
    val lat: Double,
    val lon: Double,
    val locSource: LocSource,
    /** Only for [LocSource.GPS] samples; dropped for the others, as the schema asks. */
    val accuracyM: Double? = null,
    val speedMps: Double? = null,
)

/**
 * Builds the wire [Sample] from a placed position and the tick's readings. The
 * privacy filter (W11) calls this for every kept tick; it owns offsets and rounding.
 */
object SampleAssembler {

    /**
     * A tick with no radio reading still gives a sample, without any radio field, so the
     * ride keeps its true first and last position for the server's checks. All radio
     * fields come from the one optional reading, so a partial group cannot go out.
     */
    fun assemble(tOffsetS: Int, position: PlacedPosition, readings: TickReadings): Sample {
        // A build before ticket 0027 stored NONE for an unknown type while in service.
        val radio = readings.radio?.takeUnless { it.inService && it.rat == Rat.NONE }
        val probe = readings.probe
        val tp = readings.throughput
        val device = readings.device
        return Sample(
            tOffsetS = tOffsetS,
            lat = position.lat,
            lon = position.lon,
            locSource = position.locSource,
            accuracyM = position.accuracyM.takeIf { position.locSource == LocSource.GPS },
            speedMps = position.speedMps,
            rat = radio?.rat,
            inService = radio?.inService,
            dataState = radio?.dataState,
            transport = radio?.transport,
            displayOverride = radio?.displayOverride,
            rsrp = radio?.rsrp,
            rsrq = radio?.rsrq,
            rssi = radio?.rssi,
            sinr = radio?.sinr,
            cqi = radio?.cqi,
            timingAdvance = radio?.timingAdvance,
            nrSsRsrp = radio?.nrSsRsrp,
            nrSsRsrq = radio?.nrSsRsrq,
            nrSsSinr = radio?.nrSsSinr,
            pci = radio?.pci,
            tac = radio?.tac,
            arfcn = radio?.arfcn,
            band = radio?.band,
            bandwidthKhz = radio?.bandwidthKhz,
            neighbourCount = radio?.neighbourCount,
            cellInfoAgeMs = radio?.cellInfoAgeMs,
            cellId = radio?.cellId,
            latencyMs = probe?.latencyMs,
            probeOk = probe?.probeOk,
            probeErr = probe?.probeErr,
            connReused = probe?.connReused,
            connectMs = probe?.connectMs,
            colo = probe?.colo,
            asnGroup = probe?.asnGroup,
            downKbps = tp?.downKbps,
            downBytes = tp?.downBytes,
            downMs = tp?.downMs,
            upKbps = tp?.upKbps,
            upBytes = tp?.upBytes,
            upMs = tp?.upMs,
            testErr = tp?.testErr,
            batteryPct = device?.batteryPct,
            charging = device?.charging,
            screenOn = device?.screenOn,
        )
    }
}
