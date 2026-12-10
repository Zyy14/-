package com.whispr.ui.detail

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.material.icons.outlined.FitnessCenter
import androidx.compose.material.icons.outlined.Straighten
import androidx.compose.material.icons.outlined.Work
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import androidx.compose.ui.unit.dp
import com.whispr.domain.social.SwActionResult
import com.whispr.domain.social.SwChatUseCase
import com.whispr.domain.social.SwOpenFrom
import com.whispr.domain.social.SwPersonCard
import com.whispr.domain.social.SwPersonDetail
import com.whispr.domain.social.SwProfileSnapshot
import com.whispr.domain.social.SwProfileUseCase
import com.whispr.domain.social.SwReportReason
import com.whispr.ui.chrome.CropImage
import com.whispr.ui.chrome.PrimaryButton
import com.whispr.ui.chrome.ReportSheet
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.StatusBlock
import com.whispr.ui.chrome.SubpageHeader
import com.whispr.ui.chrome.TokenText
import com.whispr.ui.chrome.TrackLoading
import com.whispr.ui.token.LocalTokens
import com.whispr.ui.token.SwTokens
import com.whispr.ui.token.moodChipColor
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import com.whispr.domain.social.SwTurnOn

data class SwDetailState(
    val detail: SwPersonDetail,
    val from: SwOpenFrom,
    val vip: Boolean,
    val matched: Boolean = false,
    val notice: String = "",
    val reporting: Boolean = false,
    val reasons: List<SwReportReason> = emptyList(),
    val picked: String = "",
    val note: String = "",
)

sealed interface SwDetailUiModel {
    data object SwLoading : SwDetailUiModel
    data class SwReady(val state: SwDetailState) : SwDetailUiModel
    data class SwError(val message: String) : SwDetailUiModel
}

class SwDetailPresenter(
    private val userId: String,
    private val from: SwOpenFrom,
    private val chat: SwChatUseCase,
    private val profile: SwProfileUseCase,
    private val onConnect: (SwPersonCard, SwProfileSnapshot, String) -> Unit,
    private val onFlashPage: (SwPersonCard, SwProfileSnapshot, String) -> Unit,
    private val onHomeSwipe: (SwPersonCard, Boolean) -> Unit,
    private val onBack: () -> Unit,
) {
    var uiModel by mutableStateOf<SwDetailUiModel>(SwDetailUiModel.SwLoading)
        private set
    private var started = false
    private var leaving = false
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    fun start() {
        if (started) return
        started = true
        scope.launch { load() }
    }

    fun intent(block: SwDetailIntent.() -> Unit) {
        SwDetailIntent(
            onRetry = { scope.launch { load() } },
            onBack = onBack,
            onLike = { leave(true) },
            onPass = { leave(false) },
            onFlash = { scope.launch { openFlash() } },
            onReport = { scope.launch { openReport() } },
            onCloseReport = { updateReport(false) },
            onPickReason = { type -> updateReady { it.copy(picked = type) } },
            onNote = { text -> updateReady { it.copy(note = text) } },
            onSubmitReport = { scope.launch { submitReport() } },
        ).block()
    }

    private suspend fun load() {
        uiModel = SwDetailUiModel.SwLoading
        uiModel = try {
            val detail = chat.swFuncDetail(userId) ?: throw IllegalStateException("Profile unavailable")
            val mine = runCatching { profile.swFuncLoad() }.getOrNull()
            val matched = runCatching { chat.swFuncIsMatched(userId) }.getOrDefault(false)
            SwDetailUiModel.SwReady(SwDetailState(detail, from, mine?.swVarVip == true, matched = matched))
        } catch (error: Exception) {
            SwDetailUiModel.SwError(error.message ?: "Couldn't load profile")
        }
    }

    private suspend fun openFlash() {
        val ready = uiModel as? SwDetailUiModel.SwReady ?: return
        val me = runCatching { profile.swFuncLoad() }.getOrDefault(SwProfileSnapshot())
        val source = when (from) {
            SwOpenFrom.Visitor -> "HomeCard"
            SwOpenFrom.Likes -> "ILike"
            else -> "Home"
        }
        val intro = from != SwOpenFrom.Visitor && !me.swVarUsedFlash && me.swVarFreeFlash > 0
        val card = ready.state.detail.swVarCard
        if (intro) onConnect(card, me, source) else onFlashPage(card, me, source)
    }

    private fun leave(like: Boolean) {
        if (leaving) return
        val ready = uiModel as? SwDetailUiModel.SwReady ?: return
        leaving = true
        val card = ready.state.detail.swVarCard
        val person = if (card.swVarUserId.isBlank()) card.copy(swVarUserId = userId) else card
        onHomeSwipe(person, like)
        onBack()
    }

    private suspend fun openReport() {
        val ready = uiModel as? SwDetailUiModel.SwReady ?: return
        if (from == SwOpenFrom.Self) return
        val reasons = ready.state.reasons.ifEmpty { chat.swFuncReportReasons() }
        uiModel = ready.copy(state = ready.state.copy(reporting = true, reasons = reasons))
    }

    private fun updateReport(open: Boolean) {
        updateReady { it.copy(reporting = open) }
    }

    private fun updateReady(block: (SwDetailState) -> SwDetailState) {
        val ready = uiModel as? SwDetailUiModel.SwReady ?: return
        uiModel = ready.copy(state = block(ready.state))
    }

    private suspend fun submitReport() {
        val ready = uiModel as? SwDetailUiModel.SwReady ?: return
        val type = ready.state.picked
        if (type.isBlank()) return
        val result = chat.swFuncReport(ready.state.detail.swVarCard.swVarUserId, listOf(type), ready.state.note.trim())
        val notice = if (result is SwActionResult.SwFailed) result.swVarMessage else "Report sent"
        uiModel = ready.copy(state = ready.state.copy(reporting = false, picked = "", note = "", notice = notice))
    }
}

class SwDetailIntent(
    val onRetry: () -> Unit,
    val onBack: () -> Unit,
    val onLike: () -> Unit,
    val onPass: () -> Unit,
    val onFlash: () -> Unit,
    val onReport: () -> Unit,
    val onCloseReport: () -> Unit,
    val onPickReason: (String) -> Unit,
    val onNote: (String) -> Unit,
    val onSubmitReport: () -> Unit,
)

@Composable
fun DetailContent(model: SwDetailUiModel, intent: (SwDetailIntent.() -> Unit) -> Unit) {
    val tokens = LocalTokens.current
    ScreenBackground {
        when (model) {
            SwDetailUiModel.SwLoading -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { TrackLoading() }
            is SwDetailUiModel.SwError -> Column {
                SubpageHeader("Profile", onBack = { intent { onBack() } })
                StatusBlock(Icons.Outlined.ErrorOutline, "Something went wrong", model.message, "Retry") { intent { onRetry() } }
            }
            is SwDetailUiModel.SwReady -> PersonPage(model.state, tokens, intent)
        }
    }
}

@Composable
private fun PersonPage(state: SwDetailState, tokens: SwTokens, intent: (SwDetailIntent.() -> Unit) -> Unit) {
    val detail = state.detail
    val card = detail.swVarCard
    val covers = card.swVarCovers.ifEmpty { listOf(card.swVarCover.ifBlank { card.swVarAvatar }) }.filter { it.isNotBlank() }
    val scope = rememberCoroutineScope()
    Box(Modifier.fillMaxSize()) {
        Column(Modifier.fillMaxSize()) {
            SubpageHeader(card.swVarNickname.ifBlank { "Profile" }, { intent { onBack() } }) {
                if (state.from != SwOpenFrom.Self) {
                    Box(
                        Modifier
                            .padding(end = tokens.spaceSmall)
                            .size(40.dp)
                            .clip(CircleShape)
                            .background(tokens.cardBase)
                            .clickable { intent { onReport() } },
                        contentAlignment = Alignment.Center,
                    ) {
                        Image(Icons.Outlined.MoreVert, contentDescription = "Report", modifier = Modifier.size(20.dp), colorFilter = ColorFilter.tint(tokens.textAccent))
                    }
                }
            }
            Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(tokens.spaceMedium), verticalArrangement = Arrangement.spacedBy(tokens.spaceMedium)) {
                if (covers.isNotEmpty()) {
                    val pager = rememberPagerState { covers.size }
                    Box(Modifier.fillMaxWidth().height(tokens.cardImageHeight + tokens.spaceXXLarge).clip(RoundedCornerShape(tokens.radiusLarge))) {
                        HorizontalPager(pager, Modifier.fillMaxSize()) { page ->
                            CropImage(covers[page], Modifier.fillMaxSize(), card.swVarNickname)
                        }
                        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Black.copy(alpha = 0.1f), tokens.backgroundStart.copy(alpha = 0.2f), tokens.backgroundStart.copy(alpha = 0.82f)))))
                        Column(Modifier.align(Alignment.BottomStart).padding(tokens.spaceLarge)) {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(tokens.spaceSmall)) {
                                TokenText(card.swVarNickname, tokens.characterName, maxLines = 1)
                                if (card.swVarOnline) {
                                    Box(Modifier.size(tokens.spaceSmall).clip(CircleShape).background(tokens.moodCalm))
                                }
                                if (card.swVarVip) {
                                    Box(Modifier.clip(RoundedCornerShape(tokens.radiusCircle)).background(tokens.moodWarm.copy(alpha = 0.2f)).padding(horizontal = tokens.spaceSmall, vertical = tokens.spaceTiny)) {
                                        TokenText("Premium", tokens.moodTag.copy(color = tokens.moodWarm))
                                    }
                                }
                            }
                            val meta = listOfNotNull(
                                card.swVarAge.takeIf { it > 0 }?.toString(),
                                detail.swVarCity.ifBlank { null },
                                card.swVarDistance.ifBlank { null },
                            ).joinToString(" · ")
                            if (meta.isNotBlank()) {
                                Box(Modifier.padding(top = tokens.spaceTiny)) { TokenText(meta, tokens.cardSubtitle, maxLines = 2) }
                            }
                            if (card.swVarTags.isNotEmpty()) {
                                Row(Modifier.padding(top = tokens.spaceSmall), horizontalArrangement = Arrangement.spacedBy(tokens.spaceSmall)) {
                                    card.swVarTags.take(4).forEachIndexed { index, tag ->
                                        val color = moodChipColor(tokens, "${card.swVarUserId}:$index:$tag")
                                        Box(Modifier.clip(RoundedCornerShape(tokens.radiusCircle)).background(color.copy(alpha = 0.2f)).border(1.dp, color.copy(alpha = 0.5f), RoundedCornerShape(tokens.radiusCircle)).padding(horizontal = tokens.spaceSmall, vertical = tokens.spaceTiny)) {
                                            TokenText(tag, tokens.moodTag.copy(color = color), maxLines = 1)
                                        }
                                    }
                                }
                            }
                        }
                    }
                    if (covers.size > 1) {
                        Row(horizontalArrangement = Arrangement.spacedBy(tokens.spaceSmall)) {
                            covers.forEachIndexed { index, cover ->
                                val selected = pager.currentPage == index
                                Box(
                                    Modifier
                                        .size(tokens.avatarLarge)
                                        .clip(RoundedCornerShape(tokens.radiusSmall))
                                        .border(if (selected) 2.dp else 0.dp, if (selected) tokens.textAccent else Color.Transparent, RoundedCornerShape(tokens.radiusSmall))
                                        .clickable { scope.launch { pager.animateScrollToPage(index) } },
                                ) {
                                    CropImage(cover, Modifier.fillMaxSize(), card.swVarNickname)
                                }
                            }
                        }
                    }
                }
                val about = buildList {
                    if (detail.swVarSign.isNotBlank()) add(detail.swVarSign)
                    addAll(detail.swVarAimLines)
                    if (isEmpty() && card.swVarAim.isNotBlank()) add(card.swVarAim)
                }
                if (about.isNotEmpty()) {
                    InfoCard("About", tokens) {
                        about.forEach { line -> TokenText(line, tokens.cardSubtitle) }
                    }
                }
                val facts = listOfNotNull(
                    detail.swVarProfession.ifBlank { null }?.let { Triple(Icons.Outlined.Work, "Work", it) },
                    detail.swVarHeight.ifBlank { null }?.let { Triple(Icons.Outlined.Straighten, "Height", it) },
                    detail.swVarWeight.ifBlank { null }?.let { Triple(Icons.Outlined.FitnessCenter, "Weight", it) },
                )
                if (facts.isNotEmpty()) {
                    InfoCard("Details", tokens) {
                        facts.forEach { (icon, label, value) -> FactRow(icon, label, value, tokens) }
                    }
                }
                if (detail.swVarTurnOnItems.isNotEmpty()) {
                    InfoCard("Turn ons", tokens) {
                        detail.swVarTurnOnItems.forEach { item -> TurnOnRow(item, card.swVarNickname, tokens) }
                    }
                }
            }
            if (state.notice.isNotBlank()) {
                Box(Modifier.padding(horizontal = tokens.spaceMedium)) {
                    TokenText(state.notice, tokens.cardSubtitle.copy(color = tokens.moodWarm))
                }
            }
            Actions(state.from, state.matched, tokens, intent)
        }
        if (state.reporting) {
            ReportSheet(state.reasons, state.picked, state.note, { intent { onPickReason(it) } }, { intent { onNote(it) } }, { intent { onCloseReport() } }, { intent { onSubmitReport() } })
        }
    }
}

@Composable
private fun InfoCard(title: String, tokens: SwTokens, content: @Composable () -> Unit) {
    Column(Modifier.fillMaxWidth()) {
        Box(Modifier.padding(start = tokens.spaceSmall, bottom = tokens.spaceSmall)) {
            TokenText(title, tokens.listDescription.copy(color = tokens.textMuted))
        }
        Column(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(tokens.radiusMedium)).background(tokens.cardBase.copy(alpha = 0.5f)).padding(tokens.spaceMedium),
            verticalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
        ) { content() }
    }
}

@Composable
private fun FactRow(icon: ImageVector, label: String, value: String, tokens: SwTokens) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(tokens.iconButton).clip(CircleShape).background(tokens.textAccent.copy(alpha = 0.16f)), contentAlignment = Alignment.Center) {
            Image(icon, contentDescription = null, modifier = Modifier.size(tokens.spaceLarge), colorFilter = ColorFilter.tint(tokens.textAccent))
        }
        Column(Modifier.padding(start = tokens.spaceMedium)) {
            TokenText(label, tokens.listDescription)
            TokenText(value, tokens.listTitle, maxLines = 2)
        }
    }
}

@Composable
private fun TurnOnRow(item: SwTurnOn, fallback: String, tokens: SwTokens) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        if (item.swVarIcon.isNotBlank()) {
            CropImage(item.swVarIcon, Modifier.size(tokens.avatarMedium).clip(CircleShape), item.swVarName)
        } else {
            Box(Modifier.size(tokens.avatarMedium).clip(CircleShape).background(tokens.moodNight.copy(alpha = 0.35f)), contentAlignment = Alignment.Center) {
                TokenText(item.swVarName.take(1).uppercase(), tokens.listTitle)
            }
        }
        Column(Modifier.padding(start = tokens.spaceMedium).weight(1f)) {
            TokenText(item.swVarName.ifBlank { fallback }, tokens.listTitle, maxLines = 1)
            if (item.swVarDesc.isNotBlank()) TokenText(item.swVarDesc, tokens.cardSubtitle, maxLines = 2)
        }
    }
}

@Composable
private fun Actions(from: SwOpenFrom, matched: Boolean, tokens: SwTokens, intent: (SwDetailIntent.() -> Unit) -> Unit) {
    val like = from == SwOpenFrom.Home
    val flash = !matched && (from == SwOpenFrom.Home || from == SwOpenFrom.Visitor || from == SwOpenFrom.Likes)
    if (!like && !flash) return
    Row(Modifier.fillMaxWidth().padding(tokens.spaceMedium), horizontalArrangement = Arrangement.spacedBy(tokens.spaceSmall)) {
        if (like) {
            Box(Modifier.weight(1f)) { PrimaryButton("Pass") { intent { onPass() } } }
            Box(Modifier.weight(1f)) { PrimaryButton("Like") { intent { onLike() } } }
        }
        if (flash) {
            Box(Modifier.weight(1f)) { PrimaryButton("Flash Chat") { intent { onFlash() } } }
        }
    }
}

private class SwDetailPreviewProvider : PreviewParameterProvider<SwDetailUiModel> {
    override val values = sequenceOf(SwDetailUiModel.SwError("Profile unavailable"), SwDetailUiModel.SwLoading)
}

@Preview
@Composable
private fun DetailPreview(@PreviewParameter(SwDetailPreviewProvider::class) model: SwDetailUiModel) {
    androidx.compose.runtime.CompositionLocalProvider(LocalTokens provides SwTokens.whispr()) {
        DetailContent(model) {}
    }
}
