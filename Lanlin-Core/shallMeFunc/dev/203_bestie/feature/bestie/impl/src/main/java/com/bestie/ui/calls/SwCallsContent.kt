package com.bestie.ui.calls

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.ui.Alignment
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.PhoneDisabled
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import com.bestie.ui.chrome.swFuncGlyph
import com.bestie.ui.chrome.swFuncLabel
import com.bestie.ui.chrome.swFuncModelBody
import com.bestie.ui.model.SwUiModel
import com.bestie.ui.token.SwTokens

class SwCallsState(val swVarRecords: List<String> = emptyList())

@Composable
fun swFuncCallsContent(model: SwUiModel<SwCallsState>, modifier: Modifier = Modifier) {
    Column(modifier.fillMaxSize().background(SwTokens.beige)) {
        Box(Modifier.fillMaxWidth().background(SwTokens.cream).padding(SwTokens.spaceL)) {
            swFuncLabel("Call History", SwTokens.titleMedium)
        }
        swFuncModelBody(model) { state ->
            if (state.swVarRecords.isEmpty()) {
                Column(
                    Modifier.fillMaxSize(),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.Center,
                ) {
                    swFuncGlyph(Icons.Outlined.PhoneDisabled, SwTokens.grayText.copy(alpha = 0.5f), null, Modifier.size(SwTokens.spaceXxl + SwTokens.spaceXl))
                    swFuncLabel("No call history yet", SwTokens.bodyLarge.copy(color = SwTokens.grayText), TextAlign.Center)
                    swFuncLabel("Start a voice call to see it here", SwTokens.caption, TextAlign.Center)
                }
            }
        }
    }
}

private class SwCallsPreviewProvider : PreviewParameterProvider<SwUiModel<SwCallsState>> {
    override val values = sequenceOf(SwUiModel.SwLoading, SwUiModel.SwReady(SwCallsState()))
}

@Preview
@Composable
private fun swFuncCallsPreview(@PreviewParameter(SwCallsPreviewProvider::class) model: SwUiModel<SwCallsState>) {
    swFuncCallsContent(model)
}
