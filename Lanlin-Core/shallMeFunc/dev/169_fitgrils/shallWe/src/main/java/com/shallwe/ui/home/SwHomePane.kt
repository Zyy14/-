package com.shallwe.ui.home

import android.os.Parcelable
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shallwe.domain.social.SwHomeUseCase
import com.shallwe.domain.social.SwPersonCard
import com.shallwe.domain.social.SwProfileSnapshot
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncLoading
import com.shallwe.ui.token.swFuncPullRefresh
import com.shallwe.ui.token.swFuncSearchButton
import kotlinx.parcelize.Parcelize
import org.koin.compose.koinInject

@Parcelize
data class SwHomeUiState(
    val swVarQuery: String = "",
    val swVarFilter: Int = 0,
    val swVarSearchOpen: Boolean = false,
    val swVarLoading: Boolean = true,
    val swVarRefreshing: Boolean = false,
    val swVarPeople: List<SwPersonCard> = emptyList(),
    val swVarFavorites: List<String> = emptyList(),
    val swVarProfile: SwProfileSnapshot = SwProfileSnapshot(),
    val swVarError: String = "",
) : Parcelable

@Composable
fun swFuncHomePane(
    onOpenDetail: (SwPersonCard) -> Unit,
    homeUseCase: SwHomeUseCase = koinInject(),
) {
    var state by rememberSaveable { mutableStateOf(SwHomeUiState()) }
    var generation by rememberSaveable { mutableStateOf(0) }
    LaunchedEffect(generation) {
        val first = state.swVarPeople.isEmpty()
        state = state.copy(swVarLoading = first, swVarRefreshing = !first, swVarError = "")
        state = runCatching { homeUseCase.swFuncLoad() }.fold(
            onSuccess = { bundle ->
                state.copy(
                    swVarLoading = false,
                    swVarRefreshing = false,
                    swVarPeople = bundle.swVarPeople,
                    swVarFavorites = bundle.swVarFavorites,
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
    val visible = state.swVarPeople.filter { card ->
        val query = state.swVarQuery.trim()
        val matchesQuery = query.isEmpty() ||
            card.swVarNickname.contains(query, true) ||
            card.swVarAim.contains(query, true) ||
            card.swVarTags.any { it.contains(query, true) }
        matchesQuery
    }
    Column(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                SwFitTokens.swFuncTitle("FitGirls")
                swFuncSearchButton(state.swVarSearchOpen) {
                    state = state.copy(swVarSearchOpen = !state.swVarSearchOpen, swVarQuery = if (state.swVarSearchOpen) "" else state.swVarQuery)
                }
            }
            SwFitTokens.swFuncText("Your companions", TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp))
            if (state.swVarSearchOpen) {
                SwFitTokens.swFuncField(state.swVarQuery, "Search") { state = state.copy(swVarQuery = it) }
            }
        }
        Box(Modifier.weight(1f).fillMaxWidth()) {
            if (state.swVarLoading && state.swVarPeople.isEmpty()) {
                swFuncLoading("Finding people")
            } else {
                swFuncPullRefresh(
                    refreshing = state.swVarRefreshing,
                    onRefresh = { if (!state.swVarRefreshing) generation += 1 },
                ) {
                    LazyVerticalGrid(
                        columns = GridCells.Fixed(2),
                        modifier = Modifier.fillMaxSize(),
                        contentPadding = PaddingValues(16.dp),
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        if (state.swVarError.isNotBlank()) {
                            item(span = { GridItemSpan(2) }) {
                                SwFitTokens.swFuncText(state.swVarError, TextStyle(color = SwFitTokens.swVarPink, fontSize = 14.sp))
                            }
                        }
                        if (visible.isEmpty() && state.swVarError.isBlank()) {
                            item(span = { GridItemSpan(2) }) {
                                SwFitTokens.swFuncText("No one here yet", TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp))
                            }
                        }
                        items(visible, key = { it.swVarUserId }) { card ->
                            swFuncPersonTile(
                                card,
                                state.swVarFavorites.contains(card.swVarUserId),
                                {
                                    homeUseCase.swFuncToggleFavorite(card.swVarUserId)
                                    val next = state.swVarFavorites.toMutableList()
                                    if (!next.remove(card.swVarUserId)) next.add(card.swVarUserId)
                                    state = state.copy(swVarFavorites = next)
                                },
                            ) { onOpenDetail(card) }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun swFuncPersonTile(card: SwPersonCard, favorite: Boolean, onFavorite: () -> Unit, onOpen: () -> Unit) {
    Column(
        modifier = Modifier
            .clip(RoundedCornerShape(18.dp))
            .background(SwFitTokens.swVarCard)
            .clickable(onClick = onOpen),
    ) {
        Box {
            SwFitTokens.swFuncAvatar(card.swVarCover, card.swVarNickname, Modifier.fillMaxWidth().height(180.dp))
            Box(Modifier.align(Alignment.TopEnd).padding(8.dp).clickable(onClick = onFavorite)) {
                SwFitTokens.swFuncText(if (favorite) "♥" else "♡", TextStyle(color = SwFitTokens.swVarPink, fontSize = 18.sp))
            }
            if (card.swVarOnline) {
                Box(Modifier.align(Alignment.TopStart).padding(10.dp)) { SwFitTokens.swFuncDot(true) }
            }
        }
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            SwFitTokens.swFuncText(
                listOfNotNull(
                    card.swVarNickname,
                    card.swVarAge.takeIf { it > 0 }?.toString(),
                    if (card.swVarVip) "VIP" else null,
                ).joinToString(" · "),
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 14.sp),
            )
            val subtitle = card.swVarAim.ifBlank { card.swVarTags.firstOrNull().orEmpty() }
            if (subtitle.isNotBlank()) {
                SwFitTokens.swFuncText(subtitle, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 12.sp))
            }
        }
    }
}
