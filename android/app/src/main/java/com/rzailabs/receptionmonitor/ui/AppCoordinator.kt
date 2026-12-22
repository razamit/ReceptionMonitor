package com.rzailabs.receptionmonitor.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue

enum class Tab { STATUS, RIDES, SETTINGS }

/** Which screen shows. Consent comes before everything else and is not a tab. */
class AppCoordinator {
    var tab by mutableStateOf(Tab.STATUS)
    var showPolicy by mutableStateOf(false)
}
