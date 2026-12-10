package com.shallwe.ui.detail

import android.os.Parcelable
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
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
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.shallwe.domain.social.SwTurnOn
import com.shallwe.net.ext.SwGenderType
import com.shallwe.net.ext.SwRechargeType
import com.shallwe.di.SwInject
import com.shallwe.ui.shell.SwNavigator
import com.shallwe.ui.shell.SwScreen
import com.shallwe.domain.social.SwActionResult
import com.shallwe.domain.social.SwChatUseCase
import com.shallwe.domain.social.SwPayUseCase
import com.shallwe.domain.social.SwOpenFrom
import com.shallwe.domain.social.SwPersonCard
import com.shallwe.domain.social.SwPersonDetail
import com.shallwe.domain.social.SwProfileSnapshot
import com.shallwe.domain.social.SwReportReason
import com.shallwe.net.SwNetCode
import com.shallwe.ui.social.swFuncConnectingSheet
import com.shallwe.ui.social.swFuncFlashSheet
import com.shallwe.ui.social.swFuncMessageSheet
import com.shallwe.ui.social.swFuncPayKind
import com.shallwe.ui.social.swFuncPaySheet
import com.shallwe.ui.social.swFuncReportSheet
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncLoading
import kotlinx.parcelize.Parcelize

@Parcelize
private data class SwDetailUiState(
    val swVarDetail: SwPersonDetail? = null,
    val swVarProfile: SwProfileSnapshot = SwProfileSnapshot(),
    val swVarLoading: Boolean = true,
    val swVarPayKind: String = "",
    val swVarScenario: String = "",
    val swVarConnecting: Boolean = false,
    val swVarFlash: Boolean = false,
    val swVarNotice: String = "",
    val swVarReport: Boolean = false,
    val swVarPreview: Int = -1,
) : Parcelable

@Composable
fun SwDetailContent(
    userId: String,
    from: SwOpenFrom,
    navigator: SwNavigator,
    modifier: Modifier = Modifier,
) {
    val chatUseCase = remember { SwInject.graph.chatUseCase }
    val payUseCase = remember { SwInject.graph.payUseCase }
    var state by rememberSaveable { mutableStateOf(SwDetailUiState()) }
    var reasons by remember { mutableStateOf<List<SwReportReason>>(emptyList()) }
    LaunchedEffect(userId) {
        val detail = chatUseCase.swFuncDetail(userId)
        val profile = chatUseCase.swFuncProfile()
        state = state.copy(swVarLoading = false, swVarDetail = detail, swVarProfile = profile, swVarNotice = if (detail == null) "Profile unavailable" else "")
    }
    val detail = state.swVarDetail
    Box(modifier.fillMaxSize().background(SwFitTokens.swVarBackdrop)) {
        if (state.swVarLoading && detail == null) {
            Column(Modifier.fillMaxSize()) {
                swFuncDetailTop(onBack = { navigator.pop() }, editing = false, onAction = {})
                Box(Modifier.weight(1f)) { swFuncLoading("Loading profile") }
            }
        } else if (detail != null) {
            swFuncFlowarDetail(
                detail = detail,
                from = from,
                free = state.swVarProfile.swVarFreeFlash,
                onBack = { navigator.pop() },
                onTopAction = {
                    if (from == SwOpenFrom.SwSelf) navigator.goTo(SwScreen.Edit) else state = state.copy(swVarReport = true)
                },
                onPreview = { index -> state = state.copy(swVarPreview = index) },
                onLike = { state = state.copy(swVarNotice = "Liking…") },
                onFlash = {
                    val used = state.swVarProfile.swVarUsedFlash
                    val count = state.swVarProfile.swVarFlashCount
                    val first = from != SwOpenFrom.SwVisitor && !used && count > 0
                    state = if (first) state.copy(swVarConnecting = true) else state.copy(swVarFlash = true)
                },
            )
        }
        val card = detail?.swVarCard
        if (state.swVarNotice == "Liking…" && card != null) {
            LaunchedEffect(card.swVarUserId) {
                swFuncHandleAction(chatUseCase.swFuncLike(card), card, state.swVarProfile.swVarVip, { id, relation, name, photo ->
                    navigator.goTo(SwScreen.Chat(id, relation, name, photo))
                }) { kind, scenario, notice ->
                    state = state.copy(swVarNotice = notice, swVarPayKind = kind, swVarScenario = scenario)
                }
            }
        }
        if (state.swVarConnecting && card != null) {
            swFuncConnectingSheet(
                mine = state.swVarProfile.swVarAvatar,
                target = card.swVarCover.ifBlank { card.swVarAvatar },
                mineName = state.swVarProfile.swVarNickname.ifBlank { "You" },
                targetName = card.swVarNickname.ifBlank { "Them" },
                targetMeta = listOfNotNull(
                    card.swVarAge.takeIf { it > 0 }?.toString(),
                    card.swVarDistance.takeIf { it.isNotBlank() },
                    if (card.swVarOnline) "Online" else null,
                ).joinToString(" · "),
                onLater = { state = state.copy(swVarConnecting = false) },
            ) {
                state = state.copy(swVarConnecting = false, swVarFlash = true)
            }
        }
        if (state.swVarFlash && card != null) {
            swFuncFlashSheet(card, state.swVarProfile.swVarAvatar, onClose = { state = state.copy(swVarFlash = false) }) { message ->
                state = state.copy(swVarFlash = false, swVarNotice = "Flashing…$message")
            }
        }
        if (state.swVarPreview >= 0 && card != null) {
            val covers = card.swVarCovers.ifEmpty { listOf(card.swVarCover) }.filter { it.isNotBlank() }
            if (covers.isNotEmpty()) {
                swFuncCoverPreview(covers, state.swVarPreview.coerceIn(0, covers.lastIndex)) {
                    state = state.copy(swVarPreview = -1)
                }
            }
        }
        if (state.swVarNotice.startsWith("Flashing…") && card != null) {
            val message = state.swVarNotice.removePrefix("Flashing…")
            LaunchedEffect(message) {
                swFuncHandleAction(chatUseCase.swFuncFlash(card, from.swFuncFlashSource(), message), card, state.swVarProfile.swVarVip, { id, relation, name, photo ->
                    navigator.goTo(SwScreen.Chat(id, relation, name, photo))
                }) { kind, scenario, notice ->
                    state = state.copy(swVarNotice = notice, swVarPayKind = kind, swVarScenario = scenario)
                }
            }
        }
        if (state.swVarPayKind == SwRechargeType.VIP) {
            LaunchedEffect(state.swVarScenario) {
                val scenario = state.swVarScenario
                state = state.copy(swVarPayKind = "")
                navigator.goTo(SwScreen.Pay(SwRechargeType.VIP, scenario, "Detail"))
            }
        } else if (state.swVarPayKind.isNotBlank()) {
            swFuncPaySheet(
                kind = state.swVarPayKind,
                scenario = state.swVarScenario,
                payUseCase = payUseCase,
                onClose = { state = state.copy(swVarPayKind = "") },
                onPurchased = { state = state.copy(swVarPayKind = "", swVarNotice = "Purchase complete") },
                onFailed = { state = state.copy(swVarPayKind = "", swVarNotice = it) },
            )
        }
        if (state.swVarReport) {
            LaunchedEffect(Unit) { reasons = chatUseCase.swFuncReportReasons() }
            swFuncReportSheet(reasons, onClose = { state = state.copy(swVarReport = false) }) { types, note ->
                state = state.copy(swVarReport = false, swVarNotice = types.joinToString(",") + "|" + note)
            }
        }
        if (state.swVarNotice.contains("|") && detail?.swVarCard != null) {
            val parts = state.swVarNotice.split("|", limit = 2)
            LaunchedEffect(state.swVarNotice) {
                val result = chatUseCase.swFuncReport(detail.swVarCard.swVarUserId, parts[0].split(","), parts.getOrElse(1) { "" })
                state = state.copy(swVarNotice = if (result is SwActionResult.SwFailed) result.swVarMessage else "Report sent")
            }
        }
        if (state.swVarNotice.isNotBlank() && !state.swVarNotice.endsWith("…") && !state.swVarNotice.startsWith("Flashing") && !state.swVarNotice.contains("|")) {
            swFuncMessageSheet(state.swVarNotice) { state = state.copy(swVarNotice = "") }
        }
    }
}

@Composable
private fun swFuncFlowarDetail(
    detail: SwPersonDetail,
    from: SwOpenFrom,
    free: Int,
    onBack: () -> Unit,
    onTopAction: () -> Unit,
    onPreview: (Int) -> Unit,
    onLike: () -> Unit,
    onFlash: () -> Unit,
) {
    val card = detail.swVarCard
    val covers = card.swVarCovers.filter { it.isNotBlank() }.ifEmpty {
        listOf(card.swVarCover, card.swVarAvatar).filter { it.isNotBlank() }.distinct()
    }
    val looping = covers.size > 1
    val pager = rememberPagerState(
        initialPage = if (looping) covers.size * 400 else 0,
    ) { if (looping) covers.size * 800 else covers.size.coerceAtLeast(1) }
    val page = if (covers.isEmpty()) 0 else pager.currentPage % covers.size
    LaunchedEffect(pager.currentPage, covers.size) {
        if (!looping) return@LaunchedEffect
        val edge = covers.size * 40
        if (pager.currentPage < edge || pager.currentPage > covers.size * 800 - edge) {
            pager.scrollToPage(covers.size * 400 + (pager.currentPage % covers.size))
        }
        kotlinx.coroutines.delay(3200)
        if (!pager.isScrollInProgress) pager.animateScrollToPage(pager.currentPage + 1)
    }
    val subtitle = listOfNotNull(
        detail.swVarProfession.takeIf { it.isNotBlank() },
        detail.swVarCity.takeIf { it.isNotBlank() },
        card.swVarAge.takeIf { it > 0 }?.let { "$it" },
    ).joinToString(" · ")
    val quote = detail.swVarSign.ifBlank { card.swVarAim }
    val about = buildList {
        if (detail.swVarSign.isNotBlank() && detail.swVarAimLines.isNotEmpty()) addAll(detail.swVarAimLines)
        else if (quote.isBlank()) detail.swVarAimLines.forEach { add(it) }
        listOf(detail.swVarHeight, detail.swVarWeight).filter { it.isNotBlank() }.forEach { add(it) }
        detail.swVarTurnOnItems.forEach { item ->
            val line = listOf(item.swVarName, item.swVarDesc).filter { it.isNotBlank() }.joinToString(" · ")
            if (line.isNotBlank()) add(line)
        }
    }.joinToString("\n")
    val topics = buildList {
        if (card.swVarVip) add("Premium")
        when (card.swVarSex) {
            SwGenderType.MALE -> add("Male")
            SwGenderType.FEMALE -> add("Female")
        }
        if (from != SwOpenFrom.SwSelf) add(if (card.swVarOnline) "Online" else "Active")
        addAll(card.swVarTags)
        addAll(detail.swVarTurnOnItems.map { it.swVarName }.filter { it.isNotBlank() })
    }
    BoxWithConstraints(Modifier.fillMaxSize().background(Color.Black)) {
        if (covers.isEmpty()) {
            Box(Modifier.fillMaxSize().background(SwFitTokens.swVarHeader), contentAlignment = Alignment.Center) {
                SwFitTokens.swFuncText(
                    card.swVarNickname.trim().firstOrNull()?.uppercase() ?: "?",
                    TextStyle(color = Color.White.copy(alpha = 0.15f), fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 120.sp),
                )
            }
        } else {
            HorizontalPager(
                state = pager,
                modifier = Modifier.fillMaxSize(),
                userScrollEnabled = looping,
            ) { index ->
                val photo = covers[index % covers.size]
                AsyncImage(
                    model = photo,
                    contentDescription = card.swVarNickname,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize().clickable { onPreview(index % covers.size) },
                )
            }
        }
        Box(
            Modifier.fillMaxSize().background(
                Brush.verticalGradient(
                    0f to Color.Transparent,
                    0.6f to Color.Black.copy(alpha = 0.3f),
                    1f to Color.Black.copy(alpha = 0.7f),
                ),
            ),
        )
        if (looping) {
            Box(
                Modifier
                    .align(Alignment.TopCenter)
                    .padding(top = maxHeight * 0.38f - 28.dp),
            ) {
                swFuncDetailDots(page, covers.size)
            }
        }
        Column(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .fillMaxHeight(0.62f)
                .clip(RoundedCornerShape(topStart = 32.dp, topEnd = 32.dp))
                .background(SwFitTokens.swVarSurface),
        ) {
            Box(
                Modifier
                    .padding(top = 12.dp)
                    .align(Alignment.CenterHorizontally)
                    .width(40.dp)
                    .height(4.dp)
                    .clip(RoundedCornerShape(2.dp))
                    .background(SwFitTokens.swVarDivider),
            )
            Column(
                Modifier
                    .weight(1f)
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = 24.dp, vertical = 16.dp),
            ) {
                SwFitTokens.swFuncText(
                    card.swVarNickname.ifBlank { "Profile" },
                    TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 32.sp),
                )
                if (subtitle.isNotBlank()) {
                    Spacer(Modifier.height(4.dp))
                    SwFitTokens.swFuncText(
                        subtitle,
                        TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Medium, fontSize = 16.sp),
                    )
                }
                if (quote.isNotBlank()) {
                    Spacer(Modifier.height(24.dp))
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(16.dp))
                            .background(SwFitTokens.swVarPink.copy(alpha = 0.1f))
                            .border(1.dp, SwFitTokens.swVarPink.copy(alpha = 0.2f), RoundedCornerShape(16.dp))
                            .padding(16.dp),
                    ) {
                        SwFitTokens.swFuncText("“", TextStyle(color = SwFitTokens.swVarPink, fontSize = 24.sp))
                        Spacer(Modifier.width(12.dp))
                        SwFitTokens.swFuncText(
                            quote,
                            TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 15.sp, lineHeight = 22.sp),
                        )
                    }
                }
                if (about.isNotBlank()) {
                    Spacer(Modifier.height(24.dp))
                    SwFitTokens.swFuncText(
                        "About",
                        TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 20.sp),
                    )
                    Spacer(Modifier.height(12.dp))
                    SwFitTokens.swFuncText(
                        about,
                        TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 15.sp, lineHeight = 24.sp),
                    )
                }
                if (topics.isNotEmpty()) {
                    Spacer(Modifier.height(24.dp))
                    SwFitTokens.swFuncText(
                        "Expertise",
                        TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 20.sp),
                    )
                    Spacer(Modifier.height(12.dp))
                    swFuncExpertise(topics)
                }
                Spacer(Modifier.height(32.dp))
                swFuncDetailActions(from, free, onLike, onFlash)
                Spacer(Modifier.height(24.dp))
            }
        }
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 12.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            swFuncOverlayBubble(onBack) { swFuncChevronLeft(Color.White) }
            swFuncOverlayBubble(onTopAction) {
                if (from == SwOpenFrom.SwSelf) swFuncPencil(Color.White) else swFuncDots(Color.White)
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun swFuncExpertise(topics: List<String>) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        topics.distinct().forEach { topic ->
            Box(
                Modifier
                    .clip(RoundedCornerShape(20.dp))
                    .background(SwFitTokens.swVarPink.copy(alpha = 0.1f))
                    .border(1.dp, SwFitTokens.swVarPink.copy(alpha = 0.3f), RoundedCornerShape(20.dp))
                    .padding(horizontal = 14.dp, vertical = 8.dp),
            ) {
                SwFitTokens.swFuncText(
                    topic,
                    TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Medium, fontSize = 13.sp),
                )
            }
        }
    }
}

@Composable
private fun swFuncOverlayBubble(onClick: () -> Unit, glyph: @Composable () -> Unit) {
    Box(
        Modifier
            .padding(8.dp)
            .size(40.dp)
            .clip(CircleShape)
            .background(Color.Black.copy(alpha = 0.3f))
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { glyph() }
}

@Composable
private fun swFuncDetailDots(current: Int, total: Int) {
    val window = 4
    val display = minOf(window, total)
    val start = if (total > window) (current - window + 1).coerceIn(0, total - window) else 0
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        repeat(display) { offset ->
            val index = start + offset
            val active = index == current
            Box(
                Modifier
                    .width(if (active) 18.dp else 6.dp)
                    .height(6.dp)
                    .clip(RoundedCornerShape(3.dp))
                    .background(if (active) Color.White else Color.White.copy(alpha = 0.45f)),
            )
        }
    }
}

@Composable
private fun swFuncRoundAction(onClick: () -> Unit, glyph: @Composable () -> Unit) {
    Box(
        Modifier
            .size(44.dp)
            .shadow(6.dp, CircleShape)
            .clip(CircleShape)
            .background(Color.White)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        glyph()
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun swFuncSpotlightTags(detail: SwPersonDetail, showPresence: Boolean) {
    val card = detail.swVarCard
    val tags = buildList {
        if (card.swVarVip) add("SVIP")
        when (card.swVarSex) {
            SwGenderType.MALE -> add("Male")
            SwGenderType.FEMALE -> add("Female")
        }
        if (showPresence) add(if (card.swVarOnline) "Online" else "Active")
        card.swVarTags.forEach { add(it) }
    }
    if (tags.isEmpty()) return
    Spacer(Modifier.height(12.dp))
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        tags.forEach { label ->
            Box(
                Modifier
                    .clip(RoundedCornerShape(22.dp))
                    .background(SwFitTokens.swVarPinkSoft.copy(alpha = 0.55f))
                    .border(1.dp, SwFitTokens.swVarPink.copy(alpha = 0.25f), RoundedCornerShape(22.dp))
                    .padding(horizontal = 12.dp, vertical = 6.dp),
            ) {
                SwFitTokens.swFuncText(
                    label,
                    TextStyle(color = SwFitTokens.swVarPink, fontWeight = FontWeight.SemiBold, fontSize = 13.sp),
                )
            }
        }
    }
}

@Composable
private fun swFuncDetailTop(onBack: () -> Unit, editing: Boolean, onAction: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        swFuncOverlayIcon(onBack) { swFuncChevronLeft(Color.White) }
        swFuncOverlayIcon(onAction) {
            if (editing) swFuncPencil(SwFitTokens.swVarPink) else swFuncDots(Color.White)
        }
    }
}

@Composable
private fun swFuncOverlayIcon(onClick: () -> Unit, glyph: @Composable () -> Unit) {
    Box(Modifier.size(40.dp).clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        glyph()
    }
}

@Composable
private fun swFuncChevronLeft(color: Color) {
    Canvas(Modifier.size(18.dp)) {
        val stroke = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round)
        val path = Path().apply {
            moveTo(size.width * 0.68f, size.height * 0.16f)
            lineTo(size.width * 0.30f, size.height * 0.50f)
            lineTo(size.width * 0.68f, size.height * 0.84f)
        }
        drawPath(path, color, style = stroke)
    }
}

@Composable
private fun swFuncDots(color: Color) {
    Canvas(Modifier.size(18.dp)) {
        val radius = 1.6.dp.toPx()
        drawCircle(color, radius, Offset(size.width * 0.2f, size.height * 0.5f))
        drawCircle(color, radius, Offset(size.width * 0.5f, size.height * 0.5f))
        drawCircle(color, radius, Offset(size.width * 0.8f, size.height * 0.5f))
    }
}

@Composable
private fun swFuncPencil(color: Color) {
    Canvas(Modifier.size(18.dp)) {
        val stroke = Stroke(width = 1.6.dp.toPx(), cap = StrokeCap.Round)
        drawLine(color, Offset(size.width * 0.22f, size.height * 0.72f), Offset(size.width * 0.72f, size.height * 0.22f), stroke.width, StrokeCap.Round)
        drawLine(color, Offset(size.width * 0.62f, size.height * 0.16f), Offset(size.width * 0.84f, size.height * 0.38f), stroke.width, StrokeCap.Round)
    }
}

@Composable
private fun swFuncCoverPreview(covers: List<String>, start: Int, onClose: () -> Unit) {
    val pager = rememberPagerState(initialPage = start) { covers.size }
    Box(Modifier.fillMaxSize().background(SwFitTokens.swVarScrim).clickable(onClick = onClose)) {
        HorizontalPager(state = pager, modifier = Modifier.fillMaxSize()) { page ->
            AsyncImage(
                model = covers[page],
                contentDescription = "Preview",
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        }
        Box(Modifier.align(Alignment.TopEnd).padding(16.dp).clickable(onClick = onClose)) {
            SwFitTokens.swFuncText("✕", TextStyle(color = SwFitTokens.swVarInk, fontSize = 22.sp))
        }
        if (covers.size > 1) {
            SwFitTokens.swFuncText(
                "${pager.currentPage + 1}/${covers.size}",
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 16.sp),
            )
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun swFuncDetailBody(detail: SwPersonDetail) {
    Column(
        Modifier.fillMaxWidth().padding(top = 16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        if (detail.swVarAimLines.isNotEmpty() && detail.swVarSign.isNotBlank()) {
            swFuncSection("Now I Want")
            detail.swVarAimLines.forEach { line ->
                SwFitTokens.swFuncText(line, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 15.sp, lineHeight = 22.sp))
            }
        }
        val basics = listOf(detail.swVarHeight, detail.swVarWeight).filter { it.isNotBlank() }
        if (basics.isNotEmpty()) {
            swFuncSection("Basic information")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                basics.forEach { swFuncChip(it, false) }
            }
        }
        if (detail.swVarTurnOnItems.isNotEmpty()) {
            swFuncSection("Turn ons")
            detail.swVarTurnOnItems.chunked(2).forEach { row ->
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                    row.forEach { item ->
                        Box(Modifier.weight(1f)) { swFuncTurnOn(item) }
                    }
                    if (row.size == 1) Spacer(Modifier.weight(1f))
                }
            }
        }
    }
}

@Composable
private fun swFuncSection(title: String) {
    SwFitTokens.swFuncText(
        title,
        TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 16.sp),
    )
}

@Composable
private fun swFuncChip(label: String, lit: Boolean) {
    Box(
        Modifier
            .clip(RoundedCornerShape(24.dp))
            .background(if (lit) SwFitTokens.swVarPink else SwFitTokens.swVarGhost)
            .padding(horizontal = 10.dp, vertical = 6.dp),
    ) {
        SwFitTokens.swFuncText(label, TextStyle(color = if (lit) SwFitTokens.swVarOnAccent else SwFitTokens.swVarInk, fontSize = 12.sp))
    }
}

@Composable
private fun swFuncTurnOn(item: SwTurnOn) {
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(SwFitTokens.swVarGhost)
            .padding(bottom = 10.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        if (item.swVarIcon.isNotBlank()) {
            AsyncImage(
                model = item.swVarIcon,
                contentDescription = item.swVarName,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxWidth().aspectRatio(155f / 92f),
            )
        }
        SwFitTokens.swFuncText(item.swVarName, TextStyle(color = SwFitTokens.swVarInk, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, textAlign = TextAlign.Center))
        if (item.swVarDesc.isNotBlank()) {
            SwFitTokens.swFuncText(item.swVarDesc, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 11.sp, textAlign = TextAlign.Center))
        }
    }
}

@Composable
private fun swFuncDetailActions(
    from: SwOpenFrom,
    free: Int,
    onLike: () -> Unit,
    onFlash: () -> Unit,
) {
    val showJudge = from == SwOpenFrom.SwHome
    val showFlash = from == SwOpenFrom.SwHome || from == SwOpenFrom.SwVisitor || from == SwOpenFrom.SwLikes
    if (!showJudge && !showFlash) return
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (showJudge) {
            swFuncPinnedChat("Like", onLike, Modifier.fillMaxWidth())
        }
        if (showFlash) {
            val label = if (free > 0) "Flash Chat · $free" else "Flash Chat"
            swFuncPinnedChat(label, onFlash, Modifier.fillMaxWidth())
        }
    }
}

@Composable
private fun swFuncPinnedChat(label: String, onClick: () -> Unit, modifier: Modifier = Modifier) {
    Box(
        modifier
            .height(54.dp)
            .shadow(4.dp, RoundedCornerShape(16.dp), ambientColor = SwFitTokens.swVarPink.copy(alpha = 0.45f), spotColor = SwFitTokens.swVarPink.copy(alpha = 0.45f))
            .clip(RoundedCornerShape(16.dp))
            .background(SwFitTokens.swVarPink)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        SwFitTokens.swFuncText(
            label,
            TextStyle(color = Color.White, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 16.sp),
        )
    }
}

@Composable
private fun swFuncGoldPill(label: String, onClick: () -> Unit, modifier: Modifier = Modifier) {
    Box(
        modifier
            .height(48.dp)
            .clip(RoundedCornerShape(24.dp))
            .background(SwFitTokens.swVarRose)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        SwFitTokens.swFuncText(
            label,
            TextStyle(color = SwFitTokens.swVarOnAccent, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 13.sp),
        )
    }
}

@Composable
private fun swFuncGhostPill(label: String, onClick: () -> Unit, modifier: Modifier = Modifier) {
    Box(
        modifier
            .height(54.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(Color.White)
            .border(1.dp, SwFitTokens.swVarPinkSoft, RoundedCornerShape(16.dp))
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        SwFitTokens.swFuncText(
            label,
            TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 13.sp),
        )
    }
}

private fun SwOpenFrom.swFuncFlashSource(): String = when (this) {
    SwOpenFrom.SwVisitor -> "HomeCard"
    SwOpenFrom.SwLikes -> "ILike"
    else -> "Home"
}

private fun swFuncHandleAction(
    result: SwActionResult,
    card: SwPersonCard,
    vip: Boolean,
    onChat: (String, String, String, String) -> Unit,
    onState: (kind: String, scenario: String, notice: String) -> Unit,
) {
    when (result) {
        SwActionResult.SwOk -> onState("", "", "Saved")
        is SwActionResult.SwMatched -> {
            if (result.swVarRelationId.isNotBlank()) {
                onChat(card.swVarUserId, result.swVarRelationId, card.swVarNickname, card.swVarCover)
            } else {
                onState("", "", "It's a match")
            }
        }
        is SwActionResult.SwNeedPay -> {
            val kind = swFuncPayKind(result.swVarCode, vip)
            val scenario = when (result.swVarCode) {
                SwNetCode.FLASHCHAT_LIMIT -> "fc_limit"
                SwNetCode.INSUFFICIENT_BALANCE -> "swipe_limit_right_10"
                else -> "wlm_vip_model"
            }
            onState(kind, scenario, "")
        }
        is SwActionResult.SwFailed -> onState("", "", result.swVarMessage)
    }
}
