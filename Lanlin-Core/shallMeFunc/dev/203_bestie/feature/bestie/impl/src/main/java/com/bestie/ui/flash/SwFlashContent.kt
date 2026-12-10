package com.bestie.ui.flash

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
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
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import com.bestie.domain.social.SwActionResult
import com.bestie.domain.social.SwChatUseCase
import com.bestie.domain.social.SwPersonCard
import com.bestie.domain.social.SwProfileUseCase
import com.bestie.net.SwNetCode
import com.bestie.net.ext.SwRechargeType
import com.bestie.ui.chrome.swFuncAvatar
import com.bestie.ui.chrome.swFuncCropImage
import com.bestie.ui.chrome.swFuncGhostButton
import com.bestie.ui.chrome.swFuncGlyph
import com.bestie.ui.chrome.swFuncLabel
import com.bestie.ui.chrome.swFuncPrimaryButton
import com.bestie.ui.model.SwUiModel
import com.bestie.ui.model.swFuncIntent
import com.bestie.ui.token.SwTokens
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

class SwFlashState(
    val swVarSending: Boolean,
    val swVarNotice: String,
    var swVarOnSend: (String) -> Unit = {},
    var swVarOnDismiss: () -> Unit = {},
)

class SwFlashPresenter(
    private val chat: SwChatUseCase,
    private val profile: SwProfileUseCase,
    private val userId: String,
    private val nickname: String,
    private val cover: String,
    private val source: String,
    private val onOpenThread: (String, String, String, String) -> Unit,
    private val onPay: (String, String) -> Unit,
) {
    @Composable
    fun swFuncPresent(): SwUiModel<SwFlashState> {
        var swVarSending by remember { mutableStateOf(false) }
        var swVarNotice by remember { mutableStateOf("") }
        val swVarScope = rememberCoroutineScope()
        val card = SwPersonCard(userId, nickname, cover, cover, 0, "", emptyList(), false, "")
        fun swFuncPay(result: SwActionResult.SwNeedPay) {
            swVarScope.launch {
                val vip = runCatching { profile.swFuncLoad().swVarVip }.getOrDefault(false)
                val kind = when {
                    !vip -> SwRechargeType.VIP
                    result.swVarCode == SwNetCode.FLASHCHAT_LIMIT -> SwRechargeType.FLC
                    else -> SwRechargeType.VIP
                }
                val scenario = if (result.swVarCode == SwNetCode.FLASHCHAT_LIMIT) "fc_limit" else "wlm_vip_model"
                onPay(kind, scenario)
            }
        }
        fun swFuncAfter(result: SwActionResult) {
            swVarSending = false
            when (result) {
                is SwActionResult.SwMatched -> if (result.swVarRelationId.isNotBlank()) {
                    onOpenThread(userId, result.swVarRelationId, nickname, cover)
                } else swVarNotice = "It's a match"
                is SwActionResult.SwNeedPay -> swFuncPay(result)
                is SwActionResult.SwFailed -> swVarNotice = result.swVarMessage
                SwActionResult.SwOk -> swVarNotice = "Sent"
            }
        }
        return SwUiModel.SwReady(
            SwFlashState(swVarSending, swVarNotice).swFuncIntent {
                swVarOnSend = { message ->
                    if (!swVarSending) {
                        swVarSending = true
                        swVarNotice = ""
                        swVarScope.launch { swFuncAfter(chat.swFuncFlash(card, source, message)) }
                    }
                }
                swVarOnDismiss = { swVarNotice = "" }
            },
        )
    }
}

@Composable
fun swFuncConnectContent(
    mineAvatar: String,
    mineName: String,
    targetAvatar: String,
    targetName: String,
    targetMeta: String,
    onClose: () -> Unit,
    onStart: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(modifier.fillMaxSize().background(SwTokens.beige)) {
        Box(Modifier.weight(1f).fillMaxWidth()) {
            swFuncCropImage(targetAvatar, targetName, Modifier.fillMaxSize())
            Box(Modifier.fillMaxSize().background(SwTokens.cardShade))
            Row(Modifier.fillMaxWidth().padding(SwTokens.spaceM), horizontalArrangement = Arrangement.End) {
                swFuncCloseButton(onClose)
            }
            Column(
                Modifier.align(Alignment.BottomStart).padding(SwTokens.spaceL),
                verticalArrangement = Arrangement.spacedBy(SwTokens.spaceS),
            ) {
                swFuncLabel(targetName.ifBlank { "Them" }, SwTokens.titleHero)
                if (targetMeta.isNotBlank()) {
                    swFuncLabel(targetMeta, SwTokens.bodyMedium.copy(color = SwTokens.white))
                }
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(SwTokens.spaceS)) {
                    swFuncRingAvatar(mineAvatar, mineName, Modifier.size(SwTokens.avatarList), SwTokens.white)
                    swFuncLabel("You · ${mineName.ifBlank { "You" }}", SwTokens.bodyMedium.copy(color = SwTokens.white))
                }
            }
        }
        Column(
            Modifier.padding(SwTokens.spaceL),
            verticalArrangement = Arrangement.spacedBy(SwTokens.spaceS),
        ) {
            swFuncLabel(
                "Hear's 1 Free Flash Chat —— message anyone directly, no match needed!",
                SwTokens.bodyMedium.copy(color = SwTokens.white, textAlign = TextAlign.Center),
                TextAlign.Center,
            )
            swFuncPrimaryButton("Start Dating Now", onStart)
            swFuncGhostButton("Maybe Later", onClose)
        }
    }
}

@Composable
fun swFuncFlashContent(
    nickname: String,
    cover: String,
    age: Int,
    online: Boolean,
    distance: String,
    mineAvatar: String,
    model: SwUiModel<SwFlashState>,
    onClose: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val state = (model as? SwUiModel.SwReady)?.swVarState
    var swVarPicked by remember { mutableStateOf(greetings[1]) }
    val facts = listOfNotNull(
        age.takeIf { it > 0 }?.toString(),
        if (online) "Online" else null,
        distance.takeIf { it.isNotBlank() && !it.equals("Nearby", true) },
    ).joinToString(" · ")
    Column(modifier.fillMaxSize().background(SwTokens.beige)) {
        Box(Modifier.weight(1.2f).fillMaxWidth()) {
            swFuncCropImage(cover, nickname, Modifier.fillMaxSize())
            Box(Modifier.fillMaxSize().background(SwTokens.cardShade))
            Row(
                Modifier.fillMaxWidth().padding(SwTokens.spaceM),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                swFuncLabel("Flash Chat", SwTokens.titleMedium.copy(fontWeight = FontWeight.W700))
                swFuncCloseButton(onClose)
            }
            Column(
                Modifier.align(Alignment.BottomStart).padding(SwTokens.spaceL),
                verticalArrangement = Arrangement.spacedBy(SwTokens.spaceS),
            ) {
                swFuncLabel(nickname.ifBlank { "Nearby" }, SwTokens.titleLarge.copy(fontWeight = FontWeight.W700))
                if (facts.isNotBlank()) swFuncLabel(facts, SwTokens.bodyMedium.copy(color = SwTokens.white))
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(SwTokens.spaceS)) {
                    swFuncRingAvatar(mineAvatar, "You", Modifier.size(SwTokens.avatarList), SwTokens.white)
                    swFuncLabel("You", SwTokens.bodyMedium.copy(color = SwTokens.white))
                }
            }
        }
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = SwTokens.spaceL, vertical = SwTokens.spaceM),
            verticalArrangement = Arrangement.spacedBy(SwTokens.spaceS),
        ) {
            greetings.forEach { line ->
                val selected = line == swVarPicked
                Box(
                    Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(SwTokens.radiusM))
                        .background(if (selected) SwTokens.pinkGlow else SwTokens.cream)
                        .border(SwTokens.hairline, if (selected) SwTokens.pinkGlow else SwTokens.grayWarm, RoundedCornerShape(SwTokens.radiusM))
                        .clickable { swVarPicked = line }
                        .padding(horizontal = SwTokens.spaceM, vertical = SwTokens.spaceButton),
                ) {
                    swFuncLabel(line, SwTokens.bodyMedium.copy(color = SwTokens.white))
                }
            }
        }
        if (!state?.swVarNotice.isNullOrEmpty()) {
            Box(Modifier.padding(horizontal = SwTokens.spaceL).clickable { state?.swVarOnDismiss?.invoke() }) {
                swFuncLabel(state?.swVarNotice.orEmpty(), SwTokens.bodyMedium.copy(color = SwTokens.white))
            }
        }
        Box(Modifier.padding(horizontal = SwTokens.spaceL, vertical = SwTokens.spaceM)) {
            swFuncPrimaryButton(
                if (state?.swVarSending == true) "Sending…" else "Start Flash Chat Now",
                { state?.swVarOnSend?.invoke(swVarPicked) },
                enabled = state?.swVarSending != true,
            )
        }
    }
}

@Composable
private fun swFuncRingAvatar(url: String, name: String, modifier: Modifier, ring: androidx.compose.ui.graphics.Color) {
    Box(modifier.border(SwTokens.stroke, ring, CircleShape).padding(SwTokens.stroke)) {
        swFuncAvatar(url, name, Modifier.fillMaxSize())
    }
}

@Composable
private fun swFuncCloseButton(onClick: () -> Unit) {
    Box(
        Modifier
            .size(SwTokens.iconLarge)
            .clip(CircleShape)
            .background(SwTokens.cream)
            .border(SwTokens.hairline, SwTokens.grayWarm, CircleShape)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        swFuncGlyph(Icons.Outlined.Close, SwTokens.white, "Close")
    }
}
