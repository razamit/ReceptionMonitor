package com.rzailabs.receptionmonitor.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import com.rzailabs.receptionmonitor.R
import com.rzailabs.receptionmonitor.recorder.session.EndReason
import com.rzailabs.receptionmonitor.status.CorridorState
import com.rzailabs.receptionmonitor.status.LiveValues
import com.rzailabs.receptionmonitor.ui.GpsLine
import com.rzailabs.receptionmonitor.ui.RecorderPhase
import com.rzailabs.receptionmonitor.ui.RecorderUiState
import com.rzailabs.receptionmonitor.ui.label
import com.rzailabs.receptionmonitor.ui.theme.AppColors
import com.rzailabs.receptionmonitor.ui.theme.AppSpacing

/** Home: Start when idle, the live values while recording. */
@Composable
fun StatusScreen(
    state: RecorderUiState,
    locationMissing: Boolean,
    locationOff: Boolean,
    onStart: () -> Unit,
    onStop: () -> Unit,
    onOpenLocationSettings: () -> Unit,
) {
    Column(
        Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(AppSpacing.screen),
        verticalArrangement = Arrangement.spacedBy(AppSpacing.block),
    ) {
        if (locationOff) LocationOffCard(onOpenLocationSettings)
        when (state.phase) {
            RecorderPhase.IDLE -> {
                Text(stringResource(R.string.idle_hint))
                state.lastEnd?.let { end ->
                    if (end == EndReason.USER) {
                        Text(stringResource(R.string.last_end, end.label()))
                    } else {
                        AutoEndCard(end)
                    }
                }
                if (locationMissing) Text(stringResource(R.string.need_location), color = MaterialTheme.colorScheme.error)
                Button(onClick = onStart, enabled = state.canStart, modifier = Modifier.fillMaxWidth().testTag("start")) {
                    Text(stringResource(R.string.start_ride))
                }
            }
            RecorderPhase.STARTING -> Text(stringResource(R.string.starting))
            RecorderPhase.STOPPING -> Text(stringResource(R.string.stopping))
            RecorderPhase.RECORDING -> {
                Text(stringResource(R.string.status_running, state.running ?: ""), style = MaterialTheme.typography.headlineSmall)
                Text(stringResource(R.string.stop_hint), style = MaterialTheme.typography.bodyMedium)
                OutlinedButton(onClick = onStop, enabled = state.canStop, modifier = Modifier.fillMaxWidth()) {
                    Text(stringResource(R.string.stop_ride))
                }
                LocationCard(state)
                state.live?.let { live ->
                    NetworkCard(live)
                    SignalCard(live)
                    TestsCard(live)
                }
            }
        }
    }
}

/** The recording stopped by itself: say so plainly, since the rider may still be on the train. */
@Composable
private fun AutoEndCard(end: EndReason) {
    Card(Modifier.fillMaxWidth().testTag("auto_end")) {
        Column(Modifier.padding(AppSpacing.screen), verticalArrangement = Arrangement.spacedBy(AppSpacing.line)) {
            Text(stringResource(R.string.auto_end_title), style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.error)
            Text(stringResource(R.string.last_end, end.label()))
            Text(stringResource(R.string.auto_end_hint))
        }
    }
}

@Composable
private fun LocationOffCard(onOpenLocationSettings: () -> Unit) {
    Card(Modifier.fillMaxWidth().testTag("location_off")) {
        Column(Modifier.padding(AppSpacing.screen), verticalArrangement = Arrangement.spacedBy(AppSpacing.line)) {
            Text(stringResource(R.string.location_off), color = MaterialTheme.colorScheme.error)
            Button(onClick = onOpenLocationSettings, modifier = Modifier.fillMaxWidth()) {
                Text(stringResource(R.string.open_location_settings))
            }
        }
    }
}

@Composable
private fun Section(title: String, content: @Composable () -> Unit) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(AppSpacing.screen), verticalArrangement = Arrangement.spacedBy(AppSpacing.line)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            content()
        }
    }
}

@Composable
private fun Field(label: String, value: String?) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label, style = MaterialTheme.typography.bodyMedium)
        Text(value ?: stringResource(R.string.dash), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
    }
}

@Composable
private fun LocationCard(state: RecorderUiState) {
    Section(stringResource(R.string.section_location)) {
        Text(
            when (val g = state.gps) {
                null, GpsLine.Waiting -> stringResource(R.string.status_gps_waiting)
                is GpsLine.Fix -> stringResource(R.string.status_gps_fix, g.accuracy, g.ageS)
                is GpsLine.Lost -> stringResource(R.string.status_gps_lost, g.ageS)
            },
        )
        val (text, color) = when (state.corridor) {
            CorridorState.IN -> stringResource(R.string.corridor_in) to AppColors.Good
            CorridorState.OUT -> stringResource(R.string.corridor_out) to AppColors.Warn
            CorridorState.NO_GEOMETRY -> stringResource(R.string.corridor_no_geometry) to MaterialTheme.colorScheme.error
            CorridorState.NO_FIX, null -> stringResource(R.string.corridor_no_fix) to MaterialTheme.colorScheme.onSurface
        }
        Text(text, color = color, modifier = Modifier.testTag("corridor"))
        Field(stringResource(R.string.field_ticks), stringResource(R.string.ticks_value, state.ticks, state.freshFixTicks))
    }
}

@Composable
private fun NetworkCard(v: LiveValues) {
    Section(stringResource(R.string.section_network)) {
        Field(stringResource(R.string.field_operator), listOfNotNull(v.operatorName, v.operatorMccmnc).joinToString(" ").ifEmpty { null })
        Field(stringResource(R.string.field_sim), v.simMccmnc)
        Field(stringResource(R.string.field_rat), v.rat)
        Field(stringResource(R.string.field_override), v.displayOverride)
        Field(stringResource(R.string.field_service), v.inService?.let { stringResource(if (it) R.string.yes else R.string.no) })
        Field(stringResource(R.string.field_data), v.dataState)
        Field(stringResource(R.string.field_transport), v.transport)
        Field(stringResource(R.string.field_roaming), v.roaming?.let { stringResource(if (it) R.string.yes else R.string.no) })
    }
}

@Composable
private fun SignalCard(v: LiveValues) {
    Section(stringResource(R.string.section_signal)) {
        Field(stringResource(R.string.field_lte_rsrp), v.rsrp?.let { "$it dBm" })
        Field(stringResource(R.string.field_lte_rsrq), v.rsrq?.let { "$it dB" })
        Field(stringResource(R.string.field_lte_sinr), v.sinr?.let { "$it dB" })
        Field(stringResource(R.string.field_nr_rsrp), v.nrRsrp?.let { "$it dBm" })
        Field(stringResource(R.string.field_nr_rsrq), v.nrRsrq?.let { "$it dB" })
        Field(stringResource(R.string.field_nr_sinr), v.nrSinr?.let { "$it dB" })
        Field(stringResource(R.string.field_cell_id), v.cellId?.toString())
        Field(stringResource(R.string.field_pci), v.pci?.toString())
        Field(stringResource(R.string.field_band), v.band?.toString())
        Field(stringResource(R.string.field_arfcn), v.arfcn?.toString())
        Field(stringResource(R.string.field_cell_age), v.cellInfoAgeMs?.let { stringResource(R.string.ms_value, it) })
    }
}

@Composable
private fun TestsCard(v: LiveValues) {
    Section(stringResource(R.string.section_tests)) {
        val lat = v.latency
        Field(
            stringResource(R.string.field_latency),
            when {
                lat == null -> null
                lat.ok && lat.latencyMs != null -> stringResource(R.string.latency_value, lat.latencyMs, lat.ageS)
                else -> stringResource(R.string.test_failed, lat.error ?: "?", lat.ageS)
            },
        )
        Field(stringResource(R.string.field_colo), lat?.colo)
        val tp = v.throughput
        Field(
            stringResource(R.string.field_throughput),
            when {
                tp == null -> null
                tp.error != null -> stringResource(R.string.test_failed, tp.error, tp.ageS)
                else -> stringResource(
                    R.string.throughput_value,
                    tp.downKbps?.toString() ?: "-",
                    tp.upKbps?.toString() ?: "-",
                    tp.ageS,
                )
            },
        )
        Field(
            stringResource(R.string.field_battery),
            v.batteryPct?.let { pct ->
                if (v.charging == true) stringResource(R.string.battery_charging, pct) else stringResource(R.string.battery_value, pct)
            },
        )
    }
}
