package com.shallwe.ui.detail

import android.os.Parcelable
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
import androidx.compose.foundation.shape.CircleShape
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
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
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
import com.shallwe.ui.token.swFuncBackButton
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
        Column(Modifier.fillMaxSize()) {
            Row(Modifier.fillMaxWidth().padding(16.dp), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                swFuncBackButton(onBack)
                if (from == SwOpenFrom.SwSelf) {
                    Box(Modifier.clickable(onClick = onEdit).padding(8.dp)) {
                        SwFitTokens.swFuncText("Edit", TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp))
                    }
                } else {
                    Box(Modifier.clickable { state = state.copy(swVarReport = true) }.padding(8.dp)) {
                        SwFitTokens.swFuncText("More", TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp))
                    }
                }
            }
            if (state.swVarLoading && detail == null) {
                Box(Modifier.weight(1f)) { swFuncLoading("Loading profile") }
            } else if (detail != null) {
                val card = detail.swVarCard
                Box(Modifier.weight(1f)) {
                    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
                        swFuncCoverBanner(card.swVarCovers.ifEmpty { listOf(card.swVarCover) }.filter { it.isNotBlank() }) { index ->
                            state = state.copy(swVarPreview = index)
                        }
                        swFuncDetailBody(detail, from != SwOpenFrom.SwSelf)
                        Spacer(Modifier.height(96.dp))
                    }
                    swFuncDetailActions(
                        from = from,
                        free = state.swVarProfile.swVarFreeFlash,
                        onPass = { state = state.copy(swVarNotice = "Passing…") },
                        onLike = { state = state.copy(swVarNotice = "Liking…") },
                        onFlash = {
                            val used = state.swVarProfile.swVarUsedFlash
                            val count = state.swVarProfile.swVarFlashCount
                            val first = from != SwOpenFrom.SwVisitor && !used && count > 0
                            state = if (first) state.copy(swVarConnecting = true) else state.copy(swVarFlash = true)
                        },
                        modifier = Modifier.align(Alignment.BottomEnd).padding(16.dp),
                    )
                }
            }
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
private fun swFuncCoverBanner(covers: List<String>, onOpen: (Int) -> Unit) {
    if (covers.isEmpty()) {
        Box(Modifier.fillMaxWidth().aspectRatio(375f / 475f).background(SwFitTokens.swVarHeader))
        return
    }
    val pager = rememberPagerState { covers.size }
    val scope = rememberCoroutineScope()
    Box(Modifier.fillMaxWidth().aspectRatio(375f / 475f)) {
        HorizontalPager(state = pager, modifier = Modifier.fillMaxSize()) { page ->
            AsyncImage(
                model = covers[page],
                contentDescription = "Cover",
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize().clickable { onOpen(page) },
            )
        }
        Column(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (covers.size > 1) {
                SwFitTokens.swFuncText(
                    "${pager.currentPage + 1}/${covers.size}",
                    TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 16.sp),
                )
            }
            val thumbs = rememberScrollState()
            val density = LocalDensity.current
            LaunchedEffect(pager.currentPage) {
                val step = with(density) { 62.dp.toPx() }
                thumbs.animateScrollTo((pager.currentPage * step).toInt())
            }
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
                        modifier = Modifier
                            .size(56.dp)
                            .clip(RoundedCornerShape(8.dp))
                            .border(2.dp, if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarLine, RoundedCornerShape(8.dp))
                            .clickable { scope.launch { pager.animateScrollToPage(index) } },
                    )
                }
            }
        }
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
        Modifier
            .fillMaxWidth()
            .padding(top = 12.dp)
            .clip(RoundedCornerShape(topStart = 20.dp, topEnd = 20.dp))
            .background(SwFitTokens.swVarSurface)
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            SwFitTokens.swFuncTitle(
                listOfNotNull(card.swVarNickname, card.swVarAge.takeIf { it > 0 }?.toString()).joinToString("·"),
                26,
            )
            val mark = when (card.swVarSex) {
                SwGenderType.MALE -> "♂"
                SwGenderType.FEMALE -> "♀"
                else -> ""
            }
            if (mark.isNotEmpty()) {
                Spacer(Modifier.width(8.dp))
                SwFitTokens.swFuncText(mark, TextStyle(color = SwFitTokens.swVarPink, fontSize = 18.sp))
            }
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            swFuncChip(if (card.swVarVip) "SVIP" else "SVIP", card.swVarVip)
            if (showPresence) swFuncChip(if (card.swVarOnline) "Online" else "Active", card.swVarOnline)
            if (detail.swVarCity.isNotBlank()) swFuncChip(detail.swVarCity, true)
        }
        if (detail.swVarAimLines.isNotEmpty()) {
            swFuncSection("Now I Want")
            detail.swVarAimLines.forEach { line ->
                SwFitTokens.swFuncText(line, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 15.sp))
            }
        }
        if (detail.swVarSign.isNotBlank()) {
            swFuncSection("About Me")
            SwFitTokens.swFuncText(detail.swVarSign, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 15.sp))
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
        TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 18.sp),
    )
}

@Composable
private fun swFuncChip(label: String, lit: Boolean) {
    Box(
        Modifier
            .clip(RoundedCornerShape(24.dp))
            .background(if (lit) SwFitTokens.swVarPink else SwFitTokens.swVarCard)
            .padding(horizontal = 10.dp, vertical = 6.dp),
    ) {
        SwFitTokens.swFuncText(label, TextStyle(color = SwFitTokens.swVarInk, fontSize = 12.sp))
    }
}

@Composable
private fun swFuncTurnOn(item: SwTurnOn) {
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(SwFitTokens.swVarCard)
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
        SwFitTokens.swFuncText(item.swVarName, TextStyle(color = SwFitTokens.swVarInk, fontSize = 14.sp, fontWeight = FontWeight.SemiBold))
        if (item.swVarDesc.isNotBlank()) {
            SwFitTokens.swFuncText(item.swVarDesc, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 11.sp))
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
    Column(modifier, verticalArrangement = Arrangement.spacedBy(8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        if (showJudge) {
            swFuncRoundAction("♥", onLike)
            swFuncRoundAction("✕", onPass)
        }
        Box(contentAlignment = Alignment.BottomCenter) {
            swFuncRoundAction("⚡", onFlash)
            if (free > 0) {
                Box(
                    Modifier
                        .clip(RoundedCornerShape(10.dp))
                        .background(SwFitTokens.swVarPink)
                        .border(1.dp, SwFitTokens.swVarInk, RoundedCornerShape(10.dp))
                        .padding(horizontal = 6.dp, vertical = 2.dp),
                ) {
                    SwFitTokens.swFuncText("Free x$free", TextStyle(color = SwFitTokens.swVarInk, fontSize = 10.sp, fontWeight = FontWeight.Bold))
                }
            }
        }
    }
}

@Composable
private fun swFuncRoundAction(label: String, onClick: () -> Unit) {
    Box(
        Modifier
            .size(48.dp)
            .clip(CircleShape)
            .background(SwFitTokens.swVarGradient)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        SwFitTokens.swFuncText(label, TextStyle(color = SwFitTokens.swVarInk, fontSize = 18.sp))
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
