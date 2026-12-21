package com.rzailabs.receptionmonitor.model

/**
 * Recorder values from schema/params.json (sections "recording" and the F1 part of
 * "filter"). A unit test checks these defaults against the file.
 */
data class RecordingParams(
    val tickS: Int = 5,
    val endAfterNoFixOnceFixedS: Int = 900,
    val endAfterNoFixFromStartS: Int = 1800,
    val maxRecordingS: Int = 18000,
    val rawTickRetentionDays: Int = 7,
    val batteryStopTestsPct: Int = 20,
    val batteryStopRidePct: Int = 10,
    val f1MaxAccuracyM: Int = 50,
    val f1MaxFixAgeS: Int = 5,
    val f1RejectMock: Boolean = true,
) {
    val tickMs: Long get() = tickS * 1000L

    companion object {
        val DEFAULT = RecordingParams()
    }
}
