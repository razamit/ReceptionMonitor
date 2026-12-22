package com.rzailabs.receptionmonitor.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.rzailabs.receptionmonitor.R
import com.rzailabs.receptionmonitor.consent.ConsentText
import com.rzailabs.receptionmonitor.consent.ConsentViewModel
import com.rzailabs.receptionmonitor.ui.UploadRow
import com.rzailabs.receptionmonitor.ui.theme.AppSpacing

/**
 * Shown before the first recording, again when the consent text changes, and after a
 * withdrawal. [uploaded] are the rides the server may hold: with any, the screen has an
 * entry to their list, usable without agreeing.
 */
@Composable
fun ConsentScreen(
    viewModel: ConsentViewModel,
    policy: ConsentText?,
    uploaded: List<UploadRow>,
    onDeleteUpload: (Long) -> Unit,
    onAccepted: () -> Unit,
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    Surface(Modifier.fillMaxSize()) {
        if (state.showUploaded) {
            Box(Modifier.fillMaxSize().safeDrawingPadding()) {
                UploadedRidesView(uploaded, onDeleteUpload, onBack = { viewModel.showUploaded(false) })
            }
            return@Surface
        }
        Column(
            Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()).padding(AppSpacing.screen),
            verticalArrangement = Arrangement.spacedBy(AppSpacing.block),
        ) {
            if (state.showPolicy) {
                TextButton(onClick = { viewModel.showPolicy(false) }) { Text(stringResource(R.string.back)) }
                if (policy != null) StoreTextView(policy.blocks) else Text(stringResource(R.string.text_missing))
                return@Column
            }
            if (uploaded.isNotEmpty()) UploadedRidesEntry(onOpen = { viewModel.showUploaded(true) })
            val text = state.text
            if (text == null) {
                Text(stringResource(R.string.text_missing), color = MaterialTheme.colorScheme.error)
                return@Column
            }
            StoreTextView(text.blocks)
            Row(
                Modifier.fillMaxWidth().testTag("consent_checkbox").toggleable(
                    value = state.checked,
                    role = Role.Checkbox,
                    onValueChange = viewModel::setChecked,
                ),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Checkbox(checked = state.checked, onCheckedChange = null)
                Text(text.checkboxLabel ?: "", style = MaterialTheme.typography.bodyMedium)
            }
            Button(
                onClick = { if (viewModel.onContinue()) onAccepted() },
                enabled = state.canContinue,
                modifier = Modifier.fillMaxWidth().testTag("consent_continue"),
            ) { Text(stringResource(R.string.consent_continue)) }
            TextButton(onClick = { viewModel.showPolicy(true) }, modifier = Modifier.fillMaxWidth()) {
                Text(stringResource(R.string.privacy_policy))
            }
        }
    }
}
