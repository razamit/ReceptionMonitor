package com.rzailabs.receptionmonitor.recorder.session

import com.rzailabs.receptionmonitor.model.RawFix
import com.rzailabs.receptionmonitor.model.RecordingParams

/**
 * Decides whether a fix counts as "on track" for the stop rules of plan section 3.
 * The geometry bundle and the corridor test arrive with the privacy filter (W11),
 * which can supply a judge that also applies F2. Until then [UsableFixJudge] counts
 * every usable fix (F1 without the age, which the session checks).
 */
fun interface TrackJudge {
    fun isOnTrack(fix: RawFix): Boolean
}

class UsableFixJudge(private val params: RecordingParams = RecordingParams.DEFAULT) : TrackJudge {
    override fun isOnTrack(fix: RawFix): Boolean {
        val accuracy = fix.accuracyM ?: return false
        if (accuracy > params.f1MaxAccuracyM) return false
        return !(params.f1RejectMock && fix.isMock)
    }
}
