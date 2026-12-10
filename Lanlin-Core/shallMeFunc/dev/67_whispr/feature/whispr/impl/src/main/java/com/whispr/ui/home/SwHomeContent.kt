package com.whispr.ui.home

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.Person
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import androidx.compose.ui.unit.dp
import com.whispr.domain.social.SwActionResult
import com.whispr.domain.social.SwHomeUseCase
import com.whispr.domain.social.SwPersonCard
import com.whispr.net.SwNetCode
import com.whispr.ui.chrome.Avatar
import com.whispr.ui.chrome.CropImage
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.StatusBlock
import com.whispr.ui.chrome.TokenText
import com.whispr.ui.chrome.TrackLoading
import com.whispr.ui.pay.payKind
import com.whispr.ui.token.LocalTokens
import com.whispr.ui.token.SwTokens
import com.whispr.ui.token.moodChipColor
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.launch

data class SwHomeState(
    val people: List<SwPersonCard>,
    val loadingMore: Boolean = false,
    val end: Boolean = false,
)

sealed interface SwHomeUiModel {
    data object SwLoading : SwHomeUiModel
    data class SwReady(val state: SwHomeState) : SwHomeUiModel
    data class SwError(val message: String) : SwHomeUiModel
}

class SwHomePresenter(
    private val useCase: SwHomeUseCase,
    private val onOpen: (SwPersonCard) -> Unit,
    private val onPay: (String, String) -> Unit,
) {
    var uiModel by mutableStateOf<SwHomeUiModel>(SwHomeUiModel.SwLoading)
        private set
    private var started = false
    private var paging = false
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    fun start() {
        if (started) return
        started = true
        scope.launch { load() }
    }

    fun dismiss(userId: String) {
        val ready = uiModel as? SwHomeUiModel.SwReady ?: return
        if (ready.state.people.none { it.swVarUserId == userId }) return
        uiModel = SwHomeUiModel.SwReady(ready.state.copy(people = ready.state.people.filter { it.swVarUserId != userId }))
    }

    fun swipeFromProfile(card: SwPersonCard, like: Boolean) {
        dismiss(card.swVarUserId)
        scope.launch {
            val result = runCatching {
                if (like) useCase.swFuncLike(card) else useCase.swFuncPass(card.swVarUserId)
            }.getOrNull() ?: return@launch
            when (result) {
                is SwActionResult.SwNeedPay -> if (result.swVarCode == SwNetCode.INSUFFICIENT_BALANCE) {
                    onPay(payKind(result.swVarCode, false), "swipe_limit_right_10")
                }
                is SwActionResult.SwFailed -> if (result.swVarCode == SwNetCode.CARD_POOL) load()
                else -> Unit
            }
        }
    }

    fun intent(block: SwHomeIntent.() -> Unit) {
        SwHomeIntent(
            onRetry = { scope.launch { load() } },
            onOpen = onOpen,
            onLoadMore = {
                val ready = uiModel as? SwHomeUiModel.SwReady ?: return@SwHomeIntent
                if (paging || ready.state.end || ready.state.people.isEmpty()) return@SwHomeIntent
                paging = true
                scope.launch {
                    try {
                        loadMore()
                    } finally {
                        paging = false
                    }
                }
            },
        ).block()
    }

    private suspend fun load() {
        uiModel = SwHomeUiModel.SwLoading
        uiModel = try {
            val people = useCase.swFuncLoad().swVarPeople
            SwHomeUiModel.SwReady(SwHomeState(people, end = people.isEmpty()))
        } catch (error: Exception) {
            SwHomeUiModel.SwError(error.message ?: "Couldn't load people")
        }
    }

    private suspend fun loadMore() {
        val ready = (uiModel as? SwHomeUiModel.SwReady)?.state ?: return
        uiModel = SwHomeUiModel.SwReady(ready.copy(loadingMore = true))
        uiModel = try {
            val incoming = useCase.swFuncNext()
            val known = ready.people.map { it.swVarUserId }.toSet()
            val fresh = incoming.filter { it.swVarUserId.isNotBlank() && it.swVarUserId !in known }
            SwHomeUiModel.SwReady(ready.copy(people = ready.people + fresh, loadingMore = false, end = fresh.isEmpty()))
        } catch (_: Exception) {
            SwHomeUiModel.SwReady(ready.copy(loadingMore = false))
        }
    }
}

class SwHomeIntent(val onRetry: () -> Unit, val onOpen: (SwPersonCard) -> Unit, val onLoadMore: () -> Unit)

@Composable
fun HomeContent(model: SwHomeUiModel, intent: (SwHomeIntent.() -> Unit) -> Unit) {
    val tokens = LocalTokens.current
    ScreenBackground {
        when (model) {
            SwHomeUiModel.SwLoading -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { TrackLoading() }
            is SwHomeUiModel.SwError -> StatusBlock(Icons.Outlined.ErrorOutline, "Something went wrong", model.message, "Retry") { intent { onRetry() } }
            is SwHomeUiModel.SwReady -> Column(Modifier.fillMaxSize().padding(bottom = 88.dp)) {
                Hero(model.state.people, tokens) { intent { onOpen(it) } }
                if (model.state.people.isEmpty()) {
                    StatusBlock(Icons.Outlined.Person, "No one nearby yet", "People nearby will show up here.")
                } else {
                    val listState = rememberLazyListState()
                    LaunchedEffect(listState, model.state.end, model.state.people.size) {
                        snapshotFlow {
                            val last = listState.layoutInfo.visibleItemsInfo.lastOrNull()?.index ?: -1
                            val total = listState.layoutInfo.totalItemsCount
                            total > 0 && last >= total - 2
                        }.distinctUntilChanged().collect { nearEnd ->
                            if (nearEnd) intent { onLoadMore() }
                        }
                    }
                    LazyColumn(
                        state = listState,
                        modifier = Modifier.weight(1f).padding(horizontal = tokens.spaceMedium),
                        verticalArrangement = Arrangement.spacedBy(tokens.spaceMedium),
                    ) {
                        items(model.state.people, key = { it.swVarUserId }) { person ->
                            PersonCardView(person, tokens) { intent { onOpen(person) } }
                        }
                        if (model.state.loadingMore) {
                            item(key = "more") {
                                Box(Modifier.fillMaxWidth().padding(tokens.spaceMedium), contentAlignment = Alignment.Center) { TrackLoading() }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun Hero(people: List<SwPersonCard>, tokens: SwTokens, onOpen: (SwPersonCard) -> Unit) {
    Box(Modifier.fillMaxWidth().height(tokens.headerHeight)) {
        Canvas(Modifier.fillMaxSize()) {
            val lights = listOf(0.1f, 0.25f, 0.4f, 0.55f, 0.7f, 0.85f)
            lights.forEachIndexed { index, x ->
                drawCircle(tokens.textAccent.copy(alpha = 0.12f), radius = 18.dp.toPx(), center = Offset(size.width * x, size.height * (0.62f + (index % 3) * 0.05f)))
            }
        }
        Column(Modifier.fillMaxSize().padding(tokens.spaceLarge)) {
            Box(Modifier.height(tokens.spaceXLarge))
            TokenText("Speak Freely", tokens.heroTitle)
            Box(Modifier.height(tokens.spaceSmall))
            TokenText("Choose your listener", tokens.cardSubtitle.copy(color = tokens.textSecondary.copy(alpha = 0.9f)))
            Box(Modifier.height(tokens.spaceMedium))
            LoopingAvatars(people, tokens, onOpen)
        }
    }
}

@Composable
private fun LoopingAvatars(people: List<SwPersonCard>, tokens: SwTokens, onOpen: (SwPersonCard) -> Unit) {
    if (people.isEmpty()) return
    if (people.size == 1) {
        val person = people.first()
        Box(Modifier.clickable { onOpen(person) }) {
            Avatar(person.swVarAvatar.ifBlank { person.swVarCover }, person.swVarNickname, tokens.avatarLarge)
        }
        return
    }
    val cycles = 40
    val state = rememberLazyListState(initialFirstVisibleItemIndex = people.size * (cycles / 2))
    LaunchedEffect(people.size) {
        snapshotFlow { state.firstVisibleItemIndex to state.firstVisibleItemScrollOffset }
            .collect { (index, offset) ->
                val cycle = people.size
                val span = cycle * cycles
                if (index < cycle * 2 || index > span - cycle * 2) {
                    state.scrollToItem(cycle * (cycles / 2) + (index % cycle), offset)
                }
            }
    }
    LazyRow(state = state, horizontalArrangement = Arrangement.spacedBy(tokens.spaceSmall)) {
        items(people.size * cycles) { index ->
            val person = people[index % people.size]
            Box(Modifier.clickable { onOpen(person) }) {
                Avatar(person.swVarAvatar.ifBlank { person.swVarCover }, person.swVarNickname, tokens.avatarLarge)
            }
        }
    }
}

@Composable
private fun PersonCardView(person: SwPersonCard, tokens: SwTokens, onOpen: () -> Unit) {
    Box(
        Modifier.fillMaxWidth().height(tokens.cardImageHeight + 80.dp).clip(RoundedCornerShape(tokens.radiusLarge)).clickable(onClick = onOpen),
    ) {
        CropImage(person.swVarCover.ifBlank { person.swVarAvatar }, Modifier.fillMaxSize(), person.swVarNickname)
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Black.copy(alpha = 0.1f), tokens.backgroundStart.copy(alpha = 0.3f), tokens.backgroundStart.copy(alpha = 0.75f)))))
        Column(Modifier.align(Alignment.BottomStart).padding(tokens.spaceLarge)) {
            TokenText(person.swVarNickname, tokens.characterName)
            Box(Modifier.height(tokens.spaceTiny))
            TokenText(person.swVarAim.ifBlank { person.swVarDistance }, tokens.cardSubtitle, maxLines = 2)
            Box(Modifier.height(tokens.spaceSmall))
            Row(horizontalArrangement = Arrangement.spacedBy(tokens.spaceSmall)) {
                person.swVarTags.take(3).forEachIndexed { index, tag ->
                    val color = moodChipColor(tokens, "${person.swVarUserId}:$index:$tag")
                    Box(Modifier.clip(RoundedCornerShape(tokens.radiusCircle)).background(color.copy(alpha = 0.2f)).padding(horizontal = 12.dp, vertical = 6.dp)) {
                        TokenText(tag, tokens.moodTag.copy(color = color), maxLines = 1)
                    }
                }
            }
        }
    }
}

private class SwHomePreviewProvider : PreviewParameterProvider<SwHomeUiModel> {
    override val values = sequenceOf(
        SwHomeUiModel.SwReady(SwHomeState(listOf(SwPersonCard("1", "Avery", "", "", 24, "A calm listener", listOf("gentle", "night", "warm"), false, "")))),
        SwHomeUiModel.SwError("Network unavailable"),
        SwHomeUiModel.SwLoading,
    )
}

@Preview
@Composable
private fun HomePreview(@PreviewParameter(SwHomePreviewProvider::class) model: SwHomeUiModel) {
    androidx.compose.runtime.CompositionLocalProvider(LocalTokens provides SwTokens.whispr()) {
        HomeContent(model) {}
    }
}
