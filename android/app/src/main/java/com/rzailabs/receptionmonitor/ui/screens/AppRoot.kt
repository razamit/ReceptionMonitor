package com.rzailabs.receptionmonitor.ui.screens

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import com.rzailabs.receptionmonitor.R
import com.rzailabs.receptionmonitor.consent.ConsentText
import com.rzailabs.receptionmonitor.permissions.PermissionStep
import com.rzailabs.receptionmonitor.ui.AppCoordinator
import com.rzailabs.receptionmonitor.ui.RecorderUiState
import com.rzailabs.receptionmonitor.ui.RideRow
import com.rzailabs.receptionmonitor.ui.Tab
import com.rzailabs.receptionmonitor.ui.UploadsUiState
import com.rzailabs.receptionmonitor.ui.theme.AppSpacing

/** Everything the app shell needs from the activity, gathered so the shell holds no logic. */
class AppActions(
    val onStart: () -> Unit,
    val onStop: () -> Unit,
    val onOpenLocationSettings: () -> Unit,
    val onConfirmPrompt: () -> Unit,
    val onDismissPrompt: () -> Unit,
    val onExport: (String) -> Unit,
    val onDelete: (String) -> Unit,
    val onDeleteUpload: (Long) -> Unit,
    val onToggleUpload: (Boolean) -> Unit,
    val onWithdraw: () -> Unit,
)

@Composable
fun AppRoot(
    nav: AppCoordinator,
    recorder: RecorderUiState,
    rows: List<RideRow>,
    uploads: UploadsUiState,
    prompt: PermissionStep?,
    locationMissing: Boolean,
    locationOff: Boolean,
    canExport: Boolean,
    policy: ConsentText?,
    about: AboutInfo,
    actions: AppActions,
) {
    Scaffold(
        bottomBar = {
            NavigationBar {
                NavItem(nav, Tab.STATUS, R.string.tab_status, R.drawable.ic_tab_status)
                NavItem(nav, Tab.RIDES, R.string.tab_rides, R.drawable.ic_tab_rides)
                NavItem(nav, Tab.SETTINGS, R.string.tab_settings, R.drawable.ic_tab_settings)
            }
        },
    ) { inner ->
        Box(Modifier.fillMaxSize().padding(inner)) {
            if (nav.showPolicy) {
                Column(Modifier.verticalScroll(rememberScrollState()).padding(AppSpacing.screen)) {
                    TextButton(onClick = { nav.showPolicy = false }) { Text(stringResource(R.string.back)) }
                    if (policy != null) StoreTextView(policy.blocks) else Text(stringResource(R.string.text_missing))
                }
                return@Box
            }
            when (nav.tab) {
                Tab.STATUS -> StatusScreen(recorder, locationMissing, locationOff, actions.onStart, actions.onStop, actions.onOpenLocationSettings)
                Tab.RIDES -> RidesScreen(rows, uploads, canExport, actions.onExport, actions.onDelete, actions.onDeleteUpload)
                Tab.SETTINGS -> SettingsScreen(
                    about,
                    uploads,
                    onToggleUpload = actions.onToggleUpload,
                    onShowPolicy = { nav.showPolicy = true },
                    onWithdraw = actions.onWithdraw,
                )
            }
        }
    }
    prompt?.let { PermissionDialog(it, actions.onConfirmPrompt, actions.onDismissPrompt) }
}

@Composable
private fun androidx.compose.foundation.layout.RowScope.NavItem(nav: AppCoordinator, tab: Tab, label: Int, icon: Int) {
    NavigationBarItem(
        selected = nav.tab == tab,
        onClick = {
            nav.showPolicy = false
            nav.tab = tab
        },
        icon = { Icon(painterResource(icon), contentDescription = null) },
        label = { Text(stringResource(label)) },
    )
}

@Composable
private fun PermissionDialog(step: PermissionStep, onConfirm: () -> Unit, onDismiss: () -> Unit) {
    val (title, body, button) = when (step) {
        PermissionStep.EXPLAIN_LOCATION -> Triple(R.string.perm_location_title, R.string.perm_location_body, R.string.perm_continue)
        PermissionStep.EXPLAIN_PRECISE -> Triple(R.string.perm_precise_title, R.string.perm_precise_body, R.string.perm_continue)
        PermissionStep.LOCATION_BLOCKED -> Triple(R.string.perm_blocked_title, R.string.perm_blocked_body, R.string.perm_open_settings)
        PermissionStep.EXPLAIN_NOTIFICATIONS -> Triple(R.string.perm_notif_title, R.string.perm_notif_body, R.string.perm_continue)
        PermissionStep.READY -> return
    }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(title)) },
        text = { Text(stringResource(body)) },
        confirmButton = { TextButton(onClick = onConfirm) { Text(stringResource(button)) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.not_now)) } },
    )
}
