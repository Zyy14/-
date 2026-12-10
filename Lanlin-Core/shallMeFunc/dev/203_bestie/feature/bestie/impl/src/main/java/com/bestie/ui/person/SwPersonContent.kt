package com.bestie.ui.person

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import com.bestie.domain.social.SwActionResult
import com.bestie.domain.social.SwChatUseCase
import com.bestie.domain.social.SwOpenFrom
import com.bestie.domain.social.SwPersonCard
import com.bestie.domain.social.SwPersonDetail
import com.bestie.domain.social.SwProfileSnapshot
import com.bestie.domain.social.SwProfileUseCase
import com.bestie.domain.social.SwTurnOn
import com.bestie.net.SwNetCode
import com.bestie.net.ext.SwRechargeType
import com.bestie.ui.chrome.swFuncCropImage
import com.bestie.ui.chrome.swFuncGhostButton
import com.bestie.ui.chrome.swFuncLabel
import com.bestie.ui.chrome.swFuncPagedBody
import com.bestie.ui.chrome.swFuncPrimaryButton
import com.bestie.ui.model.SwUiModel
import com.bestie.ui.model.swFuncIntent
import com.bestie.ui.token.SwTokens
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class SwPersonState(
    val swVarDetail: SwPersonDetail,
    val swVarShowLike: Boolean,
    val swVarShowPass: Boolean,
    val swVarShowFlash: Boolean,
    val swVarPreview: Int?,
    val swVarNotice: String,
    val swVarShowPresence: Boolean = true,
    var swVarOnBack: () -> Unit = {},
    var swVarOnLike: () -> Unit = {},
    var swVarOnPass: () -> Unit = {},
    var swVarOnFlash: () -> Unit = {},
    var swVarOnPreview: (Int?) -> Unit = {},
    var swVarOnDismiss: () -> Unit = {},
)

class SwPersonPresenter(
    private val chat: SwChatUseCase,
    private val profile: SwProfileUseCase,
    private val userId: String,
    private val from: String,
    private val onBack: () -> Unit,
    private val onOpenThread: (String, String, String, String) -> Unit,
    private val onPay: (String, String) -> Unit,
    private val onConnect: (SwPersonCard, SwProfileSnapshot, String) -> Unit,
    private val onFlashScreen: (SwPersonCard, SwProfileSnapshot, String) -> Unit,
) {
    @Composable
    fun swFuncPresent(): SwUiModel<SwPersonState> {
        var swVarDetail by remember { mutableStateOf<SwPersonDetail?>(null) }
        var swVarError by remember { mutableStateOf<String?>(null) }
        var swVarPreview by remember { mutableStateOf<Int?>(null) }
        var swVarNotice by remember { mutableStateOf("") }
        var swVarAttempt by remember { mutableIntStateOf(0) }
        val swVarScope = rememberCoroutineScope()
        LaunchedEffect(userId, swVarAttempt) {
            swVarError = null
            swVarDetail = chat.swFuncDetail(userId)
            if (swVarDetail == null) swVarError = "Profile unavailable"
        }
        val loaded = swVarDetail
        if (loaded == null && swVarError == null) return SwUiModel.SwLoading
        if (loaded == null) return SwUiModel.SwError(swVarError ?: "Profile unavailable") { swVarAttempt++ }
        val card = loaded.swVarCard
        fun swFuncPay(result: SwActionResult.SwNeedPay) {
            swVarScope.launch {
                val vip = runCatching { profile.swFuncLoad().swVarVip }.getOrDefault(false)
                val kind = when {
                    !vip -> SwRechargeType.VIP
                    result.swVarCode == SwNetCode.FLASHCHAT_LIMIT -> SwRechargeType.FLC
                    result.swVarCode == SwNetCode.WLM_LIMIT -> SwRechargeType.WLM
                    else -> SwRechargeType.VIP
                }
                val scenario = when (result.swVarCode) {
                    SwNetCode.FLASHCHAT_LIMIT -> "fc_limit"
                    SwNetCode.INSUFFICIENT_BALANCE -> "swipe_limit_right_10"
                    else -> "wlm_vip_model"
                }
                onPay(kind, scenario)
            }
        }
        fun swFuncAfter(result: SwActionResult) {
            when (result) {
                is SwActionResult.SwMatched -> if (result.swVarRelationId.isNotBlank()) {
                    onOpenThread(card.swVarUserId, result.swVarRelationId, card.swVarNickname, card.swVarCover)
                } else swVarNotice = "It's a match"
                is SwActionResult.SwNeedPay -> swFuncPay(result)
                is SwActionResult.SwFailed -> swVarNotice = result.swVarMessage
                SwActionResult.SwOk -> swVarNotice = "Saved"
            }
        }
        val source = when (from) {
            SwOpenFrom.Visitor.name -> "HomeCard"
            SwOpenFrom.Likes.name -> "ILike"
            else -> "Home"
        }
        val leave = onBack
        return SwUiModel.SwReady(
            SwPersonState(
                swVarDetail = loaded,
                swVarShowLike = from == SwOpenFrom.Home.name,
                swVarShowPass = from == SwOpenFrom.Home.name,
                swVarShowFlash = from == SwOpenFrom.Home.name || from == SwOpenFrom.Visitor.name || from == SwOpenFrom.Likes.name,
                swVarPreview = swVarPreview,
                swVarNotice = swVarNotice,
                swVarShowPresence = from != SwOpenFrom.Self.name,
            ).swFuncIntent {
                this.swVarOnBack = leave
                swVarOnLike = { swVarScope.launch { swFuncAfter(chat.swFuncLike(card)) } }
                swVarOnPass = { swVarScope.launch { swFuncAfter(chat.swFuncPass(card.swVarUserId)) } }
                swVarOnFlash = {
                    swVarScope.launch {
                        val me = runCatching { profile.swFuncLoad() }.getOrDefault(SwProfileSnapshot())
                        val first = from != SwOpenFrom.Visitor.name && !me.swVarUsedFlash && me.swVarFreeFlash > 0
                        if (first) onConnect(card, me, source) else onFlashScreen(card, me, source)
                    }
                }
                swVarOnPreview = { swVarPreview = it }
                swVarOnDismiss = { swVarNotice = "" }
            },
        )
    }
}

@Composable
fun swFuncPersonContent(model: SwUiModel<SwPersonState>, onBack: () -> Unit, modifier: Modifier = Modifier) {
    val title = (model as? SwUiModel.SwReady)?.swVarState?.swVarDetail?.swVarCard?.swVarNickname?.ifBlank { null } ?: "Profile"
    Box(modifier) {
        swFuncPagedBody(title, onBack, model) { state -> swFuncPersonBody(state) }
        val ready = (model as? SwUiModel.SwReady)?.swVarState
        val page = ready?.swVarPreview
        val covers = ready?.let { swFuncPhotoUrls(it.swVarDetail.swVarCard) }.orEmpty()
        if (page != null && covers.isNotEmpty()) {
            swFuncPhotoPreview(covers, page, ready.swVarDetail.swVarCard.swVarNickname) { ready.swVarOnPreview(null) }
        }
    }
}

@Composable
private fun swFuncPersonBody(state: SwPersonState) {
    val card = state.swVarDetail.swVarCard
    val covers = swFuncPhotoUrls(card)
    Box(Modifier.fillMaxSize()) {
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
            swFuncPhotoCarousel(covers, card.swVarNickname) { state.swVarOnPreview(it) }
            Column(
                Modifier.padding(SwTokens.spaceL),
                verticalArrangement = Arrangement.spacedBy(SwTokens.spaceL),
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(SwTokens.spaceXs)) {
                    swFuncLabel(card.swVarNickname.ifBlank { "Profile" }, SwTokens.titleHero)
                    val meta = listOfNotNull(
                        state.swVarDetail.swVarProfession.ifBlank { null },
                        state.swVarDetail.swVarCity.ifBlank { null },
                        card.swVarAge.takeIf { it > 0 }?.toString(),
                        card.swVarDistance.ifBlank { null },
                    ).distinct().joinToString(" · ")
                    if (meta.isNotBlank()) swFuncLabel(meta, SwTokens.bodyMedium.copy(color = SwTokens.pinkLight))
                }
                val quote = state.swVarDetail.swVarSign.ifBlank { card.swVarAim }
                if (quote.isNotBlank()) {
                    Box(
                        Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(SwTokens.radiusM))
                            .background(SwTokens.pinkGlow.copy(alpha = 0.12f))
                            .padding(SwTokens.spaceM),
                    ) {
                        swFuncLabel(quote, SwTokens.bodyLarge.copy(color = SwTokens.white))
                    }
                }
                if (state.swVarDetail.swVarAimLines.isNotEmpty()) {
                    swFuncSection("Now I Want") {
                        state.swVarDetail.swVarAimLines.forEach { line -> swFuncLabel(line, SwTokens.bodyMedium) }
                    }
                }
                val basics = listOf(state.swVarDetail.swVarHeight, state.swVarDetail.swVarWeight).filter { it.isNotBlank() }
                if (basics.isNotEmpty()) {
                    swFuncSection("Basic information") {
                        swFuncTopicRow(basics)
                    }
                }
                if (state.swVarDetail.swVarTurnOnItems.isNotEmpty()) {
                    swFuncSection("Turn ons") {
                        state.swVarDetail.swVarTurnOnItems.chunked(2).forEach { row ->
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(SwTokens.spaceS)) {
                                row.forEach { item ->
                                    Box(Modifier.weight(1f)) { swFuncTurnOnCard(item) }
                                }
                                if (row.size == 1) Box(Modifier.weight(1f))
                            }
                        }
                    }
                }
                val topics = buildList {
                    if (card.swVarVip) add("Premium")
                    if (card.swVarSex.isNotBlank()) add(card.swVarSex)
                    if (state.swVarShowPresence) add(if (card.swVarOnline) "Online" else "Active")
                    addAll(card.swVarTags.filter { it.isNotBlank() })
                }.distinct()
                if (topics.isNotEmpty()) {
                    swFuncSection("Expertise") { swFuncTopicRow(topics) }
                }
                if (state.swVarShowLike || state.swVarShowPass || state.swVarShowFlash) {
                    Column(verticalArrangement = Arrangement.spacedBy(SwTokens.spaceS)) {
                        if (state.swVarShowPass) swFuncGhostButton("Pass", state.swVarOnPass)
                        if (state.swVarShowLike) swFuncPrimaryButton("Like", state.swVarOnLike)
                        if (state.swVarShowFlash) swFuncPrimaryButton("Flash Chat", state.swVarOnFlash)
                    }
                }
                if (state.swVarNotice.isNotEmpty()) {
                    Box(Modifier.clickable(onClick = state.swVarOnDismiss)) {
                        swFuncLabel(state.swVarNotice, SwTokens.bodyMedium.copy(color = SwTokens.white))
                    }
                }
            }
        }
    }
}

private fun swFuncPhotoUrls(card: SwPersonCard): List<String> =
    card.swVarCovers.filter { it.isNotBlank() }.ifEmpty {
        listOf(card.swVarCover, card.swVarAvatar).filter { it.isNotBlank() }.distinct()
    }

@Composable
private fun swFuncPhotoCarousel(covers: List<String>, name: String, onOpen: (Int) -> Unit) {
    val swVarPager = rememberPagerState { covers.size.coerceAtLeast(1) }
    if (covers.isEmpty()) {
        Box(
            Modifier.fillMaxWidth().aspectRatio(SwTokens.bannerRatio).background(SwTokens.ivory),
            contentAlignment = Alignment.Center,
        ) {
            swFuncLabel(name.trim().firstOrNull()?.uppercase() ?: "?", SwTokens.titleHero)
        }
        return
    }
    if (covers.size > 1) {
        LaunchedEffect(covers.size) {
            while (true) {
                delay(3200)
                if (!swVarPager.isScrollInProgress) {
                    swVarPager.animateScrollToPage((swVarPager.currentPage + 1) % covers.size)
                }
            }
        }
    }
    Box(Modifier.fillMaxWidth().aspectRatio(SwTokens.bannerRatio)) {
        HorizontalPager(state = swVarPager, modifier = Modifier.fillMaxSize()) { index ->
            Box(Modifier.fillMaxSize().clickable { onOpen(index) }) {
                swFuncCropImage(covers[index], name, Modifier.fillMaxSize())
            }
        }
        if (covers.size > 1) {
            Box(Modifier.align(Alignment.BottomCenter).padding(SwTokens.spaceM)) {
                swFuncPagerDots(swVarPager.currentPage, covers.size)
            }
        }
    }
}

@Composable
private fun swFuncPagerDots(index: Int, count: Int) {
    Row(horizontalArrangement = Arrangement.spacedBy(SwTokens.spaceXs)) {
        repeat(count) { item ->
            val active = item == index
            Box(
                Modifier
                    .width(if (active) SwTokens.spaceM else SwTokens.spaceXs)
                    .height(SwTokens.spaceXs)
                    .clip(RoundedCornerShape(SwTokens.radiusS))
                    .background(if (active) SwTokens.white else SwTokens.white.copy(alpha = 0.45f)),
            )
        }
    }
}

@Composable
private fun swFuncPhotoPreview(covers: List<String>, start: Int, name: String, onClose: () -> Unit) {
    val swVarPager = rememberPagerState(initialPage = start.coerceIn(0, covers.lastIndex)) { covers.size }
    Box(Modifier.fillMaxSize().background(SwTokens.black).clickable(onClick = onClose)) {
        HorizontalPager(state = swVarPager, modifier = Modifier.fillMaxSize()) { index ->
            swFuncCropImage(covers[index], name, Modifier.fillMaxSize())
        }
        Box(Modifier.align(Alignment.TopEnd).padding(SwTokens.spaceM).clickable(onClick = onClose)) {
            swFuncLabel("Close", SwTokens.bodyMedium.copy(color = SwTokens.white))
        }
        if (covers.size > 1) {
            Box(Modifier.align(Alignment.BottomCenter).padding(SwTokens.spaceL)) {
                swFuncLabel("${swVarPager.currentPage + 1}/${covers.size}", SwTokens.bodyMedium.copy(color = SwTokens.white))
            }
        }
    }
}

@Composable
private fun swFuncSection(title: String, content: @Composable () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(SwTokens.spaceS)) {
        swFuncLabel(title, SwTokens.titleMedium.copy(fontWeight = androidx.compose.ui.text.font.FontWeight.W700))
        content()
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun swFuncTopicRow(labels: List<String>) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(SwTokens.spaceS), verticalArrangement = Arrangement.spacedBy(SwTokens.spaceS)) {
        labels.forEach { label ->
            Box(
                Modifier
                    .clip(RoundedCornerShape(SwTokens.radiusPill))
                    .background(SwTokens.pinkGlow.copy(alpha = 0.16f))
                    .padding(horizontal = SwTokens.spaceM, vertical = SwTokens.spaceS),
            ) {
                swFuncLabel(label, SwTokens.caption.copy(color = SwTokens.pinkLight))
            }
        }
    }
}

@Composable
private fun swFuncTurnOnCard(item: SwTurnOn) {
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(SwTokens.radiusChip))
            .background(SwTokens.cream),
    ) {
        if (item.swVarIcon.isNotBlank()) {
            swFuncCropImage(item.swVarIcon, item.swVarName, Modifier.fillMaxWidth().aspectRatio(1.6f))
        }
        Column(Modifier.padding(SwTokens.spaceS)) {
            swFuncLabel(item.swVarName, SwTokens.bodyMedium.copy(color = SwTokens.white))
            if (item.swVarDesc.isNotBlank()) swFuncLabel(item.swVarDesc, SwTokens.caption)
        }
    }
}

private class SwPersonPreviewProvider : PreviewParameterProvider<SwUiModel<SwPersonState>> {
    override val values = sequenceOf(
        SwUiModel.SwLoading,
        SwUiModel.SwReady(
            SwPersonState(
                SwPersonDetail(SwPersonCard("1", "Mira", "", "", 26, "Friends", listOf("Music"), true, "2 km"), "Hello", "Los Angeles", "Designer"),
                true, true, true, null, "",
            ),
        ),
    )
}

@Preview
@Composable
private fun swFuncPersonPreview(@PreviewParameter(SwPersonPreviewProvider::class) model: SwUiModel<SwPersonState>) {
    swFuncPersonContent(model, onBack = {})
}
