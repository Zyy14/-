package com.shallwe.ui.detail

import android.os.Parcelable
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.shallwe.domain.social.SwTurnOn
import com.shallwe.net.ext.SwGenderType
import kotlinx.coroutines.launch
import com.bumble.appyx.core.modality.BuildContext
import com.bumble.appyx.core.node.Node
import com.bumble.appyx.core.node.NodeView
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
import org.koin.compose.koinInject

class SwDetailNode(
    buildContext: BuildContext,
    private val swVarUserId: String,
    private val swVarFrom: SwOpenFrom,
    private val swVarOnBack: () -> Unit,
    private val swVarOnEdit: () -> Unit,
    private val swVarOnChat: (userId: String, relationId: String, nickname: String, avatar: String) -> Unit,
) : Node(
    buildContext = buildContext,
    view = object : NodeView {
        @Composable
        override fun View(modifier: Modifier) {
            swFuncDetailView(swVarUserId, swVarFrom, swVarOnBack, swVarOnEdit, swVarOnChat, modifier)
        }
    },
)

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
private fun swFuncDetailView(
    userId: String,
    from: SwOpenFrom,
    onBack: () -> Unit,
    onEdit: () -> Unit,
    onChat: (String, String, String, String) -> Unit,
    modifier: Modifier,
    chatUseCase: SwChatUseCase = koinInject(),
    payUseCase: SwPayUseCase = koinInject(),
) {
    var state by rememberSaveable { mutableStateOf(SwDetailUiState()) }
    var reasons by remember { mutableStateOf<List<SwReportReason>>(emptyList()) }
    LaunchedEffect(userId) {
        val detail = chatUseCase.swFuncDetail(userId)
        val profile = chatUseCase.swFuncProfile()
        state = state.copy(swVarLoading = false, swVarDetail = detail, swVarProfile = profile, swVarNotice = if (detail == null) "Profile unavailable" else "")
    }
    val detail = state.swVarDetail
    Box(modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        if (state.swVarLoading && detail == null) {
            Column(Modifier.fillMaxSize()) {
                swFuncDetailTop(onBack = onBack, editing = false, onAction = {})
                Box(Modifier.weight(1f)) { swFuncLoading("Loading profile") }
            }
        } else if (detail != null) {
            swFuncFlowarDetail(
                detail = detail,
                from = from,
                free = state.swVarProfile.swVarFreeFlash,
                onBack = onBack,
                onTopAction = {
                    if (from == SwOpenFrom.SwSelf) onEdit() else state = state.copy(swVarReport = true)
                },
                onPreview = { index -> state = state.copy(swVarPreview = index) },
                onPass = { state = state.copy(swVarNotice = "Passing…") },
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
        if (state.swVarNotice == "Passing…" && card != null) {
            LaunchedEffect(card.swVarUserId) {
                when (val result = chatUseCase.swFuncPass(card.swVarUserId)) {
                    SwActionResult.SwOk -> onBack()
                    is SwActionResult.SwFailed -> state = state.copy(swVarNotice = result.swVarMessage)
                    else -> state = state.copy(swVarNotice = "")
                }
            }
        }
        if (state.swVarNotice == "Liking…" && card != null) {
            LaunchedEffect(card.swVarUserId) {
                swFuncHandleAction(chatUseCase.swFuncLike(card), card, state.swVarProfile.swVarVip, onChat) { kind, scenario, notice ->
                    state = state.copy(swVarNotice = notice, swVarPayKind = kind, swVarScenario = scenario)
                }
            }
        }
        if (state.swVarConnecting && card != null) {
            swFuncConnectingSheet(
                mine = state.swVarProfile.swVarAvatar,
                target = card.swVarAvatar.ifBlank { card.swVarCover },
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
                swFuncHandleAction(chatUseCase.swFuncFlash(card, from.swFuncFlashSource(), message), card, state.swVarProfile.swVarVip, onChat) { kind, scenario, notice ->
                    state = state.copy(swVarNotice = notice, swVarPayKind = kind, swVarScenario = scenario)
                }
            }
        }
        if (state.swVarPayKind.isNotBlank()) {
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
    onPass: () -> Unit,
    onLike: () -> Unit,
    onFlash: () -> Unit,
) {
    val card = detail.swVarCard
    val covers = card.swVarCovers.ifEmpty { listOf(card.swVarCover) }.filter { it.isNotBlank() }
    val pager = rememberPagerState { covers.size.coerceAtLeast(1) }
    val scope = rememberCoroutineScope()
    val thumbs = rememberScrollState()
    val density = LocalDensity.current
    LaunchedEffect(pager.currentPage, covers.size) {
        if (covers.size > 1) {
            val step = with(density) { 62.dp.toPx() }
            thumbs.animateScrollTo((pager.currentPage * step).toInt())
        }
    }
    Box(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        if (covers.isEmpty()) {
            Box(Modifier.fillMaxSize().background(SwFitTokens.swVarSurface))
        } else {
            HorizontalPager(
                state = pager,
                modifier = Modifier.fillMaxSize(),
                userScrollEnabled = covers.size > 1,
            ) { page ->
                AsyncImage(
                    model = covers[page],
                    contentDescription = card.swVarNickname,
                    contentScale = ContentScale.Crop,
                    alignment = Alignment.TopCenter,
                    modifier = Modifier.fillMaxSize().clickable { onPreview(page) },
                )
            }
        }
        Box(
            Modifier
                .fillMaxSize()
                .background(
                    Brush.verticalGradient(
                        0f to SwFitTokens.swVarPhotoScrimTop,
                        0.45f to SwFitTokens.swVarPhotoScrimMid,
                        1f to SwFitTokens.swVarPhotoScrimBottom,
                    ),
                ),
        )
        Column(Modifier.fillMaxSize()) {
            swFuncDetailTop(onBack, from == SwOpenFrom.SwSelf, onTopAction)
            Box(Modifier.weight(1f).fillMaxWidth()) {
                Column(
                    Modifier
                        .align(Alignment.BottomCenter)
                        .fillMaxWidth()
                        .verticalScroll(rememberScrollState()),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Column(
                        Modifier.fillMaxWidth().padding(horizontal = 32.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        if (covers.size > 1) {
                            swFuncDetailDots(pager.currentPage, covers.size)
                            Spacer(Modifier.height(12.dp))
                            Row(
                                Modifier.fillMaxWidth().horizontalScroll(thumbs),
                                horizontalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                covers.forEachIndexed { index, url ->
                                    val selected = index == pager.currentPage
                                    AsyncImage(
                                        model = url,
                                        contentDescription = "Thumb",
                                        contentScale = ContentScale.Crop,
                                        alignment = Alignment.TopCenter,
                                        modifier = Modifier
                                            .size(56.dp)
                                            .clip(RoundedCornerShape(8.dp))
                                            .border(2.dp, if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarGhostLine, RoundedCornerShape(8.dp))
                                            .clickable {
                                                scope.launch { pager.animateScrollToPage(index) }
                                                onPreview(index)
                                            },
                                    )
                                }
                            }
                            Spacer(Modifier.height(16.dp))
                        }
                        SwFitTokens.swFuncText(
                            card.swVarNickname,
                            TextStyle(
                                color = Color.White,
                                fontFamily = SwFitTokens.swVarFont,
                                fontWeight = FontWeight.Bold,
                                fontSize = 32.sp,
                                textAlign = TextAlign.Center,
                            ),
                        )
                        val shortLine = card.swVarAim.ifBlank {
                            listOfNotNull(
                                card.swVarAge.takeIf { it > 0 }?.toString(),
                                detail.swVarCity.takeIf { it.isNotBlank() },
                                if (from != SwOpenFrom.SwSelf && card.swVarOnline) "Online" else null,
                            ).joinToString(" · ")
                        }
                        if (shortLine.isNotBlank()) {
                            Spacer(Modifier.height(8.dp))
                            SwFitTokens.swFuncText(
                                shortLine,
                                TextStyle(color = Color.White.copy(alpha = 0.9f), fontFamily = SwFitTokens.swVarFont, fontSize = 18.sp, textAlign = TextAlign.Center),
                            )
                        }
                        val longLine = detail.swVarSign.ifBlank { detail.swVarAimLines.joinToString("\n") }
                        if (longLine.isNotBlank()) {
                            Spacer(Modifier.height(16.dp))
                            SwFitTokens.swFuncText(
                                longLine,
                                TextStyle(color = Color.White.copy(alpha = 0.85f), fontFamily = SwFitTokens.swVarFont, fontSize = 15.sp, lineHeight = 22.sp, textAlign = TextAlign.Center),
                            )
                        }
                    }
                    Column(
                        Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 32.dp, vertical = 16.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        swFuncDetailBody(detail, from != SwOpenFrom.SwSelf)
                    }
                    swFuncDetailActions(from, free, onPass, onLike, onFlash, Modifier.padding(start = 32.dp, end = 32.dp, bottom = 24.dp))
                }
            }
        }
    }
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
                    .width(if (active) 16.dp else 6.dp)
                    .height(6.dp)
                    .clip(RoundedCornerShape(3.dp))
                    .background(if (active) SwFitTokens.swVarPink else SwFitTokens.swVarGhostLine),
            )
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
private fun swFuncDetailBody(detail: SwPersonDetail, showPresence: Boolean) {
    val card = detail.swVarCard
    Column(
        Modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(10.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        val mark = when (card.swVarSex) {
            SwGenderType.MALE -> "Male"
            SwGenderType.FEMALE -> "Female"
            else -> ""
        }
        FlowRow(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (card.swVarVip) swFuncChip("SVIP", true)
            if (mark.isNotBlank()) swFuncChip(mark, false)
            if (showPresence) swFuncChip(if (card.swVarOnline) "Online" else "Active", card.swVarOnline)
            if (card.swVarAge > 0) swFuncChip(card.swVarAge.toString(), false)
            if (detail.swVarCity.isNotBlank()) swFuncChip(detail.swVarCity, false)
        }
        if (detail.swVarAimLines.isNotEmpty()) {
            swFuncSection("Now I Want")
            detail.swVarAimLines.forEach { line ->
                SwFitTokens.swFuncText(line, TextStyle(color = Color.White.copy(alpha = 0.85f), fontSize = 15.sp, textAlign = TextAlign.Center))
            }
        }
        val basics = listOf(detail.swVarWeight, detail.swVarHeight, detail.swVarProfession).filter { it.isNotBlank() }
        if (basics.isNotEmpty()) {
            swFuncSection("Basic information")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                basics.forEach { swFuncChip(it, false) }
            }
        }
        if (card.swVarTags.isNotEmpty()) {
            swFuncSection("Interests")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                card.swVarTags.forEach { swFuncChip(it, false) }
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
        TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 18.sp, textAlign = TextAlign.Center),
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
        SwFitTokens.swFuncText(label, TextStyle(color = if (lit) SwFitTokens.swVarOnAccent else Color.White, fontSize = 12.sp))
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
        SwFitTokens.swFuncText(item.swVarName, TextStyle(color = Color.White, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, textAlign = TextAlign.Center))
        if (item.swVarDesc.isNotBlank()) {
            SwFitTokens.swFuncText(item.swVarDesc, TextStyle(color = Color.White.copy(alpha = 0.75f), fontSize = 11.sp, textAlign = TextAlign.Center))
        }
    }
}

@Composable
private fun swFuncDetailActions(
    from: SwOpenFrom,
    free: Int,
    onPass: () -> Unit,
    onLike: () -> Unit,
    onFlash: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val showJudge = from == SwOpenFrom.SwHome
    val showFlash = from == SwOpenFrom.SwHome || from == SwOpenFrom.SwVisitor || from == SwOpenFrom.SwLikes
    if (!showJudge && !showFlash) return
    Row(modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        if (showJudge) {
            swFuncGoldPill("Like", onLike, Modifier.weight(1f))
            swFuncGhostPill("Skip", onPass, Modifier.weight(1f))
        }
        if (showFlash) {
            val label = if (free > 0) "Flash · $free" else "Flash Chat"
            if (showJudge) {
                swFuncGhostPill(label, onFlash, Modifier.weight(1f))
            } else {
                swFuncGoldPill(label, onFlash, Modifier.weight(1f))
            }
        }
    }
}

@Composable
private fun swFuncGoldPill(label: String, onClick: () -> Unit, modifier: Modifier = Modifier) {
    Box(
        modifier
            .height(48.dp)
            .clip(RoundedCornerShape(24.dp))
            .background(SwFitTokens.swVarPink)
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
            .height(48.dp)
            .clip(RoundedCornerShape(24.dp))
            .background(SwFitTokens.swVarGhost)
            .border(1.dp, SwFitTokens.swVarGhostLine, RoundedCornerShape(24.dp))
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        SwFitTokens.swFuncText(
            label,
            TextStyle(color = Color.White, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 13.sp),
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
