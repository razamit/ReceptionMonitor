package com.rzailabs.receptionmonitor.recorder.radio

/**
 * Bounds of the sample schema (schema/v1/sample.schema.json) for every radio value.
 * A value outside its bounds is dropped, never clamped: one vendor value out of range
 * would otherwise fail the whole chunk with a 422, and a clamped value would be a lie.
 * RadioBoundsTest keeps these equal to the schema file.
 */
object RadioBounds {
    val RSRP = -156..-31
    val RSRQ = -43..20
    val RSSI = -120..-25
    val SINR = -23..40
    val CQI = 0..15
    val TIMING_ADVANCE = 0..3846
    val PCI = 0..1007
    val TAC = 0..16_777_215
    val ARFCN = 0..3_279_165
    val BAND = 1..1024
    val BANDWIDTH_KHZ = 0..400_000
    val NEIGHBOUR_COUNT = 0..255
    val CELL_INFO_AGE_MS = 0L..3_600_000L
    val CELL_ID = 0L..68_719_476_735L

    fun Int?.within(range: IntRange): Int? = this?.takeIf { it in range }
    fun Long?.within(range: LongRange): Long? = this?.takeIf { it in range }
}
