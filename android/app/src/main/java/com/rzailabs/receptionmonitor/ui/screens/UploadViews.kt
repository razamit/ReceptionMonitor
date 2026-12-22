package com.rzailabs.receptionmonitor.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import com.rzailabs.receptionmonitor.R
import com.rzailabs.receptionmonitor.ui.UploadRow
import com.rzailabs.receptionmonitor.ui.UploadsUiState
import com.rzailabs.receptionmonitor.ui.statusText
import com.rzailabs.receptionmonitor.ui.theme.AppSpacing

/** Settings: the "Upload rides" switch, or why there is none. */
@Composable
fun UploadSwitch(state: UploadsUiState, onToggle: (Boolean) -> Unit) {
    if (!state.available) {
        Text(stringResource(R.string.upload_unavailable))
        return
    }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(stringResource(R.string.upload_switch), Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
        Switch(checked = state.enabled, onCheckedChange = onToggle)
    }
    Text(stringResource(R.string.upload_switch_note), style = MaterialTheme.typography.bodyMedium)
}

/** My rides: the line above the list about uploads. */
@Composable
fun UploadStateLine(state: UploadsUiState) {
    val text = when {
        !state.available -> R.string.upload_unavailable
        !state.enabled -> R.string.upload_off
        else -> R.string.upload_on
    }
    Text(stringResource(text), style = MaterialTheme.typography.bodyMedium)
}

/** One ride in the upload queue, with its ride ID and deletion code to copy. */
@Composable
fun UploadCard(row: UploadRow, onDelete: () -> Unit) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(AppSpacing.screen), verticalArrangement = Arrangement.spacedBy(AppSpacing.line)) {
            Text(stringResource(R.string.upload_route, row.fromStation, row.toStation), style = MaterialTheme.typography.titleMedium)
            Text(stringResource(R.string.upload_hour, row.startedHour))
            Text(statusLine(row))
            if (row.showCode) {
                SelectionContainer {
                    Column {
                        Text(stringResource(R.string.upload_ride_id, row.rideId.orEmpty()))
                        row.deletionCode?.let { Text(stringResource(R.string.upload_code, it)) }
                    }
                }
            }
            if (row.canDelete) TextButton(onClick = onDelete) { Text(stringResource(R.string.delete)) }
        }
    }
}

/** Asks before a ride is deleted from the phone and the server. */
@Composable
fun UploadDeleteDialog(onDismiss: () -> Unit, onConfirm: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        text = { Text(stringResource(R.string.upload_delete_confirm)) },
        confirmButton = {
            TextButton(
                onClick = {
                    onDismiss()
                    onConfirm()
                },
                modifier = Modifier.testTag("confirm_delete"),
            ) { Text(stringResource(R.string.delete)) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.cancel)) } },
    )
}

/** A delete that could not be stored: nothing is shown as deleted, the rider tries again. */
@Composable
fun DeleteFailedDialog(onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        text = { Text(stringResource(R.string.delete_not_saved)) },
        confirmButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.ok)) } },
    )
}

@Composable
private fun statusLine(row: UploadRow): String {
    val text = row.statusText()
    return if (text.arg == null) stringResource(text.id) else stringResource(text.id, text.arg)
}
