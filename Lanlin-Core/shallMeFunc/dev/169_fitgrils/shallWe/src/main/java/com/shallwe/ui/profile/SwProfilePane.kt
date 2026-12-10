package com.shallwe.ui.profile

import android.os.Parcelable
import androidx.compose.foundation.background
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
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shallwe.domain.social.SwActionResult
import com.shallwe.domain.social.SwProfileSnapshot
import com.shallwe.domain.social.SwPayUseCase
import com.shallwe.domain.social.SwProfileUseCase
import com.shallwe.net.ext.SwRechargeType
import com.shallwe.ui.social.swFuncMessageSheet
import com.shallwe.ui.social.swFuncPaySheet
import com.shallwe.ui.token.swFuncChevron
import com.shallwe.ui.social.swFuncOpenLink
import com.shallwe.ui.social.swFuncScrim
import com.shallwe.ui.token.SwFitTokens
import kotlinx.parcelize.Parcelize
import org.koin.compose.koinInject

@Parcelize
private data class SwProfileUiState(
    val swVarProfile: SwProfileSnapshot = SwProfileSnapshot(),
    val swVarNickname: String = "",
    val swVarFeedback: String = "",
    val swVarEditing: Boolean = false,
    val swVarFeedbackOpen: Boolean = false,
    val swVarAbout: Boolean = false,
    val swVarNotice: String = "",
    val swVarPayKind: String = "",
    val swVarScenario: String = "",
    val swVarRate: Int = 0,
    val swVarFeedbackEmail: String = "",
) : Parcelable

@Composable
fun swFuncProfilePane(
    onOpenSelf: (String) -> Unit,
    onOpenVisitors: () -> Unit,
    onOpenSettings: () -> Unit,
    onEdit: () -> Unit,
    profileUseCase: SwProfileUseCase = koinInject(),
    payUseCase: SwPayUseCase = koinInject(),
) {
    val context = LocalContext.current
    var state by rememberSaveable { mutableStateOf(SwProfileUiState()) }
    var reload by rememberSaveable { mutableStateOf(0) }
    LaunchedEffect(reload) {
        val profile = profileUseCase.swFuncLoad()
        state = state.copy(swVarProfile = profile, swVarNickname = profile.swVarNickname)
    }
    Box(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            SwFitTokens.swFuncTitle("Profile")
            val profile = state.swVarProfile
            Row(
                Modifier.clickable { onOpenSelf(profile.swVarUserId) },
                horizontalArrangement = Arrangement.spacedBy(14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                SwFitTokens.swFuncAvatar(profile.swVarAvatar, profile.swVarNickname, Modifier.size(72.dp), swVarCircle = true)
                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    SwFitTokens.swFuncText(profile.swVarNickname.ifBlank { "You" }, TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 18.sp))
                    SwFitTokens.swFuncText(
                        "ID ${profile.swVarUserId.ifBlank { "—" }}",
                        TextStyle(color = SwFitTokens.swVarMuted, fontSize = 12.sp),
                    )
                    SwFitTokens.swFuncText(
                        listOfNotNull(
                            profile.swVarAge.takeIf { it.isNotBlank() },
                            profile.swVarSex.takeIf { it.isNotBlank() },
                            if (profile.swVarVip) "VIP" else "Free",
                        ).joinToString(" · "),
                        TextStyle(color = SwFitTokens.swVarPink, fontSize = 13.sp),
                    )
                }
            }
            swFuncProfileRow("Visitors", profile.swVarVisitorCount.toString(), onOpenVisitors)
            swFuncProfileRow("Profile", "${swFuncCompletion(profile)}%", onEdit)
            swFuncVipCard(profile) {
                state = state.copy(swVarPayKind = SwRechargeType.VIP, swVarScenario = "profile_vip")
            }
            swFuncProfileRow("Flash Chat", profile.swVarFlashCount.toString()) {
                state = state.copy(
                    swVarPayKind = if (profile.swVarVip) SwRechargeType.FLC else SwRechargeType.VIP,
                    swVarScenario = "profile_fc",
                )
            }
            swFuncProfileRow("Rate Us") { state = state.copy(swVarRate = 1) }
            swFuncProfileRow("Feedback") { state = state.copy(swVarFeedbackOpen = true) }
            swFuncProfileRow("Settings", onClick = onOpenSettings)
        }
        if (state.swVarEditing) {
            swFuncScrim({ state = state.copy(swVarEditing = false) }) {
                SwFitTokens.swFuncTitle("Edit Nickname", 22)
                SwFitTokens.swFuncField(state.swVarNickname, "Nickname") { state = state.copy(swVarNickname = it) }
                SwFitTokens.swFuncButton("Save") {
                    val nickname = state.swVarNickname.trim()
                    if (nickname.isEmpty()) return@swFuncButton
                    // saved below via launched side effect stored in notice after click coroutine
                    state = state.copy(swVarEditing = false, swVarNotice = "Saving…")
                }
            }
        }
        if (state.swVarNotice == "Saving…") {
            LaunchedEffect(state.swVarNickname) {
                val result = profileUseCase.swFuncRename(state.swVarNickname.trim())
                state = state.copy(
                    swVarNotice = if (result is SwActionResult.SwFailed) result.swVarMessage else "Nickname saved",
                    swVarProfile = state.swVarProfile.copy(swVarNickname = state.swVarNickname.trim()),
                )
            }
        }
        if (state.swVarFeedbackOpen) {
            swFuncScrim({ state = state.copy(swVarFeedbackOpen = false) }) {
                SwFitTokens.swFuncTitle("Send Feedback", 22)
                SwFitTokens.swFuncText("${state.swVarFeedback.length}/500", TextStyle(color = SwFitTokens.swVarFaint, fontSize = 12.sp))
                SwFitTokens.swFuncField(state.swVarFeedback.take(500), "What should we know?") { state = state.copy(swVarFeedback = it.take(500)) }
                SwFitTokens.swFuncField(state.swVarFeedbackEmail, "Contact email") { state = state.copy(swVarFeedbackEmail = it) }
                SwFitTokens.swFuncButton("Submit") {
                    state = state.copy(swVarFeedbackOpen = false, swVarNotice = "Sending…")
                }
            }
        }
        if (state.swVarNotice == "Sending…") {
            LaunchedEffect(state.swVarFeedback) {
                val result = profileUseCase.swFuncFeedback(state.swVarFeedback.trim(), state.swVarFeedbackEmail.trim())
                state = state.copy(
                    swVarNotice = if (result is SwActionResult.SwFailed) result.swVarMessage else "Thank you for your feedback",
                    swVarFeedback = "",
                )
            }
        }
        if (state.swVarRate == 1) {
            swFuncScrim({ state = state.copy(swVarRate = 0) }) {
                SwFitTokens.swFuncTitle("Rate FitGirls", 22)
                SwFitTokens.swFuncButton("I like it") { state = state.copy(swVarRate = 2) }
                SwFitTokens.swFuncSecondaryButton("Not really") { state = state.copy(swVarRate = 3) }
            }
        }
        if (state.swVarRate == 2) {
            swFuncScrim({ state = state.copy(swVarRate = 0) }) {
                SwFitTokens.swFuncTitle("How many stars?", 22)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    (1..5).forEach { star ->
                        Box(Modifier.clickable { state = state.copy(swVarNotice = "stars:$star", swVarRate = 0) }) {
                            SwFitTokens.swFuncText("★", TextStyle(color = SwFitTokens.swVarPink, fontSize = 28.sp))
                        }
                    }
                }
            }
        }
        if (state.swVarRate == 3) {
            LaunchedEffect(Unit) {
                state = state.copy(swVarRate = 0, swVarFeedbackOpen = true)
            }
        }
        if (state.swVarNotice.startsWith("stars:")) {
            val level = state.swVarNotice.removePrefix("stars:").toIntOrNull() ?: 5
            LaunchedEffect(level) {
                state = state.copy(swVarNotice = "Thanks for rating")
            }
        }
        if (state.swVarAbout) {
            swFuncMessageSheet("FitGirls helps you meet people, see who likes you, and start a Flash Chat.") {
                state = state.copy(swVarAbout = false)
            }
        }
        if (state.swVarNotice.isNotBlank() && state.swVarNotice != "Saving…" && state.swVarNotice != "Sending…") {
            swFuncMessageSheet(state.swVarNotice) { state = state.copy(swVarNotice = "") }
        }
        if (state.swVarPayKind.isNotBlank()) {
            swFuncPaySheet(
                kind = state.swVarPayKind,
                scenario = state.swVarScenario,
                entry = "Profile",
                payUseCase = payUseCase,
                onClose = { state = state.copy(swVarPayKind = "") },
                onPurchased = {
                    state = state.copy(swVarPayKind = "", swVarNotice = "Purchase complete")
                    reload += 1
                },
                onFailed = { state = state.copy(swVarPayKind = "", swVarNotice = it) },
            )
        }
    }
}

@Composable
private fun swFuncVipCard(profile: SwProfileSnapshot, onOpen: () -> Unit) {
    Column(
        Modifier.fillMaxWidth().clip(androidx.compose.foundation.shape.RoundedCornerShape(18.dp)).background(SwFitTokens.swVarHeader).clickable(onClick = onOpen).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        SwFitTokens.swFuncTitle(if (profile.swVarVip) profile.swVarVipExpire.ifBlank { "Premium" } else "Get Premium", 20)
        SwFitTokens.swFuncText(
            if (profile.swVarVip) "Renew to keep visitors, likes, and Flash Chat." else "See who likes you, unlock visitors, and start Flash Chat.",
            TextStyle(color = SwFitTokens.swVarMuted, fontSize = 13.sp),
        )
        if (profile.swVarPremiumSeconds > 0) {
            SwFitTokens.swFuncText("Offer ends in ${profile.swVarPremiumSeconds / 60}m", TextStyle(color = SwFitTokens.swVarPink, fontSize = 13.sp))
        }
        SwFitTokens.swFuncButton(if (profile.swVarVip) "Renew" else "Get now", onClick = onOpen)
    }
}

private fun swFuncCompletion(profile: SwProfileSnapshot): Int {
    val filled = listOf(
        profile.swVarNickname,
        profile.swVarAvatar,
        profile.swVarSign,
        profile.swVarAge,
        profile.swVarAim,
        profile.swVarTags.joinToString(),
    ).count { it.isNotBlank() }
    return filled * 100 / 6
}

@Composable
private fun swFuncProfileRow(label: String, value: String = "", onClick: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(androidx.compose.foundation.shape.RoundedCornerShape(14.dp))
            .background(SwFitTokens.swVarCard)
            .clickable(onClick = onClick)
            .padding(16.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        SwFitTokens.swFuncText(label, TextStyle(color = SwFitTokens.swVarInk, fontSize = 15.sp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            if (value.isNotBlank()) SwFitTokens.swFuncText(value, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 13.sp))
            swFuncChevron()
        }
    }
}
