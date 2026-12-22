package com.rzailabs.receptionmonitor.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

/**
 * All styling of the app lives here until the Paper designs (W15) are approved.
 * Material 3 defaults, light only, with the project's blue accent (decision 9).
 */
object AppColors {
    val Accent = Color(0xFF2563EB)
    val OnAccent = Color.White
    val Good = Color(0xFF15803D)
    val Warn = Color(0xFFB45309)
}

object AppSpacing {
    val screen = 16.dp
    val block = 12.dp
    val line = 4.dp
}

private val colors = lightColorScheme(
    primary = AppColors.Accent,
    onPrimary = AppColors.OnAccent,
    secondary = AppColors.Accent,
)

@Composable
fun AppTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = colors, typography = Typography(), content = content)
}
