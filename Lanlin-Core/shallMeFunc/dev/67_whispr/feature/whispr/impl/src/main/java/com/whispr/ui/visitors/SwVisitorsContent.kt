package com.whispr.ui.visitors

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import com.whispr.domain.social.SwProfileUseCase
import com.whispr.domain.social.SwVisitorRow
import com.whispr.ui.chrome.Avatar
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.StatusBlock
import com.whispr.ui.chrome.SubpageHeader
import com.whispr.ui.chrome.TokenText
import com.whispr.ui.chrome.TrackLoading
import com.whispr.ui.token.LocalTokens
import com.whispr.ui.token.SwTokens
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

data class SwVisitorsState(val rows: List<SwVisitorRow>)

sealed interface SwVisitorsUiModel {
    data object SwLoading : SwVisitorsUiModel
    data class SwReady(val state: SwVisitorsState) : SwVisitorsUiModel
    data class SwError(val message: String) : SwVisitorsUiModel
}

class SwVisitorsPresenter(
    private val useCase: SwProfileUseCase,
    private val onBack: () -> Unit,
    private val onOpen: (String) -> Unit,
) {
    var uiModel by mutableStateOf<SwVisitorsUiModel>(SwVisitorsUiModel.SwLoading)
        private set
    private var started = false
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    fun start() {
        if (started) return
        started = true
        scope.launch { load() }
    }

    fun intent(block: SwVisitorsIntent.() -> Unit) {
        SwVisitorsIntent(
            onRetry = { scope.launch { load() } },
            onBack = onBack,
            onOpen = onOpen,
        ).block()
    }

    private suspend fun load() {
        uiModel = SwVisitorsUiModel.SwLoading
        uiModel = try {
            SwVisitorsUiModel.SwReady(SwVisitorsState(useCase.swFuncVisitors()))
        } catch (error: Exception) {
            SwVisitorsUiModel.SwError(error.message ?: "Couldn't load visitors")
        }
    }
}

class SwVisitorsIntent(val onRetry: () -> Unit, val onBack: () -> Unit, val onOpen: (String) -> Unit)

@Composable
fun VisitorsContent(model: SwVisitorsUiModel, intent: (SwVisitorsIntent.() -> Unit) -> Unit) {
    val tokens = LocalTokens.current
    ScreenBackground {
        Column(Modifier.fillMaxSize()) {
            SubpageHeader("Visitors", onBack = { intent { onBack() } })
            when (model) {
                SwVisitorsUiModel.SwLoading -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { TrackLoading() }
                is SwVisitorsUiModel.SwError -> StatusBlock(Icons.Outlined.ErrorOutline, "Something went wrong", model.message, "Retry") { intent { onRetry() } }
                is SwVisitorsUiModel.SwReady -> if (model.state.rows.isEmpty()) {
                    StatusBlock(Icons.Outlined.Visibility, "No visitors yet", "People who look at your profile will show up here.")
                } else {
                    LazyColumn(Modifier.padding(tokens.spaceMedium), verticalArrangement = Arrangement.spacedBy(tokens.spaceSmall)) {
                        items(model.state.rows, key = { it.swVarUserId }) { row ->
                            Row(
                                Modifier.fillMaxWidth().clip(RoundedCornerShape(tokens.radiusMedium)).background(tokens.cardBase.copy(alpha = 0.7f)).clickable { intent { onOpen(row.swVarUserId) } }.padding(tokens.spaceMedium),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Avatar(row.swVarAvatar, row.swVarNickname, tokens.avatarLarge)
                                Column(Modifier.padding(start = tokens.spaceMedium).weight(1f)) {
                                    TokenText(row.swVarNickname, tokens.listTitle, maxLines = 1)
                                    TokenText(listOfNotNull(row.swVarAge.ifBlank { null }, "${row.swVarTimes} visits").joinToString(" · "), tokens.cardSubtitle, maxLines = 1)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

private class SwVisitorsPreviewProvider : PreviewParameterProvider<SwVisitorsUiModel> {
    override val values = sequenceOf(
        SwVisitorsUiModel.SwReady(SwVisitorsState(emptyList())),
        SwVisitorsUiModel.SwError("Couldn't load visitors"),
    )
}

@Preview
@Composable
private fun VisitorsPreview(@PreviewParameter(SwVisitorsPreviewProvider::class) model: SwVisitorsUiModel) {
    androidx.compose.runtime.CompositionLocalProvider(LocalTokens provides SwTokens.whispr()) {
        VisitorsContent(model) {}
    }
}
