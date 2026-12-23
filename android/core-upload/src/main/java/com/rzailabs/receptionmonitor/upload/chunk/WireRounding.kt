package com.rzailabs.receptionmonitor.upload.chunk

import com.rzailabs.receptionmonitor.model.Sample
import java.math.BigDecimal
import java.math.RoundingMode

/**
 * Rounds the decimal fields of a sample before it is written. A float widened to a
 * double (12.300000190734863) costs bytes for nothing: W07 S1 measured the fullest
 * chunk at 87 percent of the gzip cap with full precision and 66 percent with realistic
 * decimals. Positions are already at 5 decimals from the filter (F9) and stay as they are.
 * Integer fields are Kotlin Ints and Longs, so they are written without a fraction (W07
 * refuses 146.0 for an integer field).
 */
object WireRounding {
    fun apply(s: Sample): Sample = s.copy(
        accuracyM = s.accuracyM?.let { round(it, 1) },
        speedMps = s.speedMps?.let { round(it, 2) },
        latencyMs = s.latencyMs?.let { round(it, 1) },
        connectMs = s.connectMs?.let { round(it, 1) },
        downKbps = s.downKbps?.let { round(it, 1) },
        upKbps = s.upKbps?.let { round(it, 1) },
    )

    fun round(x: Double, decimals: Int): Double =
        if (x.isFinite()) BigDecimal(x.toString()).setScale(decimals, RoundingMode.HALF_EVEN).toDouble() else x
}
