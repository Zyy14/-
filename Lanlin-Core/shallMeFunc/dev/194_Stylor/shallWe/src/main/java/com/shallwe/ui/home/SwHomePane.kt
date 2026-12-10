package com.shallwe.ui.home

import android.os.Parcelable
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.shallwe.di.SwInject
import com.shallwe.domain.social.SwActionResult
import com.shallwe.domain.social.SwOpenFrom
import com.shallwe.domain.social.SwPersonCard
import com.shallwe.domain.social.SwProfileSnapshot
import com.shallwe.net.SwNetCode
import com.shallwe.net.ext.SwRechargeType
import com.shallwe.ui.shell.SwNavigator
import com.shallwe.ui.shell.SwScreen
import com.shallwe.ui.social.swFuncConnectingSheet
import com.shallwe.ui.social.swFuncFlashSheet
import com.shallwe.ui.social.swFuncMessageSheet
import com.shallwe.ui.social.swFuncPayKind
import com.shallwe.ui.social.swFuncPaySheet
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncLoading
import kotlinx.parcelize.Parcelize
import kotlin.math.abs
import androidx.compose.runtime.rememberCoroutineScope
import kotlinx.coroutines.launch

@Parcelize
data class SwHomeUiState(
    val board: Board = Board(),
    val swVarError: String = "",
    val swVarFlashId: String = "",
    val swVarConnecting: Boolean = false,
    val swVarFlashOpen: Boolean = false,
    val swVarPending: String = "",
    val swVarNotice: String = "",
    val swVarPayKind: String = "",
    val swVarScenario: String = "",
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
    val chatUseCase = remember { SwInject.graph.chatUseCase }
    val payUseCase = remember { SwInject.graph.payUseCase }
    var state by rememberSaveable { mutableStateOf(SwHomeUiState()) }

    val swVarDecideScope = rememberCoroutineScope()
    val swVarHomeTicket = SwHomeSignal.ticket
    LaunchedEffect(swVarHomeTicket) {
        val pending = SwHomeSignal.take() ?: return@LaunchedEffect
        val (card, like) = pending
        val people = state.board.swVarPeople.filter { it.swVarUserId != card.swVarUserId }
        state = state.copy(
            board = state.board.copy(
                swVarPeople = people,
                swVarIndex = state.board.swVarIndex.coerceIn(0, (people.size - 1).coerceAtLeast(0)),
            ),
        )
        swVarDecideScope.launch {
            if (like) homeUseCase.swFuncLike(card, "UserInfo") else homeUseCase.swFuncPass(card.swVarUserId, "UserInfo")
        }
    }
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
    fun onChat(card: SwPersonCard) {
        val profile = state.board.swVarProfile
        val first = !profile.swVarUsedFlash && profile.swVarFlashCount > 0
        state = state.copy(
            swVarFlashId = card.swVarUserId,
            swVarConnecting = first,
            swVarFlashOpen = !first,
        )
    }
    val board = state.board
    val flashing = board.swVarPeople.firstOrNull { it.swVarUserId == state.swVarFlashId }
    Box(Modifier.fillMaxSize()) {
        swFuncHomeBackdrop()
        if (board.swVarLoading && board.swVarPeople.isEmpty()) {
            swFuncLoading()
        } else if (board.swVarPeople.isEmpty()) {
            swFuncHomeEmpty(state.swVarError)
        } else {
            swFuncMatchBoard(board, ::onSelect, ::onOpen, ::onChat)
        }
        if (state.swVarConnecting && flashing != null) {
            swFuncConnectingSheet(
                mine = board.swVarProfile.swVarAvatar,
                target = flashing.swVarCover.ifBlank { flashing.swVarAvatar },
                mineName = board.swVarProfile.swVarNickname.ifBlank { "You" },
                targetName = flashing.swVarNickname.ifBlank { "Them" },
                targetMeta = listOfNotNull(
                    flashing.swVarAge.takeIf { it > 0 }?.toString(),
                    flashing.swVarDistance.takeIf { it.isNotBlank() },
                    if (flashing.swVarOnline) "Online" else null,
                ).joinToString(" · "),
                onLater = { state = state.copy(swVarConnecting = false, swVarFlashId = "") },
            ) {
                state = state.copy(swVarConnecting = false, swVarFlashOpen = true)
            }
        }
        if (state.swVarFlashOpen && flashing != null) {
            swFuncFlashSheet(
                flashing,
                board.swVarProfile.swVarAvatar,
                onClose = { state = state.copy(swVarFlashOpen = false, swVarFlashId = "") },
            ) { message ->
                state = state.copy(swVarFlashOpen = false, swVarPending = message)
            }
        }
        if (state.swVarPending.isNotBlank() && flashing != null) {
            val message = state.swVarPending
            val card = flashing
            LaunchedEffect(message, card.swVarUserId) {
                when (val result = chatUseCase.swFuncFlash(card, "Home", message)) {
                    is SwActionResult.SwMatched -> {
                        state = state.copy(swVarPending = "", swVarFlashId = "")
                        if (result.swVarRelationId.isNotBlank()) {
                            navigator.goTo(SwScreen.Chat(card.swVarUserId, result.swVarRelationId, card.swVarNickname, card.swVarCover))
                        }
                    }
                    is SwActionResult.SwNeedPay -> {
                        val vip = state.board.swVarProfile.swVarVip
                        val kind = swFuncPayKind(result.swVarCode, vip)
                        val scenario = if (result.swVarCode == SwNetCode.FLASHCHAT_LIMIT) "fc_limit" else "swipe_limit_right_10"
                        state = state.copy(swVarPending = "", swVarPayKind = kind, swVarScenario = scenario)
                    }
                    is SwActionResult.SwFailed -> state = state.copy(swVarPending = "", swVarNotice = result.swVarMessage)
                    SwActionResult.SwOk -> state = state.copy(swVarPending = "")
                }
            }
        }
        if (state.swVarPayKind == SwRechargeType.VIP) {
            LaunchedEffect(state.swVarScenario) {
                val scenario = state.swVarScenario
                state = state.copy(swVarPayKind = "")
                navigator.goTo(SwScreen.Pay(SwRechargeType.VIP, scenario, "Home"))
            }
        } else if (state.swVarPayKind.isNotBlank()) {
            swFuncPaySheet(
                kind = state.swVarPayKind,
                scenario = state.swVarScenario,
                entry = "Home",
                payUseCase = payUseCase,
                onClose = { state = state.copy(swVarPayKind = "") },
                onPurchased = {
                    state = state.copy(swVarPayKind = "", swVarNotice = "Purchase complete")
                    generation += 1
                },
                onFailed = { state = state.copy(swVarPayKind = "", swVarNotice = it) },
            )
        }
        if (state.swVarNotice.isNotBlank()) {
            swFuncMessageSheet(state.swVarNotice) { state = state.copy(swVarNotice = "") }
        }
    }
}

@Composable
private fun swFuncHomeBackdrop() {
    Box(Modifier.fillMaxSize().background(SwFitTokens.swVarHomeTop)) {
        Canvas(Modifier.fillMaxSize()) {
            val split = size.height * 0.45f
            val dip = 28.dp.toPx()
            val path = Path().apply {
                moveTo(0f, split)
                quadraticTo(size.width * 0.25f, split - dip, size.width * 0.5f, split + dip * 0.15f)
                quadraticTo(size.width * 0.75f, split + dip * 1.3f, size.width, split)
                lineTo(size.width, size.height)
                lineTo(0f, size.height)
                close()
            }
            drawPath(path, SwFitTokens.swVarHomeBottom)
        }
    }
}

@Composable
private fun swFuncHomeEmpty(error: String) {
    Box(Modifier.fillMaxSize().padding(bottom = 88.dp), contentAlignment = Alignment.Center) {
        SwFitTokens.swFuncText(
            if (error.isBlank()) "No one nearby yet" else error,
            TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 16.sp, textAlign = TextAlign.Center),
        )
    }
}

@Composable
private fun swFuncMatchBoard(
    board: SwHomeUiState.Board,
    onSelect: (Int) -> Unit,
    onOpen: (SwPersonCard) -> Unit,
    onChat: (SwPersonCard) -> Unit,
) {
    val people = board.swVarPeople
    val count = people.size
    val start = if (count <= 1) {
        0
    } else {
        val loop = 500
        loop * count + board.swVarIndex.coerceIn(0, count - 1)
    }
    val pager = rememberPagerState(initialPage = start) { if (count <= 1) count else count * 1000 }
    LaunchedEffect(pager.currentPage, count) {
        if (count > 0) onSelect(pager.currentPage % count)
    }
    val person = people[(pager.currentPage % count).coerceIn(0, people.lastIndex)]
    val intro = person.swVarAim.ifBlank { person.swVarTags.joinToString(" · ") }
    Column(Modifier.fillMaxSize()) {
        Column(Modifier.padding(start = 24.dp, top = 2.dp, end = 24.dp)) {
            SwFitTokens.swFuncText(
                com.shallwe.host.SwHostConfig.swVarDisplayName,
                TextStyle(color = SwFitTokens.swVarCta, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 22.sp, lineHeight = 24.sp),
            )
            SwFitTokens.swFuncText(
                person.swVarNickname.ifBlank { "Nearby" },
                TextStyle(color = SwFitTokens.swVarCta, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 16.sp, lineHeight = 18.sp),
            )
            if (intro.isNotBlank()) {
                SwFitTokens.swFuncText(
                    intro,
                    TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp, lineHeight = 16.sp),
                )
            }
        }
        HorizontalPager(
            state = pager,
            contentPadding = PaddingValues(horizontal = 28.dp),
            pageSpacing = 8.dp,
            modifier = Modifier.weight(1f).fillMaxWidth().padding(bottom = 88.dp),
        ) { page ->
            val index = page % count
            val offset = (pager.currentPage - page) + pager.currentPageOffsetFraction
            val scale = 1f - 0.1f * abs(offset).coerceIn(0f, 1f)
            val card = people[index]
            Box(
                Modifier
                    .graphicsLayer {
                        scaleX = scale
                        scaleY = scale
                    }
                    .padding(horizontal = 8.dp)
                    .fillMaxSize(),
            ) {
                Box(
                    Modifier
                        .padding(bottom = 24.dp)
                        .align(Alignment.Center)
                        .fillMaxWidth()
                        .aspectRatio(0.75f)
                        .shadow(16.dp, RoundedCornerShape(28.dp), ambientColor = Color.Black.copy(alpha = 0.12f), spotColor = Color.Black.copy(alpha = 0.12f))
                        .clip(RoundedCornerShape(28.dp))
                        .clickable { onOpen(card) },
                ) {
                    val photo = card.swVarCover.ifBlank { card.swVarAvatar }
                    if (photo.isNotBlank()) {
                        AsyncImage(
                            model = photo,
                            contentDescription = card.swVarNickname,
                            contentScale = ContentScale.Crop,
                            alignment = Alignment.TopCenter,
                            modifier = Modifier.fillMaxSize(),
                        )
                    } else {
                        Box(Modifier.fillMaxSize().background(SwFitTokens.swVarPanel), contentAlignment = Alignment.Center) {
                            SwFitTokens.swFuncText(
                                card.swVarNickname.trim().firstOrNull()?.uppercase() ?: "?",
                                TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 48.sp),
                            )
                        }
                    }
                }
                Row(
                    Modifier
                        .align(Alignment.BottomEnd)
                        .padding(end = 18.dp)
                        .clip(RoundedCornerShape(30.dp))
                        .background(SwFitTokens.swVarCta)
                        .clickable { onChat(card) }
                        .padding(horizontal = 20.dp, vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    SwFitTokens.swFuncText(
                        "Start Chat",
                        TextStyle(color = Color.White, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 15.sp),
                    )
                    Spacer(Modifier.width(6.dp))
                    Canvas(Modifier.size(18.dp)) {
                        val path = Path().apply {
                            moveTo(size.width * 0.2f, size.height * 0.5f)
                            lineTo(size.width * 0.72f, size.height * 0.5f)
                            moveTo(size.width * 0.48f, size.height * 0.24f)
                            lineTo(size.width * 0.78f, size.height * 0.5f)
                            lineTo(size.width * 0.48f, size.height * 0.76f)
                        }
                        drawPath(path, Color.White, style = androidx.compose.ui.graphics.drawscope.Stroke(width = 1.8.dp.toPx(), cap = androidx.compose.ui.graphics.StrokeCap.Round))
                    }
                }
            }
        }
    }
}
