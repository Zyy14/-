package com.whispr.ui.chrome

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import com.whispr.domain.social.SwReportReason
import com.whispr.ui.token.LocalTokens

@Composable
fun ReportSheet(
    reasons: List<SwReportReason>,
    picked: String,
    note: String,
    onPick: (String) -> Unit,
    onNote: (String) -> Unit,
    onClose: () -> Unit,
    onSubmit: () -> Unit,
) {
    val tokens = LocalTokens.current
    Box(Modifier.fillMaxSize().background(tokens.shadow).clickable(onClick = onClose), contentAlignment = Alignment.BottomCenter) {
        Column(
            Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(topStart = tokens.radiusLarge, topEnd = tokens.radiusLarge))
                .background(tokens.backgroundEnd)
                .clickable(enabled = false) {}
                .padding(tokens.spaceLarge),
            verticalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
        ) {
            TokenText("Report", tokens.pageTitle)
            Column(
                Modifier.heightIn(max = 240.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
            ) {
                if (reasons.isEmpty()) {
                    TrackLoading()
                } else {
                    reasons.forEach { reason ->
                        val selected = reason.swVarType == picked
                        Box(
                            Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(tokens.radiusMedium))
                                .background(if (selected) tokens.cardHighlight else tokens.cardBase)
                                .clickable { onPick(reason.swVarType) }
                                .padding(tokens.spaceMedium),
                        ) {
                            TokenText(reason.swVarName, tokens.listTitle.copy(color = if (selected) tokens.textPrimary else tokens.textSecondary))
                        }
                    }
                }
            }
            Field(note, "Add a note", onNote, singleLine = false)
            PrimaryButton("Send", enabled = picked.isNotBlank(), onClick = onSubmit)
            Box(Modifier.clickable(onClick = onClose).padding(vertical = tokens.spaceSmall)) {
                TokenText("Cancel", tokens.cardSubtitle)
            }
        }
    }
}
