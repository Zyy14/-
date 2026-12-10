package com.shallwe.ui.home

import android.os.Parcelable
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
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
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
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
    Column(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        if (board.swVarLoading && board.swVarPeople.isEmpty()) {
            swFuncLoading()
        } else if (board.swVarPeople.isEmpty()) {
            swFuncHomeEmpty(state.swVarError)
        } else {
            swFuncMatchBoard(board, ::onSelect, ::onOpen, ::onHeart)
        }
    }
}

@Composable
private fun swFuncHomeEmpty(error: String) {
    Box(Modifier.fillMaxSize().padding(bottom = 88.dp), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Canvas(Modifier.size(64.dp)) {
                val ink = SwFitTokens.swVarMuted
                val stroke = Stroke(width = 2.dp.toPx())
                drawCircle(ink, radius = size.minDimension * 0.28f, center = androidx.compose.ui.geometry.Offset(size.width * 0.42f, size.height * 0.42f), style = stroke)
                drawLine(ink, androidx.compose.ui.geometry.Offset(size.width * 0.62f, size.height * 0.62f), androidx.compose.ui.geometry.Offset(size.width * 0.82f, size.height * 0.82f), stroke.width)
                drawLine(ink, androidx.compose.ui.geometry.Offset(size.width * 0.28f, size.height * 0.28f), androidx.compose.ui.geometry.Offset(size.width * 0.56f, size.height * 0.56f), stroke.width)
            }
            Spacer(Modifier.height(16.dp))
            SwFitTokens.swFuncText(
                if (error.isBlank()) "No guides found" else error,
                TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 16.sp, textAlign = TextAlign.Center),
            )
        }
    }
}

@Composable
private fun swFuncMatchBoard(
    board: SwHomeUiState.Board,
    onSelect: (Int) -> Unit,
    onOpen: (SwPersonCard) -> Unit,
    onHeart: (String) -> Unit,
) {
    val people = board.swVarPeople
    val pager = rememberPagerState(initialPage = board.swVarIndex.coerceIn(0, people.lastIndex)) { people.size }
    LaunchedEffect(pager.currentPage) { onSelect(pager.currentPage) }
    Column(Modifier.fillMaxSize().padding(bottom = 88.dp)) {
        Column(Modifier.padding(start = 20.dp, top = 16.dp, end = 20.dp, bottom = 12.dp)) {
            SwFitTokens.swFuncText(
                "Discover Your Guide",
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 24.sp),
            )
        }
        HorizontalPager(
            state = pager,
            modifier = Modifier.weight(1f).fillMaxWidth(),
        ) { index ->
            val person = people[index]
            swFuncDiscoverCard(
                person = person,
                index = index,
                starred = person.swVarUserId in board.swVarFavorites,
                onOpen = { onOpen(person) },
                onHeart = { onHeart(person.swVarUserId) },
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp).fillMaxSize(),
            )
        }
        Row(
            Modifier.fillMaxWidth().padding(bottom = 20.dp),
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            people.forEachIndexed { index, _ ->
                val active = index == pager.currentPage
                Box(
                    Modifier
                        .padding(horizontal = 4.dp)
                        .width(if (active) 24.dp else 8.dp)
                        .height(8.dp)
                        .clip(RoundedCornerShape(4.dp))
                        .background(if (active) SwFitTokens.swVarPink else SwFitTokens.swVarDivider),
                )
            }
        }
    }
}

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
    val title = listOfNotNull(
        person.swVarAge.takeIf { it > 0 }?.toString(),
        person.swVarDistance.takeIf { it.isNotBlank() },
    ).joinToString(" · ")
    val brief = person.swVarAim.ifBlank { person.swVarTags.joinToString(" · ") }
    val initial = person.swVarNickname.trim().firstOrNull()?.uppercase() ?: "?"
    val accent = colors.first()
    Box(
        modifier
            .shadow(20.dp, RoundedCornerShape(24.dp), ambientColor = accent.copy(alpha = 0.2f), spotColor = accent.copy(alpha = 0.2f))
            .clip(RoundedCornerShape(24.dp))
            .clickable(onClick = onOpen),
    ) {
        if (photo.isNotBlank()) {
            AsyncImage(
                model = photo,
                contentDescription = person.swVarNickname,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        } else {
            Box(Modifier.fillMaxSize().background(Brush.linearGradient(colors)), contentAlignment = Alignment.Center) {
                SwFitTokens.swFuncText(
                    initial,
                    TextStyle(color = Color.White.copy(alpha = 0.2f), fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 120.sp),
                )
            }
        }
        Box(
            Modifier.fillMaxSize().background(
                Brush.verticalGradient(
                    0f to Color.Transparent,
                    0.5f to Color.Black.copy(alpha = 0.6f),
                    1f to Color.Black.copy(alpha = 0.85f),
                ),
            ),
        )
        Column(Modifier.fillMaxSize().padding(24.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                Box(
                    Modifier
                        .size(48.dp)
                        .clip(CircleShape)
                        .background(Color.White.copy(alpha = 0.2f))
                        .border(2.dp, Color.White.copy(alpha = 0.3f), CircleShape)
                        .clickable(onClick = onHeart),
                    contentAlignment = Alignment.Center,
                ) {
                    swFuncHeartMark(if (starred) SwFitTokens.swVarDanger else Color.White, starred)
                }
            }
            Spacer(Modifier.weight(1f))
            SwFitTokens.swFuncText(
                person.swVarNickname.ifBlank { "Nearby" },
                TextStyle(color = Color.White, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 42.sp, lineHeight = 46.sp),
            )
            if (title.isNotBlank()) {
                Spacer(Modifier.height(8.dp))
                SwFitTokens.swFuncText(
                    title,
                    TextStyle(color = Color.White.copy(alpha = 0.9f), fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Medium, fontSize = 18.sp),
                )
            }
            if (brief.isNotBlank()) {
                Spacer(Modifier.height(16.dp))
                Box(
                    Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(16.dp))
                        .background(Color.White.copy(alpha = 0.15f))
                        .border(1.dp, Color.White.copy(alpha = 0.2f), RoundedCornerShape(16.dp))
                        .padding(16.dp),
                ) {
                    SwFitTokens.swFuncText(
                        brief,
                        TextStyle(color = Color.White, fontFamily = SwFitTokens.swVarFont, fontSize = 15.sp, lineHeight = 22.sp),
                    )
                }
            }
            Spacer(Modifier.height(24.dp))
            Box(
                Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .background(Color.White)
                    .clickable(onClick = onOpen)
                    .padding(vertical = 16.dp),
                contentAlignment = Alignment.Center,
            ) {
                SwFitTokens.swFuncText(
                    "Start Conversation",
                    TextStyle(color = accent, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 16.sp),
                )
            }
        }
    }
}

@Composable
private fun swFuncHeartMark(color: Color, filled: Boolean) {
    Canvas(Modifier.size(22.dp)) {
        val path = Path().apply {
            moveTo(size.width * 0.50f, size.height * 0.88f)
            cubicTo(size.width * 0.02f, size.height * 0.52f, size.width * 0.12f, size.height * 0.08f, size.width * 0.50f, size.height * 0.32f)
            cubicTo(size.width * 0.88f, size.height * 0.08f, size.width * 0.98f, size.height * 0.52f, size.width * 0.50f, size.height * 0.88f)
            close()
        }
        drawPath(path, color, style = if (filled) androidx.compose.ui.graphics.drawscope.Fill else Stroke(width = 1.6.dp.toPx()))
    }
}
