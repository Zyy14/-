package com.whispr.ui.feedback

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import com.whispr.domain.social.SwActionResult
import com.whispr.domain.social.SwProfileUseCase
import com.whispr.ui.chrome.Field
import com.whispr.ui.chrome.PrimaryButton
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.SubpageHeader
import com.whispr.ui.chrome.TokenText
import com.whispr.ui.token.LocalTokens
import com.whispr.ui.token.SwTokens
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

data class SwFeedbackState(
    val category: String = "idea",
    val message: String = "",
    val contact: String = "",
    val notice: String = "",
    val sending: Boolean = false,
)

sealed interface SwFeedbackUiModel {
    data class SwLoading(val state: SwFeedbackState) : SwFeedbackUiModel
    data class SwReady(val state: SwFeedbackState) : SwFeedbackUiModel
    data class SwError(val message: String, val state: SwFeedbackState) : SwFeedbackUiModel
}

class SwFeedbackPresenter(private val useCase: SwProfileUseCase, private val onBack: () -> Unit) {
    var uiModel by mutableStateOf<SwFeedbackUiModel>(SwFeedbackUiModel.SwReady(SwFeedbackState()))
        private set
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val state: SwFeedbackState
        get() = when (val model = uiModel) {
            is SwFeedbackUiModel.SwLoading -> model.state
            is SwFeedbackUiModel.SwReady -> model.state
            is SwFeedbackUiModel.SwError -> model.state
        }

    fun intent(block: SwFeedbackIntent.() -> Unit) {
        SwFeedbackIntent(
            onBack = onBack,
            onCategory = { update(state.copy(category = it)) },
            onMessage = { update(state.copy(message = it, notice = "")) },
            onContact = { update(state.copy(contact = it)) },
            onSubmit = { submit() },
            onDismiss = {
                if (uiModel is SwFeedbackUiModel.SwLoading) return@SwFeedbackIntent
                uiModel = SwFeedbackUiModel.SwReady(state.copy(sending = false, notice = ""))
            },
        ).block()
    }

    private fun update(next: SwFeedbackState) {
        if (uiModel is SwFeedbackUiModel.SwLoading) return
        uiModel = SwFeedbackUiModel.SwReady(next)
    }

    private fun submit() {
        if (uiModel is SwFeedbackUiModel.SwLoading) return
        val message = state.message.trim()
        if (message.isEmpty()) {
            update(state.copy(notice = "Write a message first"))
            return
        }
        val snapshot = state
        uiModel = SwFeedbackUiModel.SwLoading(state.copy(sending = true, notice = ""))
        scope.launch {
            val result = useCase.swFuncFeedback("[${snapshot.category}] $message", snapshot.contact.trim())
            uiModel = if (result is SwActionResult.SwFailed) {
                SwFeedbackUiModel.SwError(result.swVarMessage, snapshot.copy(sending = false))
            } else {
                SwFeedbackUiModel.SwReady(snapshot.copy(message = "", contact = "", sending = false, notice = "Thanks, we received it"))
            }
        }
    }
}

class SwFeedbackIntent(
    val onBack: () -> Unit,
    val onCategory: (String) -> Unit,
    val onMessage: (String) -> Unit,
    val onContact: (String) -> Unit,
    val onSubmit: () -> Unit,
    val onDismiss: () -> Unit,
)

@Composable
fun FeedbackContent(model: SwFeedbackUiModel, intent: (SwFeedbackIntent.() -> Unit) -> Unit) {
    val tokens = LocalTokens.current
    val state = when (model) {
        is SwFeedbackUiModel.SwLoading -> model.state
        is SwFeedbackUiModel.SwReady -> model.state
        is SwFeedbackUiModel.SwError -> model.state
    }
    val sending = model is SwFeedbackUiModel.SwLoading
    ScreenBackground {
        Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(tokens.spaceMedium)) {
            SubpageHeader("Feedback", onBack = { intent { onBack() } })
            Column(Modifier.padding(horizontal = tokens.spaceLarge), verticalArrangement = Arrangement.spacedBy(tokens.spaceMedium)) {
                TokenText("We're listening", tokens.pageTitle)
                Row(horizontalArrangement = Arrangement.spacedBy(tokens.spaceSmall)) {
                    listOf("idea", "issue", "feeling").forEach { category ->
                        val selected = state.category == category
                        Box(
                            Modifier.clip(RoundedCornerShape(tokens.radiusCircle)).background(if (selected) tokens.moodCalm else tokens.cardBase).clickable(enabled = !sending) { intent { onCategory(category) } }.padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall),
                        ) {
                            TokenText(category, tokens.moodTag.copy(color = if (selected) tokens.backgroundStart else tokens.textSecondary))
                        }
                    }
                }
                Field(state.message, "Message", { if (!sending) intent { onMessage(it) } }, singleLine = false)
                Field(state.contact, "Contact (optional)", { if (!sending) intent { onContact(it) } })
                if (model is SwFeedbackUiModel.SwError) {
                    TokenText(model.message, tokens.cardSubtitle)
                    Box(Modifier.clickable { intent { onDismiss() } }) { TokenText("Dismiss", tokens.listTitle.copy(color = tokens.textAccent)) }
                } else if (state.notice.isNotBlank()) {
                    TokenText(state.notice, tokens.cardSubtitle)
                }
                PrimaryButton(if (sending) "Sending" else "Submit Feedback", enabled = !sending) { intent { onSubmit() } }
            }
        }
    }
}

private class SwFeedbackPreviewProvider : PreviewParameterProvider<SwFeedbackUiModel> {
    override val values = sequenceOf(
        SwFeedbackUiModel.SwReady(SwFeedbackState()),
        SwFeedbackUiModel.SwLoading(SwFeedbackState(sending = true)),
        SwFeedbackUiModel.SwError("Couldn't send feedback", SwFeedbackState(message = "Hello")),
    )
}

@Preview
@Composable
private fun FeedbackPreview(@PreviewParameter(SwFeedbackPreviewProvider::class) model: SwFeedbackUiModel) {
    androidx.compose.runtime.CompositionLocalProvider(LocalTokens provides SwTokens.whispr()) {
        FeedbackContent(model) {}
    }
}
