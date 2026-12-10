package com.shallwe.ui.home

import android.os.Parcelable
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.PageSize
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.shallwe.domain.social.SwHomeUseCase
import com.shallwe.domain.social.SwPersonCard
import com.shallwe.domain.social.SwProfileSnapshot
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncLoading
import com.shallwe.ui.token.swFuncPullRefresh
import kotlinx.parcelize.Parcelize
import org.koin.compose.koinInject

@Parcelize
data class SwHomeUiState(
    val swVarLoading: Boolean = true,
    val swVarRefreshing: Boolean = false,
    val swVarPeople: List<SwPersonCard> = emptyList(),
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
    Column(Modifier.fillMaxSize().background(SwFitTokens.swVarSurface)) {
        if (state.swVarLoading && state.swVarPeople.isEmpty()) {
            swFuncLoading("Finding people")
        } else {
            swFuncPullRefresh(
                refreshing = state.swVarRefreshing,
                onRefresh = { if (!state.swVarRefreshing) generation += 1 },
                modifier = Modifier.fillMaxSize(),
            ) {
                if (state.swVarPeople.isEmpty()) {
                    swFuncHomeEmpty(state.swVarError)
                } else {
                    swFuncHomeCarousel(state.swVarPeople, state.swVarError, onOpenDetail)
                }
            }
        }
    }
}

@Composable
private fun swFuncHomeEmpty(error: String) {
    Box(Modifier.fillMaxSize().padding(24.dp), contentAlignment = Alignment.Center) {
        Column(
            Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(SwFitTokens.swVarCardRadius))
                .background(SwFitTokens.swVarCard)
                .border(1.dp, SwFitTokens.swVarLine, RoundedCornerShape(SwFitTokens.swVarCardRadius))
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
                ),
            )
            if (error.isBlank()) {
                SwFitTokens.swFuncText(
                    "Pull to refresh and discover people nearby.",
                    TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp),
                )
            }
        }
    }
}

@Composable
private fun swFuncHomeCarousel(
    people: List<SwPersonCard>,
    error: String,
    onOpenDetail: (SwPersonCard) -> Unit,
) {
    val pager = rememberPagerState { people.size }
    val card = people[pager.currentPage.coerceIn(0, people.lastIndex)]
    val shortLine = card.swVarAim.ifBlank { card.swVarTags.firstOrNull().orEmpty() }.ifBlank {
        if (card.swVarOnline) "Online now" else "Nearby"
    }
    val longLine = listOf(card.swVarDistance, card.swVarTags.joinToString(" · "))
        .filter { it.isNotBlank() }
        .joinToString("\n")
        .ifBlank { shortLine }
    Column(Modifier.fillMaxSize()) {
        swFuncHomeDots(pager.currentPage, people.size, Modifier.padding(start = 30.dp, top = 8.dp, end = 24.dp, bottom = 16.dp))
        Column(Modifier.padding(horizontal = 30.dp)) {
            SwFitTokens.swFuncText(
                card.swVarNickname,
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 22.sp),
            )
            SwFitTokens.swFuncText(
                shortLine,
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 20.sp),
            )
        }
        if (error.isNotBlank()) {
            SwFitTokens.swFuncText(
                error,
                TextStyle(color = SwFitTokens.swVarDanger, fontSize = 13.sp),
            )
        }
        BoxWithConstraints(
            Modifier
                .weight(1f)
                .fillMaxWidth()
                .padding(top = 26.dp),
        ) {
            HorizontalPager(
                state = pager,
                pageSize = PageSize.Fixed(maxWidth * 0.88f),
                contentPadding = PaddingValues(start = 30.dp),
                modifier = Modifier.fillMaxSize(),
            ) { index ->
                val person = people[index]
                val photo = person.swVarCover.ifBlank { person.swVarAvatar }
                Box(
                    Modifier
                        .fillMaxHeight()
                        .padding(end = 18.dp)
                        .clickable { onOpenDetail(person) },
                ) {
                    if (photo.isNotBlank()) {
                        AsyncImage(
                            model = photo,
                            contentDescription = person.swVarNickname,
                            contentScale = ContentScale.Crop,
                            alignment = Alignment.TopCenter,
                            modifier = Modifier.fillMaxSize(),
                        )
                    } else {
                        Box(Modifier.fillMaxSize().background(SwFitTokens.swVarLine.copy(alpha = 0.3f)), contentAlignment = Alignment.Center) {
                            SwFitTokens.swFuncText(
                                person.swVarNickname.take(1).uppercase(),
                                TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 40.sp),
                            )
                        }
                    }
                }
            }
        }
        Column(Modifier.padding(start = 30.dp, end = 20.dp)) {
            Box(
                Modifier
                    .padding(top = 24.dp)
                    .width(60.dp)
                    .height(2.dp)
                    .background(SwFitTokens.swVarPink),
            )
            Box(
                Modifier
                    .padding(top = 26.dp)
                    .height(55.dp)
                    .verticalScroll(rememberScrollState()),
            ) {
                SwFitTokens.swFuncText(
                    longLine,
                    TextStyle(color = SwFitTokens.swVarInk, fontSize = 15.sp, lineHeight = 21.sp),
                )
            }
        }
        Box(
            Modifier
                .padding(start = 30.dp, top = 16.dp, bottom = 16.dp)
                .fillMaxWidth(0.55f)
                .height(52.dp)
                .shadow(14.dp, RoundedCornerShape(0.dp), ambientColor = Color.Black.copy(alpha = 0.45f), spotColor = Color.Black.copy(alpha = 0.45f))
                .background(SwFitTokens.swVarPink)
                .clickable { onOpenDetail(card) },
            contentAlignment = Alignment.Center,
        ) {
            SwFitTokens.swFuncText(
                "Start Chat",
                TextStyle(color = SwFitTokens.swVarOnAccent, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
            )
        }
    }
}

@Composable
private fun swFuncHomeDots(current: Int, total: Int, modifier: Modifier = Modifier) {
    val window = 4
    val display = minOf(window, total)
    val start = if (total > window) (current - window + 1).coerceIn(0, total - window) else 0
    Row(modifier, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        repeat(display) { offset ->
            val index = start + offset
            val active = index == current
            Box(
                Modifier
                    .width(if (active) 16.dp else 6.dp)
                    .height(6.dp)
                    .clip(RoundedCornerShape(3.dp))
                    .background(if (active) SwFitTokens.swVarPink else SwFitTokens.swVarLine.copy(alpha = 0.5f)),
            )
        }
    }
}
