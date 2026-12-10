package com.whispr.ui.likes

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
import androidx.compose.material.icons.outlined.FavoriteBorder
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.unit.dp
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import com.whispr.domain.social.SwActionResult
import com.whispr.domain.social.SwLikesUseCase
import com.whispr.domain.social.SwPersonCard
import com.whispr.domain.social.SwProfileSnapshot
import com.whispr.net.SwNetCode
import com.whispr.ui.chrome.Avatar
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.StatusBlock
import com.whispr.ui.chrome.TokenText
import com.whispr.ui.chrome.TrackLoading
import com.whispr.ui.pay.payKind
import com.whispr.ui.token.LocalTokens
import com.whispr.ui.token.SwTokens
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

data class SwLikesState(val people: List<SwPersonCard>, val mine: Boolean, val vip: Boolean, val notice: String = "")

sealed interface SwLikesUiModel {
    data object SwLoading : SwLikesUiModel
    data class SwReady(val state: SwLikesState) : SwLikesUiModel
    data class SwError(val message: String) : SwLikesUiModel
}

class SwLikesPresenter(
    private val likes: SwLikesUseCase,
    private val onOpen: (SwPersonCard) -> Unit,
    private val onPay: (String, String) -> Unit,
    private val onConnect: (SwPersonCard, SwProfileSnapshot) -> Unit,
    private val onFlashPage: (SwPersonCard, SwProfileSnapshot) -> Unit,
) {
    var uiModel by mutableStateOf<SwLikesUiModel>(SwLikesUiModel.SwLoading)
        private set
    private var started = false
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    fun start() {
        if (started) return
        started = true
        scope.launch { load(false) }
    }

    fun intent(block: SwLikesIntent.() -> Unit) {
        val ready = uiModel as? SwLikesUiModel.SwReady
        SwLikesIntent(
            onRetry = { scope.launch { load(ready?.state?.mine == true) } },
            onTab = { mine -> scope.launch { load(mine) } },
            onOpen = onOpen,
            onAskFlash = { card -> scope.launch { openFlash(card) } },
            onUnlock = { card -> scope.launch { unlock(card) } },
        ).block()
    }

    private suspend fun openFlash(card: SwPersonCard) {
        val me = runCatching { likes.swFuncProfile() }.getOrDefault(SwProfileSnapshot())
        if (!me.swVarUsedFlash && me.swVarFreeFlash > 0) onConnect(card, me) else onFlashPage(card, me)
    }

    private suspend fun load(mine: Boolean) {
        uiModel = SwLikesUiModel.SwLoading
        uiModel = try {
            val profile = likes.swFuncProfile()
            SwLikesUiModel.SwReady(SwLikesState(likes.swFuncLoad(mine), mine, profile.swVarVip))
        } catch (error: Exception) {
            SwLikesUiModel.SwError(error.message ?: "Couldn't load likes")
        }
    }

    private suspend fun unlock(card: SwPersonCard) {
        val ready = uiModel as? SwLikesUiModel.SwReady ?: return
        when (val result = likes.swFuncUnlock(card)) {
            is SwActionResult.SwNeedPay -> onPay(payKind(result.swVarCode, ready.state.vip), if (result.swVarCode == SwNetCode.FLASHCHAT_LIMIT) "fc_limit" else "wlm_vip_model")
            is SwActionResult.SwFailed -> uiModel = ready.copy(state = ready.state.copy(notice = result.swVarMessage))
            else -> load(ready.state.mine)
        }
    }
}

class SwLikesIntent(
    val onRetry: () -> Unit,
    val onTab: (Boolean) -> Unit,
    val onOpen: (SwPersonCard) -> Unit,
    val onAskFlash: (SwPersonCard) -> Unit,
    val onUnlock: (SwPersonCard) -> Unit,
)

@Composable
fun LikesContent(model: SwLikesUiModel, intent: (SwLikesIntent.() -> Unit) -> Unit) {
    val tokens = LocalTokens.current
    ScreenBackground {
        Column(Modifier.fillMaxSize().padding(bottom = 88.dp)) {
            TokenText("Likes", tokens.pageTitle, modifierPadding = tokens)
            when (model) {
                SwLikesUiModel.SwLoading -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { TrackLoading() }
                is SwLikesUiModel.SwError -> StatusBlock(Icons.Outlined.ErrorOutline, "Something went wrong", model.message, "Retry") { intent { onRetry() } }
                is SwLikesUiModel.SwReady -> {
                    Row(Modifier.padding(horizontal = tokens.spaceMedium), horizontalArrangement = Arrangement.spacedBy(tokens.spaceSmall)) {
                        Chip("Liked you", !model.state.mine, tokens) { intent { onTab(false) } }
                        Chip("You liked", model.state.mine, tokens) { intent { onTab(true) } }
                    }
                    if (model.state.people.isEmpty()) {
                        StatusBlock(Icons.Outlined.FavoriteBorder, "No likes yet", "People who reach out will gather here.")
                    } else {
                        LazyColumn(Modifier.padding(tokens.spaceMedium), verticalArrangement = Arrangement.spacedBy(tokens.spaceMedium)) {
                            items(model.state.people, key = { it.swVarUserId }) { person ->
                                Row(
                                    Modifier.fillMaxWidth().clip(RoundedCornerShape(tokens.radiusLarge)).background(tokens.cardBase.copy(alpha = 0.7f)).padding(tokens.spaceMedium),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Box(Modifier.clickable { intent { onOpen(person) } }) {
                                        Avatar(person.swVarCover.ifBlank { person.swVarAvatar }, person.swVarNickname, tokens.avatarXLarge)
                                    }
                                    Column(Modifier.padding(start = tokens.spaceMedium).weight(1f)) {
                                        TokenText(person.swVarNickname, tokens.characterName, maxLines = 1)
                                        TokenText(listOfNotNull(person.swVarAge.takeIf { it > 0 }?.toString(), person.swVarDistance.ifBlank { null }).joinToString(" · "), tokens.cardSubtitle, maxLines = 1)
                                    }
                                    Box(
                                        Modifier.clip(RoundedCornerShape(tokens.radiusCircle)).background(tokens.bubbleUser).clickable {
                                            if (model.state.mine) intent { onAskFlash(person) } else intent { onUnlock(person) }
                                        }.padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall),
                                    ) {
                                        TokenText(if (model.state.mine) "Flash" else "Unlock", tokens.moodTag.copy(color = tokens.backgroundStart))
                                    }
                                }
                            }
                        }
                    }
                    if (model.state.notice.isNotBlank()) {
                        TokenText(model.state.notice, tokens.cardSubtitle)
                    }
                }
            }
        }
    }
}

@Composable
private fun Chip(label: String, selected: Boolean, tokens: SwTokens, onClick: () -> Unit) {
    Box(
        Modifier.clip(RoundedCornerShape(tokens.radiusCircle)).background(if (selected) tokens.textAccent.copy(alpha = 0.2f) else tokens.cardBase.copy(alpha = 0.4f)).clickable(onClick = onClick).padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall),
    ) { TokenText(label, tokens.moodTag.copy(color = if (selected) tokens.textAccent else tokens.textSecondary)) }
}

@Composable
private fun TokenText(text: String, style: androidx.compose.ui.text.TextStyle, maxLines: Int = Int.MAX_VALUE, modifierPadding: SwTokens? = null) {
    if (modifierPadding != null) {
        Box(Modifier.padding(modifierPadding.spaceMedium)) { com.whispr.ui.chrome.TokenText(text, style, maxLines) }
    } else {
        com.whispr.ui.chrome.TokenText(text, style, maxLines)
    }
}

private class SwLikesPreviewProvider : PreviewParameterProvider<SwLikesUiModel> {
    override val values = sequenceOf(SwLikesUiModel.SwError("Couldn't load likes"), SwLikesUiModel.SwLoading)
}

@Preview
@Composable
private fun LikesPreview(@PreviewParameter(SwLikesPreviewProvider::class) model: SwLikesUiModel) {
    androidx.compose.runtime.CompositionLocalProvider(LocalTokens provides SwTokens.whispr()) {
        LikesContent(model) {}
    }
}
