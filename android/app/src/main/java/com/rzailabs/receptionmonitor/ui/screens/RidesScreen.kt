package com.rzailabs.receptionmonitor.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import com.rzailabs.receptionmonitor.R
import com.rzailabs.receptionmonitor.rides.FilterSummary
import com.rzailabs.receptionmonitor.ui.RideRow
import com.rzailabs.receptionmonitor.ui.UploadsUiState
import com.rzailabs.receptionmonitor.ui.label
import com.rzailabs.receptionmonitor.ui.theme.AppSpacing

/**
 * My rides: the rides in the upload queue (status, ride ID, deletion code, Delete), then
 * every recording on this phone with what the filter kept.
 */
@Composable
fun RidesScreen(
    rows: List<RideRow>,
    uploads: UploadsUiState,
    canExport: Boolean,
    onExport: (String) -> Unit,
    onDelete: (String) -> Unit,
    onDeleteUpload: (Long) -> Unit,
) {
    var confirmDelete by remember { mutableStateOf<String?>(null) }
    var confirmUploadDelete by remember { mutableStateOf<Long?>(null) }
    LazyColumn(
        Modifier.fillMaxSize().padding(horizontal = AppSpacing.screen),
        verticalArrangement = Arrangement.spacedBy(AppSpacing.block),
    ) {
        item { Column(Modifier.padding(top = AppSpacing.screen)) { UploadStateLine(uploads) } }
        if (uploads.rows.isNotEmpty()) {
            item { Text(stringResource(R.string.uploads_title), style = MaterialTheme.typography.titleMedium) }
            items(uploads.rows, key = { "u${it.order}" }) { row ->
                UploadCard(row, onDelete = { confirmUploadDelete = row.order })
            }
            item { Text(stringResource(R.string.recordings_title), style = MaterialTheme.typography.titleMedium) }
        }
        if (rows.isEmpty()) item { Text(stringResource(R.string.rides_empty)) }
        items(rows, key = { it.id }) { row ->
            RideCard(row, canExport, onExport, onDelete = { confirmDelete = row.id })
        }
    }
    confirmDelete?.let { id ->
        AlertDialog(
            onDismissRequest = { confirmDelete = null },
            text = { Text(stringResource(R.string.delete_confirm)) },
            confirmButton = {
                TextButton(onClick = {
                    confirmDelete = null
                    onDelete(id)
                }) { Text(stringResource(R.string.delete)) }
            },
            dismissButton = { TextButton(onClick = { confirmDelete = null }) { Text(stringResource(R.string.cancel)) } },
        )
    }
    confirmUploadDelete?.let { order ->
        AlertDialog(
            onDismissRequest = { confirmUploadDelete = null },
            text = { Text(stringResource(R.string.upload_delete_confirm)) },
            confirmButton = {
                TextButton(onClick = {
                    confirmUploadDelete = null
                    onDeleteUpload(order)
                }) { Text(stringResource(R.string.delete)) }
            },
            dismissButton = { TextButton(onClick = { confirmUploadDelete = null }) { Text(stringResource(R.string.cancel)) } },
        )
    }
}

@Composable
private fun RideCard(row: RideRow, canExport: Boolean, onExport: (String) -> Unit, onDelete: () -> Unit) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(AppSpacing.screen), verticalArrangement = Arrangement.spacedBy(AppSpacing.line)) {
            Text(row.started, style = MaterialTheme.typography.titleMedium)
            val duration = if (row.recording) stringResource(R.string.ride_recording) else row.duration ?: stringResource(R.string.unknown)
            Text(stringResource(R.string.ride_duration, duration))
            Text(stringResource(R.string.ride_ticks, row.ticks, row.fixTicks))
            row.endReason?.let { Text(stringResource(R.string.ride_end, it.label())) }
            if (row.finished) Text(filterLine(row.filter))
            if (row.finished) {
                Row(horizontalArrangement = Arrangement.spacedBy(AppSpacing.block)) {
                    if (canExport && !row.purged) {
                        TextButton(onClick = { onExport(row.id) }) { Text(stringResource(R.string.export_debug)) }
                    }
                    TextButton(onClick = onDelete) { Text(stringResource(R.string.delete)) }
                }
            }
        }
    }
}

@Composable
private fun filterLine(f: FilterSummary?): String = when (f) {
    null -> stringResource(R.string.filter_running)
    is FilterSummary.Kept -> if (f.rides == 0) {
        stringResource(R.string.filter_none_kept)
    } else {
        stringResource(R.string.filter_kept, f.rides, "%.1f".format(f.keptKm), f.samples, f.stations.joinToString(" - "))
    }
    is FilterSummary.Failed -> stringResource(R.string.filter_failed, f.code)
    FilterSummary.NoTicks -> stringResource(R.string.ride_purged)
    FilterSummary.NoGeometry -> stringResource(R.string.corridor_no_geometry)
}
