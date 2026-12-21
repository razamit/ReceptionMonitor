package com.rzailabs.receptionmonitor.recorder.location

import com.rzailabs.receptionmonitor.model.RawFix
import kotlinx.coroutines.flow.Flow

/**
 * Location fixes while collected. Collecting starts updates, cancelling stops them.
 * Production uses [GpsLocationSource]; tests use a fake.
 */
fun interface LocationSource {
    fun fixes(): Flow<RawFix>
}
