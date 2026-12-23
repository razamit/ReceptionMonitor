package com.rzailabs.receptionmonitor.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import com.rzailabs.receptionmonitor.R
import com.rzailabs.receptionmonitor.ui.UploadRow
import com.rzailabs.receptionmonitor.ui.theme.AppSpacing

/** On the consent screen, while the server may hold rides of this phone: the way to them. */
@Composable
fun UploadedRidesEntry(onOpen: () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(AppSpacing.line)) {
        Text(stringResource(R.string.uploaded_rides_note), style = MaterialTheme.typography.bodyMedium)
        OutlinedButton(onClick = onOpen, modifier = Modifier.fillMaxWidth().testTag("uploaded_rides")) {
            Text(stringResource(R.string.uploaded_rides))
        }
    }
}

/**
 * The rides the server may hold, each with its ride ID, deletion code, status and Delete.
 * Needs no consent and leads nowhere else in the app: deleting is the rider's right also
 * after withdrawing (decision 28).
 */
@Composable
fun UploadedRidesView(rows: List<UploadRow>, onDelete: (Long) -> Unit, onBack: () -> Unit) {
    var confirm by remember { mutableStateOf<Long?>(null) }
    BackHandler(onBack = onBack)
    LazyColumn(
        Modifier.fillMaxSize().padding(horizontal = AppSpacing.screen),
        verticalArrangement = Arrangement.spacedBy(AppSpacing.block),
    ) {
        item { TextButton(onClick = onBack) { Text(stringResource(R.string.back)) } }
        item { Text(stringResource(R.string.uploaded_rides), style = MaterialTheme.typography.headlineSmall) }
        if (rows.isEmpty()) item { Text(stringResource(R.string.uploaded_rides_none)) }
        items(rows, key = { it.order }) { row -> UploadCard(row, onDelete = { confirm = row.order }) }
    }
    confirm?.let { order ->
        UploadDeleteDialog(onDismiss = { confirm = null }, onConfirm = { onDelete(order) })
    }
}
