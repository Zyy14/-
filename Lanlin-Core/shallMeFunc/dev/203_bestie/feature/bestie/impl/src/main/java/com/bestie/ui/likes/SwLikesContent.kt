package com.bestie.ui.likes

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.FavoriteBorder
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import com.bestie.domain.social.SwActionResult
import com.bestie.domain.social.SwChatUseCase
import com.bestie.domain.social.SwLikesUseCase
import com.bestie.domain.social.SwPersonCard
import com.bestie.net.SwNetCode
import com.bestie.net.ext.SwRechargeType
import com.bestie.ui.chrome.swFuncAvatar
import com.bestie.ui.chrome.swFuncEmptyBlock
import com.bestie.ui.chrome.swFuncLabel
import com.bestie.ui.chrome.swFuncModelBody
import com.bestie.ui.model.SwUiModel
import com.bestie.ui.model.swFuncIntent
import com.bestie.ui.token.SwTokens
import kotlinx.coroutines.launch

class SwLikesState(
    val swVarTab: Int,
    val swVarPeople: List<SwPersonCard>,
    var swVarOnTab: (Int) -> Unit = {},
    var swVarOnOpen: (SwPersonCard) -> Unit = {},
    var swVarOnUnlock: (SwPersonCard) -> Unit = {},
)

class SwLikesPresenter(
    private val likes: SwLikesUseCase,
    private val chat: SwChatUseCase,
    private val onOpen: (SwPersonCard) -> Unit,
    private val onPay: (String, String) -> Unit,
    private val onChat: (String, String, String, String) -> Unit,
) {
    @Composable
    fun swFuncPresent(): SwUiModel<SwLikesState> {
        var swVarTab by remember { mutableIntStateOf(0) }
        var swVarPeople by remember { mutableStateOf<List<SwPersonCard>?>(null) }
        var swVarError by remember { mutableStateOf<String?>(null) }
        var swVarAttempt by remember { mutableIntStateOf(0) }
        val swVarScope = rememberCoroutineScope()
        LaunchedEffect(swVarTab, swVarAttempt) {
            swVarPeople = null
            swVarError = null
            runCatching { likes.swFuncLoad(likedByMe = swVarTab == 1) }
                .onSuccess { swVarPeople = it }
                .onFailure { swVarError = it.message ?: "Couldn't load likes" }
        }
        if (swVarPeople == null && swVarError == null) return SwUiModel.SwLoading
        if (swVarPeople == null) return SwUiModel.SwError(swVarError ?: "Couldn't load likes") { swVarAttempt++ }
        val openCard = onOpen
        return SwUiModel.SwReady(SwLikesState(swVarTab, swVarPeople.orEmpty()).swFuncIntent {
            swVarOnTab = { swVarTab = it }
            swVarOnOpen = openCard
            swVarOnUnlock = { card ->
                swVarScope.launch {
                    val profile = runCatching { likes.swFuncProfile() }.getOrNull()
                    when (val result = likes.swFuncUnlock(card)) {
                        is SwActionResult.SwMatched -> if (result.swVarRelationId.isNotBlank()) {
                            onChat(card.swVarUserId, result.swVarRelationId, card.swVarNickname, card.swVarCover)
                        }
                        is SwActionResult.SwNeedPay -> {
                            val vip = profile?.swVarVip == true
                            val kind = if (!vip) SwRechargeType.VIP else if (result.swVarCode == SwNetCode.WLM_LIMIT) SwRechargeType.WLM else SwRechargeType.VIP
                            onPay(kind, "wlm_vip_model")
                        }
                        is SwActionResult.SwFailed -> swVarError = result.swVarMessage
                        SwActionResult.SwOk -> Unit
                    }
                }
            }
        })
    }
}

@Composable
fun swFuncLikesContent(model: SwUiModel<SwLikesState>, modifier: Modifier = Modifier) {
    Column(modifier.fillMaxSize().background(SwTokens.beige)) {
        swFuncModelBody(model) { state ->
            Column(Modifier.fillMaxSize()) {
                swFuncLabel("Likes", SwTokens.titleHero.copy(color = SwTokens.white))
                Row(
                    Modifier
                        .padding(SwTokens.spaceM)
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(SwTokens.radiusM))
                        .background(SwTokens.cream),
                ) {
                    listOf("Liked me", "I liked").forEachIndexed { index, label ->
                        Box(
                            Modifier
                                .weight(1f)
                                .clip(RoundedCornerShape(SwTokens.radiusM))
                                .background(if (state.swVarTab == index) SwTokens.pinkGlow else SwTokens.cream)
                                .clickable { state.swVarOnTab(index) }
                                .padding(vertical = SwTokens.spaceM),
                            contentAlignment = Alignment.Center,
                        ) {
                            swFuncLabel(label, SwTokens.bodyMedium.copy(color = SwTokens.white, fontWeight = FontWeight.W600))
                        }
                    }
                }
                if (state.swVarPeople.isEmpty()) {
                    swFuncEmptyBlock(Icons.Outlined.FavoriteBorder, "No likes yet", "People who like you show up here")
                } else {
                    LazyColumn(verticalArrangement = Arrangement.spacedBy(SwTokens.spaceS)) {
                        items(state.swVarPeople, key = { it.swVarUserId }) { card ->
                            Row(
                                Modifier
                                    .padding(horizontal = SwTokens.spaceM)
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(SwTokens.radiusM))
                                    .background(SwTokens.cream)
                                    .clickable { state.swVarOnOpen(card) }
                                    .padding(SwTokens.spaceM),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                swFuncAvatar(card.swVarAvatar, card.swVarNickname, Modifier.size(SwTokens.avatarList))
                                Column(Modifier.weight(1f).padding(horizontal = SwTokens.spaceM)) {
                                    swFuncLabel(card.swVarNickname, SwTokens.bodyLarge.copy(color = SwTokens.white, fontWeight = FontWeight.W600))
                                    swFuncLabel(listOfNotNull(card.swVarAge.takeIf { it > 0 }?.toString(), card.swVarDistance.ifBlank { null }).joinToString(" · "), SwTokens.caption)
                                }
                                Box(Modifier.clickable { state.swVarOnUnlock(card) }.padding(SwTokens.spaceS)) {
                                    swFuncLabel("Unlock", SwTokens.caption.copy(color = SwTokens.pinkGlow, fontWeight = FontWeight.W600))
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

private class SwLikesPreviewProvider : PreviewParameterProvider<SwUiModel<SwLikesState>> {
    override val values = sequenceOf(
        SwUiModel.SwLoading,
        SwUiModel.SwReady(SwLikesState(0, emptyList())),
    )
}

@Preview
@Composable
private fun swFuncLikesPreview(@PreviewParameter(SwLikesPreviewProvider::class) model: SwUiModel<SwLikesState>) {
    swFuncLikesContent(model)
}
