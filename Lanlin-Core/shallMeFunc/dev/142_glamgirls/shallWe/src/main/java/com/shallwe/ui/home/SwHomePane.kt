package com.shallwe.ui.home

import android.os.Parcelable
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import androidx.compose.runtime.remember
import com.shallwe.di.SwInject
import com.shallwe.domain.social.SwHomeUseCase
import com.shallwe.domain.social.SwOpenFrom
import com.shallwe.domain.social.SwPersonCard
import com.shallwe.domain.social.SwProfileSnapshot
import com.shallwe.ui.shell.SwShellAction
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncLoading
import com.shallwe.ui.token.swFuncPullRefresh
import kotlinx.parcelize.Parcelize
import androidx.compose.runtime.rememberCoroutineScope
import kotlinx.coroutines.launch

@Parcelize
data class SwHomeUiState(
    val swVarLoading: Boolean = true,
    val swVarRefreshing: Boolean = false,
    val swVarPeople: List<SwPersonCard> = emptyList(),
    val swVarProfile: SwProfileSnapshot = SwProfileSnapshot(),
    val swVarError: String = "",
    val swVarGallery: Boolean = false,
    val swVarSection: Int = 0,
) : Parcelable

private sealed interface SwHomeAction {
    data object Refresh : SwHomeAction
    data class Open(val card: SwPersonCard) : SwHomeAction
    data object ClearJump : SwHomeAction
}

private class SwHomeHold(
    val state: SwHomeUiState,
    val jump: SwShellAction?,
    val trySendAction: (SwHomeAction) -> Unit,
)

@Composable
private fun SwHomePresenter(homeUseCase: SwHomeUseCase): SwHomeHold {
    var state by rememberSaveable { mutableStateOf(SwHomeUiState()) }

    val swVarDecideScope = rememberCoroutineScope()
    val swVarHomeTicket = SwHomeSignal.ticket
    LaunchedEffect(swVarHomeTicket) {
        val pending = SwHomeSignal.take() ?: return@LaunchedEffect
        val (card, like) = pending
        state = state.copy(swVarPeople = state.swVarPeople.filter { it.swVarUserId != card.swVarUserId })
        swVarDecideScope.launch {
            if (like) homeUseCase.swFuncLike(card, "UserInfo") else homeUseCase.swFuncPass(card.swVarUserId, "UserInfo")
        }
    }
    var generation by rememberSaveable { mutableStateOf(0) }
    var jump by androidx.compose.runtime.remember { mutableStateOf<SwShellAction?>(null) }
    LaunchedEffect(generation) {
        val first = state.swVarPeople.isEmpty()
        state = state.copy(swVarLoading = first, swVarRefreshing = !first, swVarError = "")
        state = runCatching { homeUseCase.swFuncLoad() }.fold(
            onSuccess = { bundle ->
                state.copy(
                    swVarLoading = false,
                    swVarRefreshing = false,
                    swVarPeople = bundle.swVarPeople,
                    swVarProfile = bundle.swVarProfile,
                )
            },
            onFailure = { error ->
                state.copy(
                    swVarLoading = false,
                    swVarRefreshing = false,
                    swVarError = error.message ?: "Couldn't load people",
                )
            },
        )
    }
    val trySendAction: (SwHomeAction) -> Unit = { action ->
        when (action) {
            SwHomeAction.Refresh -> if (!state.swVarRefreshing) generation += 1
            is SwHomeAction.Open -> jump = SwShellAction.OpenDetail(action.card.swVarUserId, SwOpenFrom.SwHome)
            SwHomeAction.ClearJump -> jump = null
        }
    }
    return SwHomeHold(state, jump, trySendAction)
}

@Composable
fun SwHomeContent(nav: (SwShellAction) -> Unit) {
    val home = SwHomePresenter(remember { SwInject.graph.homeUseCase })
    LaunchedEffect(home.jump) {
        val action = home.jump ?: return@LaunchedEffect
        nav(action)
        home.trySendAction(SwHomeAction.ClearJump)
    }
    val state = home.state
    Column(Modifier.fillMaxSize().background(SwFitTokens.swVarBackdrop)) {
        if (state.swVarLoading && state.swVarPeople.isEmpty()) {
            swFuncLoading("Finding people")
        } else {
            swFuncPullRefresh(
                refreshing = state.swVarRefreshing,
                onRefresh = { home.trySendAction(SwHomeAction.Refresh) },
                modifier = Modifier.fillMaxSize(),
            ) {
                if (state.swVarPeople.isEmpty()) {
                    swFuncHomeEmpty(state.swVarError) { home.trySendAction(SwHomeAction.Refresh) }
                } else {
                    swFuncMatchStage(state.swVarPeople, state.swVarError) { card ->
                        home.trySendAction(SwHomeAction.Open(card))
                    }
                }
            }
        }
    }
}

@Composable
private fun swFuncHomeEmpty(error: String, onRetry: () -> Unit) {
    Box(Modifier.fillMaxSize().padding(24.dp), contentAlignment = Alignment.Center) {
        Column(
            Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(SwFitTokens.swVarCardRadius))
                .background(SwFitTokens.swVarSurface)
                .clickable(onClick = onRetry)
                .padding(24.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            SwFitTokens.swFuncText(
                if (error.isBlank()) "No one here yet" else error,
                TextStyle(
                    color = if (error.isBlank()) SwFitTokens.swVarInk else SwFitTokens.swVarDanger,
                    fontFamily = SwFitTokens.swVarFont,
                    fontWeight = FontWeight.SemiBold,
                    fontSize = 16.sp,
                    textAlign = TextAlign.Center,
                ),
            )
            if (error.isBlank()) {
                SwFitTokens.swFuncText(
                    "Pull to refresh and discover people nearby.",
                    TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp, textAlign = TextAlign.Center),
                )
            }
        }
    }
}

@Composable
private fun swFuncMatchStage(
    people: List<SwPersonCard>,
    error: String,
    onOpenDetail: (SwPersonCard) -> Unit,
) {
    val pager = rememberPagerState { people.size.coerceAtLeast(1) }
    val scope = rememberCoroutineScope()
    val page = pager.currentPage.coerceIn(0, people.lastIndex)
    val person = people[page]
    LaunchedEffect(people.size) {
        val last = people.lastIndex
        if (last >= 0 && pager.currentPage > last) pager.scrollToPage(last)
    }
    Column(
        Modifier.fillMaxSize().padding(start = 20.dp, top = 16.dp, end = 20.dp, bottom = 110.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        SwFitTokens.swFuncText(
            "MATCH",
            TextStyle(
                color = SwFitTokens.swVarRose,
                fontFamily = SwFitTokens.swVarFont,
                fontWeight = FontWeight.Bold,
                fontSize = 12.sp,
                letterSpacing = 2.sp,
            ),
        )
        if (error.isNotBlank()) {
            SwFitTokens.swFuncText(error, TextStyle(color = SwFitTokens.swVarDanger, fontSize = 13.sp))
        }
        Spacer(Modifier.height(12.dp))
        HorizontalPager(
            state = pager,
            modifier = Modifier.fillMaxWidth().weight(1f),
            pageSpacing = 12.dp,
            userScrollEnabled = people.size > 1,
        ) { index ->
            val card = people.getOrNull(index) ?: return@HorizontalPager
            swFuncMatchCard(card, Modifier.fillMaxSize())
        }
        Spacer(Modifier.height(12.dp))
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            swFuncMatchStep("Prev", page > 0) {
                scope.launch { pager.animateScrollToPage(page - 1) }
            }
            Box(
                Modifier
                    .weight(1f)
                    .height(52.dp)
                    .clip(RoundedCornerShape(26.dp))
                    .background(SwFitTokens.swVarRose)
                    .clickable { onOpenDetail(person) },
                contentAlignment = Alignment.Center,
            ) {
                SwFitTokens.swFuncText(
                    "Open profile",
                    TextStyle(color = SwFitTokens.swVarOnAccent, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 16.sp),
                )
            }
            swFuncMatchStep("Next", page < people.lastIndex) {
                scope.launch { pager.animateScrollToPage(page + 1) }
            }
        }
    }
}

@Composable
private fun swFuncMatchCard(person: SwPersonCard, modifier: Modifier = Modifier) {
    val photo = person.swVarCover.ifBlank { person.swVarAvatar }
    val facts = listOfNotNull(
        person.swVarAge.takeIf { it > 0 }?.toString(),
        person.swVarDistance.takeIf { it.isNotBlank() },
        if (person.swVarOnline) "Online" else null,
    )
    Box(
        modifier
            .clip(RoundedCornerShape(28.dp))
            .background(SwFitTokens.swVarRose),
    ) {
        if (photo.isNotBlank()) {
            AsyncImage(
                model = photo,
                contentDescription = person.swVarNickname,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        }
        Box(
            Modifier
                .fillMaxSize()
                .background(
                    Brush.verticalGradient(
                        listOf(Color.Transparent, Color.Transparent, Color.Black.copy(alpha = 0.72f)),
                    ),
                ),
        )
        Column(
            Modifier.align(Alignment.BottomStart).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            SwFitTokens.swFuncText(
                person.swVarNickname.ifBlank { "Nearby" },
                TextStyle(color = Color.White, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 22.sp),
            )
            if (facts.isNotEmpty()) {
                SwFitTokens.swFuncText(
                    facts.joinToString("  ·  "),
                    TextStyle(color = Color.White.copy(alpha = 0.92f), fontSize = 13.sp),
                )
            }
            val note = person.swVarAim.ifBlank { person.swVarTags.joinToString(" · ") }
            if (note.isNotBlank()) {
                BasicText(
                    text = note,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                    style = TextStyle(color = Color.White.copy(alpha = 0.8f), fontFamily = SwFitTokens.swVarFont, fontSize = 12.sp, lineHeight = 16.sp),
                )
            }
        }
    }
}

@Composable
private fun swFuncMatchStep(label: String, enabled: Boolean, onClick: () -> Unit) {
    Box(
        Modifier
            .height(52.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(SwFitTokens.swVarSurface)
            .border(1.dp, SwFitTokens.swVarRose, RoundedCornerShape(16.dp))
            .then(if (enabled) Modifier.clickable(onClick = onClick) else Modifier)
            .padding(horizontal = 14.dp),
        contentAlignment = Alignment.Center,
    ) {
        SwFitTokens.swFuncText(
            label,
            TextStyle(
                color = if (enabled) SwFitTokens.swVarRose else SwFitTokens.swVarFaint,
                fontWeight = FontWeight.SemiBold,
                fontSize = 13.sp,
            ),
        )
    }
}
