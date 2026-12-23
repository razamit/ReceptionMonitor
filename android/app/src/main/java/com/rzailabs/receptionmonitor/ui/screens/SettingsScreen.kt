package com.rzailabs.receptionmonitor.ui.screens

import androidx.annotation.StringRes
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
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
import com.rzailabs.receptionmonitor.ui.UploadsUiState
import com.rzailabs.receptionmonitor.ui.theme.AppSpacing

/** Versions shown on the settings screen. */
data class AboutInfo(
    val appVersion: String,
    val consentVersion: Int,
    val filterVersion: Int?,
    val geomVersion: String?,
    val debugBuild: Boolean,
)

@Composable
fun SettingsScreen(
    about: AboutInfo,
    uploads: UploadsUiState,
    onToggleUpload: (Boolean) -> Unit,
    onShowPolicy: () -> Unit,
    onWithdraw: () -> Unit,
) {
    var confirm by remember { mutableStateOf(false) }
    Column(
        Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(AppSpacing.screen),
        verticalArrangement = Arrangement.spacedBy(AppSpacing.block),
    ) {
        UploadSwitch(uploads, onToggleUpload)
        Text(stringResource(R.string.language_hint), style = MaterialTheme.typography.bodyMedium)
        OutlinedButton(onClick = onShowPolicy, modifier = Modifier.fillMaxWidth()) { Text(stringResource(R.string.privacy_policy)) }
        OutlinedButton(onClick = { confirm = true }, modifier = Modifier.fillMaxWidth()) { Text(stringResource(R.string.withdraw)) }
        Text(stringResource(R.string.versions_title), style = MaterialTheme.typography.titleMedium)
        Text(stringResource(R.string.version_app, about.appVersion + if (about.debugBuild) " (debug)" else ""))
        Text(stringResource(R.string.version_consent, about.consentVersion))
        Text(stringResource(R.string.version_filter, about.filterVersion?.toString() ?: "-", about.geomVersion ?: "-"))
    }
    if (confirm) {
        AlertDialog(
            onDismissRequest = { confirm = false },
            text = { Text(stringResource(R.string.withdraw_confirm)) },
            confirmButton = {
                TextButton(
                    onClick = {
                        confirm = false
                        onWithdraw()
                    },
                    modifier = Modifier.testTag("confirm_withdraw"),
                ) { Text(stringResource(R.string.withdraw)) }
            },
            dismissButton = { TextButton(onClick = { confirm = false }) { Text(stringResource(R.string.cancel)) } },
        )
    }
}

/** The rider withdrew consent or moved the upload switch, and it is not on the disk. */
@Composable
fun NotSavedDialog(@StringRes text: Int, onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        text = { Text(stringResource(text)) },
        confirmButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.ok)) } },
    )
}
