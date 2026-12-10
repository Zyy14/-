package com.whispr.ui.flash

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Close
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.whispr.api.SwDestination
import com.whispr.domain.social.SwActionResult
import com.whispr.domain.social.SwChatUseCase
import com.whispr.domain.social.SwPersonCard
import com.whispr.domain.social.SwProfileSnapshot
import com.whispr.domain.social.SwProfileUseCase
import com.whispr.net.SwNetCode
import com.whispr.ui.chrome.CropImage
import com.whispr.ui.chrome.PrimaryButton
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.TokenText
import com.whispr.ui.pay.payKind
import com.whispr.ui.token.LocalTokens
import com.whispr.ui.token.SwTokens
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

private val greetings = listOf(
    "You look amazing in your profile picture.",
    "Hey~ How’s it going?",
    "You are gorgeous！",
    "Hello stranger！",
    "Hey! What brings you here?",
    "Hey! Funny Meeting you here.",
    "Good to see you!",
    "Howdy!",
    "Heyyy!",
    "Whassup?",
    "Will u catch me If I'm fallen for u? 😍",
    "Hey, we're so close in distance!",
)

fun connectDestination(card: SwPersonCard, me: SwProfileSnapshot, source: String): SwDestination.SwConnect {
    val photo = card.largePhoto()
    return SwDestination.SwConnect(
        mineAvatar = me.largePhoto(),
        mineName = me.swVarNickname.ifBlank { "You" },
        targetAvatar = photo,
        targetName = card.swVarNickname.ifBlank { "Them" },
        targetMeta = listOfNotNull(
            card.swVarAge.takeIf { it > 0 }?.toString(),
            card.swVarDistance.takeIf { it.isNotBlank() && !it.equals("Nearby", true) },
            if (card.swVarOnline) "Online" else null,
        ).joinToString(" · "),
        userId = card.swVarUserId,
        nickname = card.swVarNickname,
        cover = photo,
        age = card.swVarAge,
        online = card.swVarOnline,
        distance = card.swVarDistance,
        source = source,
    )
}

fun flashDestination(card: SwPersonCard, me: SwProfileSnapshot, source: String): SwDestination.SwFlash {
    return SwDestination.SwFlash(
        userId = card.swVarUserId,
        nickname = card.swVarNickname,
        cover = card.largePhoto(),
        age = card.swVarAge,
        online = card.swVarOnline,
        distance = card.swVarDistance,
        mineAvatar = me.largePhoto(),
        source = source,
    )
}

fun SwDestination.SwConnect.toFlash(): SwDestination.SwFlash = SwDestination.SwFlash(
    userId = userId,
    nickname = nickname,
    cover = cover,
    age = age,
    online = online,
    distance = distance,
    mineAvatar = mineAvatar,
    source = source,
)

private fun SwPersonCard.largePhoto(): String = swVarCovers.firstOrNull { it.isNotBlank() } ?: swVarCover.ifBlank { swVarAvatar }

private fun SwProfileSnapshot.largePhoto(): String = swVarCovers.firstOrNull { it.isNotBlank() } ?: swVarAvatar

data class SwFlashState(val sending: Boolean = false, val notice: String = "")

sealed interface SwFlashUiModel {
    data class SwReady(val state: SwFlashState) : SwFlashUiModel
}

class SwFlashPresenter(
    private val chat: SwChatUseCase,
    private val profile: SwProfileUseCase,
    private val userId: String,
    private val nickname: String,
    private val cover: String,
    private val age: Int,
    private val online: Boolean,
    private val distance: String,
    private val source: String,
    private val onOpenThread: (String, String, String, String) -> Unit,
    private val onPay: (String, String) -> Unit,
) {
    var uiModel by mutableStateOf<SwFlashUiModel>(SwFlashUiModel.SwReady(SwFlashState()))
        private set
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val card = SwPersonCard(userId, nickname, cover, cover, age, "", emptyList(), online, distance)

    fun intent(block: SwFlashIntent.() -> Unit) {
        SwFlashIntent(
            onSend = { message ->
                val ready = uiModel as? SwFlashUiModel.SwReady ?: return@SwFlashIntent
                if (ready.state.sending) return@SwFlashIntent
                uiModel = ready.copy(state = ready.state.copy(sending = true, notice = ""))
                scope.launch { after(ready, chat.swFuncFlash(card, source, message)) }
            },
            onDismiss = {
                val ready = uiModel as? SwFlashUiModel.SwReady ?: return@SwFlashIntent
                uiModel = ready.copy(state = ready.state.copy(notice = ""))
            },
        ).block()
    }

    private suspend fun after(ready: SwFlashUiModel.SwReady, result: SwActionResult) {
        when (result) {
            is SwActionResult.SwMatched -> {
                uiModel = ready.copy(state = ready.state.copy(sending = false))
                if (result.swVarRelationId.isNotBlank()) onOpenThread(userId, result.swVarRelationId, nickname, cover)
                else uiModel = ready.copy(state = ready.state.copy(sending = false, notice = "It's a match"))
            }
            is SwActionResult.SwNeedPay -> {
                uiModel = ready.copy(state = ready.state.copy(sending = false))
                val vip = runCatching { profile.swFuncLoad().swVarVip }.getOrDefault(false)
                val scenario = if (result.swVarCode == SwNetCode.FLASHCHAT_LIMIT) "fc_limit" else "wlm_vip_model"
                onPay(payKind(result.swVarCode, vip), scenario)
            }
            is SwActionResult.SwFailed -> uiModel = ready.copy(state = ready.state.copy(sending = false, notice = result.swVarMessage))
            SwActionResult.SwOk -> uiModel = ready.copy(state = ready.state.copy(sending = false, notice = "Sent"))
        }
    }
}

class SwFlashIntent(
    val onSend: (String) -> Unit,
    val onDismiss: () -> Unit,
)

@Composable
fun ConnectContent(
    mineAvatar: String,
    mineName: String,
    targetAvatar: String,
    targetName: String,
    targetMeta: String,
    onClose: () -> Unit,
    onStart: () -> Unit,
) {
    val tokens = LocalTokens.current
    ScreenBackground {
        Column(Modifier.fillMaxSize()) {
            Box(Modifier.weight(1f).fillMaxWidth()) {
                CropImage(targetAvatar, Modifier.fillMaxSize(), targetName)
                Box(
                    Modifier.fillMaxSize().background(
                        Brush.verticalGradient(
                            listOf(
                                tokens.backgroundStart.copy(alpha = 0.05f),
                                tokens.backgroundStart.copy(alpha = 0.15f),
                                tokens.backgroundStart.copy(alpha = 0.92f),
                            ),
                        ),
                    ),
                )
                Box(Modifier.fillMaxWidth().padding(tokens.spaceMedium), contentAlignment = Alignment.TopEnd) {
                    CloseButton(tokens, onClose)
                }
                Column(
                    Modifier.align(Alignment.BottomStart).padding(tokens.spaceLarge),
                    verticalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
                ) {
                    Box(contentAlignment = Alignment.BottomStart) {
                        RingPhoto(mineAvatar, mineName, tokens.avatarLarge, tokens.textAccent)
                        Box(Modifier.padding(start = tokens.avatarLarge - tokens.spaceMedium)) {
                            RingPhoto(targetAvatar, targetName, tokens.avatarXLarge, tokens.moodCalm)
                        }
                    }
                    TokenText("Connect", tokens.moodTag.copy(color = tokens.moodCalm))
                    TokenText(targetName, tokens.pageTitle, maxLines = 1)
                    if (targetMeta.isNotBlank()) TokenText(targetMeta, tokens.cardSubtitle, maxLines = 1)
                    TokenText("You · $mineName", tokens.listDescription, maxLines = 1)
                }
            }
            Column(
                Modifier.padding(tokens.spaceLarge),
                verticalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
            ) {
                TokenText(
                    "Hear's 1 Free Flash Chat —— message anyone directly, no match needed!",
                    tokens.cardSubtitle,
                    align = TextAlign.Center,
                )
                PrimaryButton("Start Dating Now", onClick = onStart)
                Box(
                    Modifier
                        .fillMaxWidth()
                        .height(tokens.buttonHeight)
                        .clip(RoundedCornerShape(tokens.radiusLarge))
                        .border(1.dp, tokens.textAccent, RoundedCornerShape(tokens.radiusLarge))
                        .clickable(onClick = onClose),
                    contentAlignment = Alignment.Center,
                ) {
                    TokenText("Maybe Later", tokens.listTitle)
                }
            }
        }
    }
}

@Composable
fun FlashContent(
    nickname: String,
    cover: String,
    age: Int,
    online: Boolean,
    distance: String,
    mineAvatar: String,
    model: SwFlashUiModel,
    intent: (SwFlashIntent.() -> Unit) -> Unit,
    onClose: () -> Unit,
) {
    val tokens = LocalTokens.current
    val state = (model as? SwFlashUiModel.SwReady)?.state ?: SwFlashState()
    var picked by remember { mutableStateOf(greetings[1]) }
    val facts = listOfNotNull(
        age.takeIf { it > 0 }?.toString(),
        if (online) "Online" else null,
        distance.takeIf { it.isNotBlank() && !it.equals("Nearby", true) },
    ).joinToString(" · ")
    ScreenBackground {
        Column(Modifier.fillMaxSize()) {
            Box(Modifier.weight(0.9f).fillMaxWidth()) {
                CropImage(cover, Modifier.fillMaxSize(), nickname)
                Box(
                    Modifier.fillMaxSize().background(
                        Brush.verticalGradient(
                            listOf(
                                tokens.backgroundStart.copy(alpha = 0.2f),
                                tokens.backgroundStart.copy(alpha = 0.05f),
                                tokens.backgroundStart.copy(alpha = 0.92f),
                            ),
                        ),
                    ),
                )
                Row(
                    Modifier.fillMaxWidth().padding(tokens.spaceMedium),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    TokenText("Flash Chat", tokens.pageTitle)
                    CloseButton(tokens, onClose)
                }
                Column(
                    Modifier.align(Alignment.BottomStart).padding(tokens.spaceLarge),
                    verticalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
                ) {
                    TokenText(nickname.ifBlank { "Nearby" }, tokens.pageTitle, maxLines = 1)
                    if (facts.isNotBlank()) TokenText(facts, tokens.cardSubtitle, maxLines = 1)
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(tokens.spaceSmall)) {
                        RingPhoto(mineAvatar, "You", tokens.avatarMedium, tokens.textAccent)
                        TokenText("You", tokens.listDescription)
                    }
                }
            }
            Column(
                Modifier
                    .weight(1.1f)
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall),
                verticalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
            ) {
                greetings.chunked(2).forEach { row ->
                    Row(
                        Modifier.fillMaxWidth().height(IntrinsicSize.Max),
                        horizontalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
                    ) {
                        row.forEach { line ->
                            GreetingCell(line, line == picked, tokens, Modifier.weight(1f).fillMaxHeight()) { picked = line }
                        }
                        if (row.size == 1) Box(Modifier.weight(1f))
                    }
                }
            }
            if (state.notice.isNotBlank()) {
                Box(Modifier.padding(horizontal = tokens.spaceLarge).clickable { intent { onDismiss() } }) {
                    TokenText(state.notice, tokens.cardSubtitle)
                }
            }
            Box(Modifier.padding(horizontal = tokens.spaceLarge, vertical = tokens.spaceMedium)) {
                PrimaryButton(
                    if (state.sending) "Sending…" else "Start Flash Chat Now",
                    enabled = !state.sending,
                ) { intent { onSend(picked) } }
            }
        }
    }
}

@Composable
private fun GreetingCell(line: String, selected: Boolean, tokens: SwTokens, modifier: Modifier, onClick: () -> Unit) {
    val shape = RoundedCornerShape(tokens.radiusMedium)
    Box(
        modifier
            .clip(shape)
            .background(if (selected) tokens.textAccent.copy(alpha = 0.22f) else tokens.cardBase.copy(alpha = 0.72f))
            .border(1.dp, if (selected) tokens.textAccent else tokens.border.copy(alpha = 0.45f), shape)
            .clickable(onClick = onClick)
            .padding(tokens.spaceSmall),
        contentAlignment = Alignment.CenterStart,
    ) {
        TokenText(line, tokens.listDescription.copy(color = if (selected) tokens.textPrimary else tokens.textSecondary), maxLines = 4)
    }
}

@Composable
private fun RingPhoto(url: String, name: String, size: Dp, ring: Color) {
    Box(Modifier.size(size).border(2.dp, ring, CircleShape).padding(2.dp)) {
        CropImage(url, Modifier.fillMaxSize().clip(CircleShape), name)
    }
}

@Composable
private fun CloseButton(tokens: SwTokens, onClick: () -> Unit) {
    Box(
        Modifier
            .size(tokens.iconButton)
            .clip(CircleShape)
            .background(tokens.cardBase.copy(alpha = 0.85f))
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Image(Icons.Outlined.Close, contentDescription = "Close", modifier = Modifier.size(tokens.spaceLarge), colorFilter = ColorFilter.tint(tokens.textPrimary))
    }
}

@Preview
@Composable
private fun ConnectPreview() {
    androidx.compose.runtime.CompositionLocalProvider(LocalTokens provides SwTokens.whispr()) {
        ConnectContent("", "You", "", "Avery", "24 · Online", {}, {})
    }
}

@Preview
@Composable
private fun FlashPreview() {
    androidx.compose.runtime.CompositionLocalProvider(LocalTokens provides SwTokens.whispr()) {
        FlashContent("Avery", "", 24, true, "2 km", "", SwFlashUiModel.SwReady(SwFlashState()), {}, {})
    }
}
