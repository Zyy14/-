package com.bestie.ui.home

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import com.bestie.domain.social.SwHomeUseCase
import com.bestie.domain.social.SwPersonCard
import com.bestie.ui.chrome.swFuncCropImage
import com.bestie.ui.chrome.swFuncPullDown
import com.bestie.ui.chrome.swFuncLabel
import com.bestie.ui.chrome.swFuncModelBody
import com.bestie.ui.model.SwUiModel
import com.bestie.ui.model.swFuncIntent
import com.bestie.ui.token.SwTokens

class SwHomeState(
    val swVarPeople: List<SwPersonCard>,
    var swVarOnOpen: (SwPersonCard) -> Unit = {},
    var swVarOnRefresh: () -> Unit = {},
)

class SwHomePresenter(
    private val home: SwHomeUseCase,
    private val onOpen: (SwPersonCard) -> Unit,
) {
    @Composable
    fun swFuncPresent(): SwUiModel<SwHomeState> {
        var swVarPeople by remember { mutableStateOf<List<SwPersonCard>?>(null) }
        var swVarError by remember { mutableStateOf<String?>(null) }
        var swVarLoading by remember { mutableStateOf(true) }
        var swVarGeneration by remember { mutableIntStateOf(0) }
        LaunchedEffect(swVarGeneration) {
            if (swVarPeople == null) swVarLoading = true
            runCatching { home.swFuncLoad() }
                .onSuccess {
                    swVarPeople = it.swVarPeople
                    swVarError = null
                    swVarLoading = false
                }
                .onFailure {
                    swVarError = it.message ?: "Couldn't load matches"
                    swVarLoading = false
                }
        }
        if (swVarLoading && swVarPeople == null) return SwUiModel.SwLoading
        if (swVarPeople == null) return SwUiModel.SwError(swVarError ?: "Couldn't load matches") { swVarGeneration++ }
        val rows = swVarPeople.orEmpty()
        val openCard = onOpen
        return SwUiModel.SwReady(
            SwHomeState(rows).swFuncIntent {
                swVarOnOpen = openCard
                this.swVarOnRefresh = { swVarGeneration++ }
            },
        )
    }
}

@Composable
fun swFuncHomeContent(model: SwUiModel<SwHomeState>, modifier: Modifier = Modifier) {
    swFuncModelBody(model) { state ->
        Column(modifier.fillMaxSize().background(SwTokens.warmth)) {
            Column(Modifier.padding(SwTokens.spaceL)) {
                swFuncLabel("Matches", SwTokens.titleHero)
            }
            LazyVerticalGrid(
                columns = GridCells.Fixed(2),
                contentPadding = PaddingValues(horizontal = SwTokens.spaceM),
                horizontalArrangement = Arrangement.spacedBy(SwTokens.spaceM),
                verticalArrangement = Arrangement.spacedBy(SwTokens.spaceM),
                modifier = Modifier.fillMaxSize().swFuncPullDown { state.swVarOnRefresh() },
            ) {
                items(state.swVarPeople, key = { it.swVarUserId }) { card ->
                    swFuncMatchCard(card) { state.swVarOnOpen(card) }
                }
            }
        }
    }
}

@Composable
private fun swFuncMatchCard(card: SwPersonCard, onClick: () -> Unit) {
    val badge = card.swVarDistance.takeUnless { it.isBlank() || it.equals("Nearby", true) }.orEmpty()
    Box(
        Modifier
            .fillMaxWidth()
            .aspectRatio(SwTokens.bannerRatio)
            .shadow(SwTokens.elevationCard, RoundedCornerShape(SwTokens.radiusL), ambientColor = SwTokens.shadowSoft, spotColor = SwTokens.shadowSoft)
            .clip(RoundedCornerShape(SwTokens.radiusL))
            .clickable(onClick = onClick),
    ) {
        swFuncCropImage(card.swVarCover.ifBlank { card.swVarAvatar }, card.swVarNickname, Modifier.fillMaxSize())
        Box(Modifier.fillMaxSize().background(SwTokens.cardShade))
        Column(Modifier.fillMaxSize().padding(SwTokens.spaceM)) {
            if (badge.isNotEmpty()) {
                Box(
                    Modifier
                        .clip(RoundedCornerShape(SwTokens.radiusPill))
                        .background(SwTokens.white)
                        .padding(horizontal = SwTokens.radiusChip, vertical = SwTokens.spaceXs),
                ) {
                    swFuncLabel(badge, SwTokens.caption.copy(color = SwTokens.pinkGlow, fontWeight = FontWeight.W600))
                }
            }
            Spacer(Modifier.weight(1f))
            Row(verticalAlignment = Alignment.CenterVertically) {
                swFuncLabel(card.swVarNickname, SwTokens.titleMedium.copy(fontWeight = FontWeight.W600))
                if (card.swVarOnline) {
                    Box(
                        Modifier
                            .padding(start = SwTokens.spaceXs)
                            .size(SwTokens.onlineDot)
                            .clip(CircleShape)
                            .background(SwTokens.emotionHappy),
                    )
                }
            }
        }
    }
}

private fun swFuncSampleCard() = SwPersonCard("1", "Mira", "", "", 24, "", emptyList(), true, "2 km")

private class SwHomePreviewProvider : PreviewParameterProvider<SwUiModel<SwHomeState>> {
    override val values = sequenceOf(
        SwUiModel.SwLoading,
        SwUiModel.SwReady(SwHomeState(listOf(swFuncSampleCard()))),
        SwUiModel.SwError("Couldn't load matches") {},
    )
}

@Preview
@Composable
private fun swFuncHomePreview(@PreviewParameter(SwHomePreviewProvider::class) model: SwUiModel<SwHomeState>) {
    swFuncHomeContent(model)
}
