package com.rzailabs.receptionmonitor.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.rzailabs.receptionmonitor.R
import kotlinx.coroutines.flow.StateFlow

@Composable
fun MainScreen(
    recorderState: StateFlow<RecorderUiState>,
    rows: StateFlow<List<RideRow>>,
    locationDenied: Boolean,
    onStart: () -> Unit,
    onStop: () -> Unit,
) {
    val state by recorderState.collectAsStateWithLifecycle()
    val list by rows.collectAsStateWithLifecycle()
    Surface(modifier = Modifier.fillMaxSize()) {
        LazyColumn(
            modifier = Modifier.fillMaxSize().safeDrawingPadding().padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item { RecorderCard(state, locationDenied, onStart, onStop) }
            item {
                Text(
                    stringResource(R.string.rides_title),
                    style = MaterialTheme.typography.titleMedium,
                    modifier = Modifier.padding(top = 8.dp),
                )
            }
            if (list.isEmpty()) {
                item { Text(stringResource(R.string.rides_empty)) }
            }
            items(list, key = { it.id }) { row ->
                RideRowView(row)
                HorizontalDivider()
            }
        }
    }
}

@Composable
private fun RecorderCard(state: RecorderUiState, locationDenied: Boolean, onStart: () -> Unit, onStop: () -> Unit) {
    Card(modifier = Modifier.fillMaxWidth().padding(top = 16.dp)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            when (state.phase) {
                RecorderPhase.IDLE -> {
                    Text(stringResource(R.string.idle_hint))
                    state.lastEnd?.let { Text(stringResource(R.string.last_end, it.label())) }
                    if (locationDenied) Text(stringResource(R.string.need_location), color = MaterialTheme.colorScheme.error)
                    Button(onClick = onStart, enabled = state.canStart, modifier = Modifier.fillMaxWidth()) {
                        Text(stringResource(R.string.start_ride))
                    }
                }
                RecorderPhase.STARTING -> Text(stringResource(R.string.starting))
                RecorderPhase.STOPPING -> Text(stringResource(R.string.stopping))
                RecorderPhase.RECORDING -> {
                    Text(stringResource(R.string.status_running, state.running ?: ""), style = MaterialTheme.typography.titleLarge)
                    Text(stringResource(R.string.status_ticks, state.ticks, state.freshFixTicks))
                    Text(gpsText(state.gps))
                    OutlinedButton(onClick = onStop, enabled = state.canStop, modifier = Modifier.fillMaxWidth()) {
                        Text(stringResource(R.string.stop_ride))
                    }
                }
            }
        }
    }
}

@Composable
private fun gpsText(gps: GpsLine?): String = when (gps) {
    null, GpsLine.Waiting -> stringResource(R.string.status_gps_waiting)
    is GpsLine.Fix -> stringResource(R.string.status_gps_fix, gps.accuracy, gps.ageS)
    is GpsLine.Lost -> stringResource(R.string.status_gps_lost, gps.ageS)
}

@Composable
private fun RideRowView(row: RideRow) {
    Column(Modifier.padding(vertical = 8.dp)) {
        val duration = when {
            row.recording -> stringResource(R.string.ride_recording)
            else -> row.duration ?: stringResource(R.string.unknown)
        }
        Text(stringResource(R.string.ride_row, row.started, duration, row.ticks, row.fixTicks))
        val extra = listOfNotNull(
            row.endReason?.label(),
            if (row.purged) stringResource(R.string.ride_purged) else null,
        ).joinToString(", ")
        if (extra.isNotEmpty()) Text(extra, style = MaterialTheme.typography.bodySmall)
    }
}
