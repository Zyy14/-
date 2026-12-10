package com.shallwe.ui.detail

import com.shallwe.ui.token.swFuncCloseButton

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
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.ui.input.nestedscroll.NestedScrollConnection
import androidx.compose.ui.input.nestedscroll.NestedScrollSource
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.platform.LocalDensity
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
import com.shallwe.ui.token.swFuncPageHeader
import kotlinx.parcelize.Parcelize
import com.shallwe.ui.home.SwHomeSignal
import com.shallwe.ui.token.swFuncReportButton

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
    val homeUseCase = remember { SwInject.graph.homeUseCase }
    var state by rememberSaveable { mutableStateOf(SwDetailUiState()) }
    var starred by rememberSaveable { mutableStateOf(false) }
    var reasons by remember { mutableStateOf<List<SwReportReason>>(emptyList()) }
    var matched by remember { mutableStateOf(false) }
    LaunchedEffect(userId) {
        val detail = chatUseCase.swFuncDetail(userId)
        val profile = chatUseCase.swFuncProfile()
        starred = runCatching { homeUseCase.swFuncLoad().swVarFavorites.contains(userId) }.getOrDefault(false)
        state = state.copy(swVarLoading = false, swVarDetail = detail, swVarProfile = profile, swVarNotice = if (detail == null) "Profile unavailable" else "")
        matched = runCatching { chatUseCase.swFuncIsMatched(userId) }.getOrDefault(false)
    }
    val detail = state.swVarDetail
    Box(modifier.fillMaxSize().background(SwFitTokens.swVarBackdrop)) {
        if (state.swVarLoading && detail == null) {
            Column(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
                swFuncPageHeader("Profile") { navigator.pop() }
                Box(Modifier.weight(1f)) { swFuncLoading("Loading profile") }
            }
        } else if (detail != null) {
            swFuncStylorDetail(
                detail = detail,
                from = from,
                matched = matched,
                free = state.swVarProfile.swVarFreeFlash,
                starred = starred,
                onBack = { navigator.pop() },
                onStar = {
                    homeUseCase.swFuncToggleFavorite(userId)
                    starred = !starred
                },
                onEdit = { navigator.goTo(SwScreen.Edit) },
                onReport = { state = state.copy(swVarReport = true) },
                onPreview = { index -> state = state.copy(swVarPreview = index) },
                onLike = {
                    SwHomeSignal.post(detail.swVarCard, true)
                    navigator.pop()
                },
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
private fun swFuncStylorDetail(
    detail: SwPersonDetail,
    from: SwOpenFrom,
    matched: Boolean,
    free: Int,
    starred: Boolean,
    onBack: () -> Unit,
    onStar: () -> Unit,
    onEdit: () -> Unit,
    onReport: () -> Unit,
    onPreview: (Int) -> Unit,
    onLike: () -> Unit,
    onFlash: () -> Unit,
) {
    val card = detail.swVarCard
    val covers = card.swVarCovers.filter { it.isNotBlank() }.ifEmpty {
        listOf(card.swVarCover, card.swVarAvatar).filter { it.isNotBlank() }.distinct()
    }
    val pager = rememberPagerState { covers.size.coerceAtLeast(1) }
    val intro = card.swVarAim.ifBlank { detail.swVarSign }
    val about = detail.swVarSign.ifBlank { card.swVarAim }
    val blocks = buildList {
        if (about.isNotBlank()) add("About" to about)
        val facts = listOfNotNull(
            card.swVarAge.takeIf { it > 0 }?.let { "Age" to "$it" },
            detail.swVarCity.takeIf { it.isNotBlank() }?.let { "City" to it },
            detail.swVarProfession.takeIf { it.isNotBlank() }?.let { "Work" to it },
            detail.swVarHeight.takeIf { it.isNotBlank() }?.let { "Height" to it },
            detail.swVarWeight.takeIf { it.isNotBlank() }?.let { "Weight" to it },
            card.swVarDistance.takeIf { it.isNotBlank() }?.let { "Distance" to it },
        )
        addAll(facts)
        if (detail.swVarAimLines.isNotEmpty()) add("Looking for" to detail.swVarAimLines.joinToString("\n"))
        if (card.swVarTags.isNotEmpty()) add("Interests" to card.swVarTags.joinToString(" · "))
        detail.swVarTurnOnItems.forEach { item ->
            val line = listOf(item.swVarName, item.swVarDesc).filter { it.isNotBlank() }.joinToString(" · ")
            if (line.isNotBlank()) add(item.swVarName.ifBlank { "More" } to line)
        }
    }
    BoxWithConstraints(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        val density = LocalDensity.current
        val resting = maxHeight * 0.46f
        val limit = (maxHeight - 80.dp).coerceAtLeast(resting)
        val sheetHeight = remember(maxHeight) { mutableStateOf(resting) }
        val scroll = rememberScrollState()
        val connection = remember(maxHeight) {
            object : NestedScrollConnection {
                override fun onPreScroll(available: Offset, source: NestedScrollSource): Offset {
                    if (source != NestedScrollSource.UserInput || available.y >= 0f) return Offset.Zero
                    val current = sheetHeight.value
                    if (current >= limit) return Offset.Zero
                    val room = with(density) { (limit - current).toPx() }
                    val consumed = minOf(-available.y, room)
                    sheetHeight.value = current + with(density) { consumed.toDp() }
                    return Offset(0f, -consumed)
                }

                override fun onPostScroll(consumed: Offset, available: Offset, source: NestedScrollSource): Offset {
                    if (source != NestedScrollSource.UserInput || available.y <= 0f || scroll.value > 0) return Offset.Zero
                    val current = sheetHeight.value
                    if (current <= resting) return Offset.Zero
                    val room = with(density) { (current - resting).toPx() }
                    val take = minOf(available.y, room)
                    sheetHeight.value = current - with(density) { take.toDp() }
                    return Offset(0f, take)
                }
            }
        }
        if (covers.isEmpty()) {
            Box(Modifier.fillMaxSize().background(SwFitTokens.swVarPanel), contentAlignment = Alignment.Center) {
                SwFitTokens.swFuncText(
                    card.swVarNickname.trim().firstOrNull()?.uppercase() ?: "?",
                    TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 64.sp),
                )
            }
        } else {
            HorizontalPager(state = pager, modifier = Modifier.fillMaxSize()) { index ->
                AsyncImage(
                    model = covers[index],
                    contentDescription = card.swVarNickname,
                    contentScale = ContentScale.Crop,
                    alignment = Alignment.TopCenter,
                    modifier = Modifier.fillMaxSize().clickable { onPreview(index) },
                )
            }
        }
        if (covers.size > 1) {
            Row(
                Modifier.align(Alignment.BottomCenter).padding(bottom = sheetHeight.value + 16.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                covers.forEachIndexed { index, _ ->
                    Box(
                        Modifier
                            .size(if (index == pager.currentPage) 8.dp else 6.dp)
                            .clip(CircleShape)
                            .background(if (index == pager.currentPage) Color.White else Color.White.copy(alpha = 0.45f)),
                    )
                }
            }
        }
        Box(
            Modifier
                .align(Alignment.TopStart)
                .padding(start = 24.dp, top = 6.dp)
                .size(40.dp)
                .clip(CircleShape)
                .background(Color.White.copy(alpha = 0.3f))
                .clickable(onClick = onBack),
            contentAlignment = Alignment.Center,
        ) { swFuncChevronLeft(SwFitTokens.swVarInk) }
        Box(
            Modifier
                .align(Alignment.TopEnd)
                .padding(end = 24.dp, top = 6.dp)
                .size(40.dp)
                .clip(CircleShape)
                .background(Color.White.copy(alpha = 0.3f))
                .clickable(onClick = if (from == SwOpenFrom.SwSelf) onEdit else onStar),
            contentAlignment = Alignment.Center,
        ) {
            if (from == SwOpenFrom.SwSelf) swFuncPencil(SwFitTokens.swVarInk) else swFuncStarMark(starred)
        }
        Column(
            Modifier
                .align(Alignment.BottomCenter)
                .height(sheetHeight.value)
                .fillMaxWidth()
                .nestedScroll(connection)
                .clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp))
                .background(SwFitTokens.swVarPanel),
        ) {
            Column(
                Modifier
                    .weight(1f)
                    .verticalScroll(scroll)
                    .padding(start = 24.dp, end = 24.dp, bottom = 12.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                Box(Modifier.fillMaxWidth().padding(top = 10.dp), contentAlignment = Alignment.Center) {
                    Box(
                        Modifier
                            .width(40.dp)
                            .height(4.dp)
                            .clip(RoundedCornerShape(2.dp))
                            .background(SwFitTokens.swVarDivider),
                    )
                }
                Column {
                    SwFitTokens.swFuncText(
                        card.swVarNickname.ifBlank { "Profile" },
                        TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 28.sp),
                    )
                    if (intro.isNotBlank()) {
                        Spacer(Modifier.height(6.dp))
                        SwFitTokens.swFuncText(
                            intro,
                            TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp),
                        )
                    }
                }
                blocks.forEach { (label, value) ->
                    Column {
                        SwFitTokens.swFuncText(
                            label,
                            TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 13.sp),
                        )
                        Spacer(Modifier.height(8.dp))
                        SwFitTokens.swFuncText(
                            value,
                            TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 16.sp, lineHeight = 22.sp),
                        )
                    }
                }
                if (from != SwOpenFrom.SwSelf && from != SwOpenFrom.SwChat) {
                    swFuncReportButton(onReport)
                }
            }
            swFuncStylorActions(from, matched, free, onLike, onFlash)
        }
    }
}

@Composable
private fun swFuncStarMark(filled: Boolean) {
    Canvas(Modifier.size(22.dp)) {
        val path = Path().apply {
            moveTo(size.width * 0.50f, size.height * 0.08f)
            lineTo(size.width * 0.62f, size.height * 0.36f)
            lineTo(size.width * 0.92f, size.height * 0.38f)
            lineTo(size.width * 0.68f, size.height * 0.58f)
            lineTo(size.width * 0.76f, size.height * 0.90f)
            lineTo(size.width * 0.50f, size.height * 0.72f)
            lineTo(size.width * 0.24f, size.height * 0.90f)
            lineTo(size.width * 0.32f, size.height * 0.58f)
            lineTo(size.width * 0.08f, size.height * 0.38f)
            lineTo(size.width * 0.38f, size.height * 0.36f)
            close()
        }
        drawPath(path, if (filled) SwFitTokens.swVarStar else SwFitTokens.swVarInk, style = if (filled) androidx.compose.ui.graphics.drawscope.Fill else Stroke(width = 1.6.dp.toPx()))
    }
}

@Composable
private fun swFuncStylorActions(
    from: SwOpenFrom,
    matched: Boolean,
    free: Int,
    onLike: () -> Unit,
    onFlash: () -> Unit,
) {
    val showLike = from == SwOpenFrom.SwHome
    val showFlash = !matched && (from == SwOpenFrom.SwHome || from == SwOpenFrom.SwVisitor || from == SwOpenFrom.SwLikes)
    if (!showLike && !showFlash) {
        Spacer(Modifier.height(16.dp))
        return
    }
    Row(
        Modifier.fillMaxWidth().padding(start = 24.dp, end = 24.dp, bottom = 16.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (showLike) swFuncStylorAction("Like", Modifier.weight(1f), onLike)
        if (showFlash) {
            val label = if (free > 0 && from == SwOpenFrom.SwHome) "Flash · $free" else "Flash Chat"
            swFuncStylorAction(label, Modifier.weight(1f), onFlash)
        }
    }
}

@Composable
private fun swFuncStylorAction(label: String, modifier: Modifier, onClick: () -> Unit) {
    Box(
        modifier
            .clip(RoundedCornerShape(16.dp))
            .background(SwFitTokens.swVarPink)
            .clickable(onClick = onClick)
            .padding(vertical = 14.dp),
        contentAlignment = Alignment.Center,
    ) {
        SwFitTokens.swFuncText(
            label,
            TextStyle(color = SwFitTokens.swVarOnAccent, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 15.sp),
        )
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
        Box(Modifier.align(Alignment.TopEnd).padding(16.dp)) {
            swFuncCloseButton(onClose)
        }
        if (covers.size > 1) {
            SwFitTokens.swFuncText(
                "${pager.currentPage + 1}/${covers.size}",
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 16.sp),
            )
        }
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
