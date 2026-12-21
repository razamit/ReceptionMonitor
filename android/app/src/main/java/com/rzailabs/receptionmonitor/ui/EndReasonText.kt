package com.rzailabs.receptionmonitor.ui

import com.rzailabs.receptionmonitor.recorder.session.EndReason

/** Plain English labels until the approved UI (W17) brings translated strings. */
fun EndReason.label(): String = when (this) {
    EndReason.USER -> "stopped"
    EndReason.NO_FIX_AFTER_FIX -> "no GPS for 15 min"
    EndReason.NO_FIX_FROM_START -> "no GPS in the first 30 min"
    EndReason.MAX_DURATION -> "5 hour limit"
    EndReason.LOW_BATTERY -> "battery under 10%"
    EndReason.SERVICE_DESTROYED -> "stopped by the system"
    EndReason.INTERRUPTED -> "interrupted"
    EndReason.ERROR -> "error"
}
