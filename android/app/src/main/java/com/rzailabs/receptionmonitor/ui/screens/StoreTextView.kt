package com.rzailabs.receptionmonitor.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.rzailabs.receptionmonitor.consent.TextBlock
import com.rzailabs.receptionmonitor.ui.theme.AppSpacing

/** Lays out the blocks of a W31 text. */
@Composable
fun StoreTextView(blocks: List<TextBlock>, modifier: Modifier = Modifier) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(AppSpacing.line)) {
        for (b in blocks) {
            when (b) {
                is TextBlock.Title -> Text(b.text, style = MaterialTheme.typography.headlineSmall)
                is TextBlock.Heading -> Text(
                    b.text,
                    style = MaterialTheme.typography.titleMedium,
                    modifier = Modifier.padding(top = AppSpacing.block),
                )
                is TextBlock.Paragraph -> Text(b.text, style = MaterialTheme.typography.bodyMedium)
                is TextBlock.Bullet -> Row(Modifier.padding(start = 8.dp)) {
                    Text("\u2022  ", style = MaterialTheme.typography.bodyMedium)
                    Text(b.text, style = MaterialTheme.typography.bodyMedium)
                }
            }
        }
    }
}
