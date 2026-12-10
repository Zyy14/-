package com.shallwe.ui.home

import android.os.Parcelable
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.shallwe.di.SwInject
import com.shallwe.domain.social.SwOpenFrom
import com.shallwe.domain.social.SwPersonCard
import com.shallwe.domain.social.SwProfileSnapshot
import com.shallwe.ui.shell.SwNavigator
import com.shallwe.ui.shell.SwScreen
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncLoading
import com.shallwe.ui.token.swFuncPullRefresh
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwHomeUiState(
    val board: Board = Board(),
    val swVarError: String = "",
) : Parcelable {
    @Parcelize
    data class Board(
        val swVarLoading: Boolean = true,
        val swVarRefreshing: Boolean = false,
        val swVarPeople: List<SwPersonCard> = emptyList(),
        val swVarProfile: SwProfileSnapshot = SwProfileSnapshot(),
        val swVarIndex: Int = 0,
        val swVarFavorites: List<String> = emptyList(),
    ) : Parcelable
}

@Composable
fun SwHomeContent(navigator: SwNavigator) {
    val homeUseCase = remember { SwInject.graph.homeUseCase }
    var state by rememberSaveable { mutableStateOf(SwHomeUiState()) }
    var generation by rememberSaveable { mutableStateOf(0) }
    LaunchedEffect(generation) {
        val first = state.board.swVarPeople.isEmpty()
        state = state.copy(board = state.board.copy(swVarLoading = first, swVarRefreshing = !first), swVarError = "")
        state = runCatching { homeUseCase.swFuncLoad() }.fold(
            onSuccess = { bundle ->
                state.copy(
                    board = state.board.copy(
                        swVarLoading = false,
                        swVarRefreshing = false,
                        swVarPeople = bundle.swVarPeople,
                        swVarProfile = bundle.swVarProfile,
                        swVarFavorites = bundle.swVarFavorites,
                        swVarIndex = state.board.swVarIndex.coerceIn(0, (bundle.swVarPeople.size - 1).coerceAtLeast(0)),
                    ),
                    swVarError = "",
                )
            },
            onFailure = { error ->
                state.copy(
                    board = state.board.copy(swVarLoading = false, swVarRefreshing = false),
                    swVarError = error.message ?: "Couldn't load people",
                )
            },
        )
    }
    fun onRefresh() {
        if (!state.board.swVarRefreshing) generation += 1
    }
    fun onSelect(index: Int) {
        state = state.copy(board = state.board.copy(swVarIndex = index))
    }
    fun onOpen(card: SwPersonCard) {
        navigator.goTo(SwScreen.Detail(card.swVarUserId, SwOpenFrom.SwHome))
    }
    fun onHeart(userId: String) {
        homeUseCase.swFuncToggleFavorite(userId)
        val current = state.board.swVarFavorites
        val next = if (userId in current) current - userId else current + userId
        state = state.copy(board = state.board.copy(swVarFavorites = next))
    }
    val board = state.board
    Column(Modifier.fillMaxSize().background(SwFitTokens.swVarBackdrop)) {
        if (board.swVarLoading && board.swVarPeople.isEmpty()) {
            swFuncLoading("Finding people")
        } else {
            swFuncPullRefresh(
                refreshing = board.swVarRefreshing,
                onRefresh = ::onRefresh,
                modifier = Modifier.fillMaxSize(),
            ) {
                if (board.swVarPeople.isEmpty()) {
                    swFuncHomeEmpty(state.swVarError, ::onRefresh)
                } else {
                    swFuncMatchBoard(board, state.swVarError, ::onSelect, ::onOpen, ::onHeart)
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
                if (error.isBlank()) "No characters yet" else error,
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

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun swFuncMatchBoard(
    board: SwHomeUiState.Board,
    error: String,
    onSelect: (Int) -> Unit,
    onOpen: (SwPersonCard) -> Unit,
    onHeart: (String) -> Unit,
) {
    val people = board.swVarPeople
    val pager = rememberPagerState(initialPage = board.swVarIndex.coerceIn(0, people.lastIndex)) { people.size }
    LaunchedEffect(pager.currentPage) { onSelect(pager.currentPage) }
    Column(Modifier.fillMaxSize().padding(bottom = 88.dp)) {
        Box(Modifier.padding(start = 20.dp, top = 8.dp, end = 20.dp)) {
            SwFitTokens.swFuncText(
                "Discover",
                TextStyle(
                    color = SwFitTokens.swVarInk,
                    fontFamily = SwFitTokens.swVarFont,
                    fontWeight = FontWeight.ExtraBold,
                    fontSize = 32.sp,
                    letterSpacing = (-0.5).sp,
                ),
            )
        }
        if (error.isNotBlank()) {
            SwFitTokens.swFuncText(error, TextStyle(color = SwFitTokens.swVarDanger, fontSize = 13.sp))
        }
        HorizontalPager(
            state = pager,
            modifier = Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(start = 20.dp, end = 36.dp),
            pageSpacing = 12.dp,
        ) { index ->
            val person = people[index]
            swFuncDiscoverCard(
                person = person,
                index = index,
                starred = person.swVarUserId in board.swVarFavorites,
                onOpen = { onOpen(person) },
                onHeart = { onHeart(person.swVarUserId) },
                modifier = Modifier.padding(top = 10.dp, bottom = 20.dp).fillMaxSize(),
            )
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun swFuncDiscoverCard(
    person: SwPersonCard,
    index: Int,
    starred: Boolean,
    onOpen: () -> Unit,
    onHeart: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val photo = person.swVarCover.ifBlank { person.swVarAvatar }
    val colors = SwFitTokens.swVarDiscoverGradients[index % SwFitTokens.swVarDiscoverGradients.size]
    val brief = person.swVarAim.ifBlank { person.swVarTags.joinToString(" · ") }
    val initial = person.swVarNickname.trim().firstOrNull()?.uppercase() ?: "?"
    Box(modifier.clip(RoundedCornerShape(20.dp))) {
        if (photo.isNotBlank()) {
            AsyncImage(
                model = photo,
                contentDescription = person.swVarNickname,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        } else {
            Box(
                Modifier.fillMaxSize().background(Brush.linearGradient(colors)),
                contentAlignment = Alignment.Center,
            ) {
                SwFitTokens.swFuncText(
                    initial,
                    TextStyle(color = Color.White, fontWeight = FontWeight.Bold, fontSize = 72.sp),
                )
            }
        }
        Box(Modifier.fillMaxSize().clickable(onClick = onOpen))
        Column(
            Modifier
                .align(Alignment.BottomStart)
                .fillMaxWidth()
                .background(
                    Brush.verticalGradient(
                        0f to Color.Transparent,
                        0.35f to SwFitTokens.swVarPhotoScrimMid,
                        1f to SwFitTokens.swVarPhotoScrimBottom,
                    ),
                )
                .padding(start = 16.dp, top = 44.dp, end = 16.dp, bottom = 56.dp),
        ) {
            SwFitTokens.swFuncText(
                person.swVarNickname.ifBlank { "Nearby" },
                TextStyle(color = Color.White, fontWeight = FontWeight.Bold, fontSize = 22.sp),
            )
            if (brief.isNotBlank()) {
                Spacer(Modifier.height(6.dp))
                BasicText(
                    text = brief,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                    style = TextStyle(color = Color.White, fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp, lineHeight = 19.sp),
                )
            }
            if (person.swVarTags.isNotEmpty()) {
                Spacer(Modifier.height(10.dp))
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    person.swVarTags.take(4).forEach { tag ->
                        Box(
                            Modifier
                                .clip(RoundedCornerShape(999.dp))
                                .background(Color.White.copy(alpha = 0.22f))
                                .padding(horizontal = 10.dp, vertical = 4.dp),
                        ) {
                            SwFitTokens.swFuncText(
                                tag,
                                TextStyle(color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 12.sp),
                            )
                        }
                    }
                }
            }
        }
        Box(
            Modifier
                .align(Alignment.TopEnd)
                .padding(10.dp)
                .size(40.dp)
                .clip(CircleShape)
                .background(Color.Black.copy(alpha = 0.2f))
                .clickable(onClick = onHeart),
            contentAlignment = Alignment.Center,
        ) {
            swFuncHeartMark(if (starred) SwFitTokens.swVarPink else Color.White, starred)
        }
        swFuncCardChip("About", Modifier.align(Alignment.BottomStart).padding(start = 12.dp, bottom = 10.dp), onOpen)
        swFuncCardChip("Chat", Modifier.align(Alignment.BottomEnd).padding(end = 12.dp, bottom = 10.dp), onOpen)
    }
}

@Composable
private fun swFuncCardChip(label: String, modifier: Modifier, onClick: () -> Unit) {
    Row(
        modifier
            .clip(RoundedCornerShape(20.dp))
            .background(Color.White.copy(alpha = 0.2f))
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        SwFitTokens.swFuncText(label, TextStyle(color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 14.sp))
    }
}

@Composable
private fun swFuncHeartMark(color: Color, filled: Boolean) {
    Canvas(Modifier.size(18.dp)) {
        val path = Path().apply {
            moveTo(size.width * 0.50f, size.height * 0.88f)
            cubicTo(size.width * 0.02f, size.height * 0.52f, size.width * 0.12f, size.height * 0.08f, size.width * 0.50f, size.height * 0.32f)
            cubicTo(size.width * 0.88f, size.height * 0.08f, size.width * 0.98f, size.height * 0.52f, size.width * 0.50f, size.height * 0.88f)
            close()
        }
        drawPath(path, color, style = if (filled) androidx.compose.ui.graphics.drawscope.Fill else androidx.compose.ui.graphics.drawscope.Stroke(width = 1.6.dp.toPx()))
    }
}
