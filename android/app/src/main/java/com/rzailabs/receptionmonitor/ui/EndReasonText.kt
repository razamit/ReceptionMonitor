package com.rzailabs.receptionmonitor.ui

import androidx.compose.runtime.Composable
import androidx.compose.ui.res.stringResource
import com.rzailabs.receptionmonitor.R
import com.rzailabs.receptionmonitor.recorder.session.EndReason

@Composable
fun EndReason.label(): String = stringResource(
    when (this) {
        EndReason.USER -> R.string.end_user
        EndReason.NO_FIX_AFTER_FIX -> R.string.end_no_fix_after_fix
        EndReason.NO_FIX_FROM_START -> R.string.end_no_fix_from_start
        EndReason.MAX_DURATION -> R.string.end_max_duration
        EndReason.LOW_BATTERY -> R.string.end_low_battery
        EndReason.SERVICE_DESTROYED -> R.string.end_service_destroyed
        EndReason.INTERRUPTED -> R.string.end_interrupted
        EndReason.ERROR -> R.string.end_error
    },
)
