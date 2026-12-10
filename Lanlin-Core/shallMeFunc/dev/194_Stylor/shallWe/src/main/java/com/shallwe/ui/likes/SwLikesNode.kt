package com.shallwe.ui.likes

import android.os.Parcelable
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.runtime.remember
import com.shallwe.di.SwInject
import com.shallwe.domain.social.SwActionResult
import com.shallwe.domain.social.SwChatUseCase
import com.shallwe.domain.social.SwLikesUseCase
import com.shallwe.domain.social.SwOpenFrom
import com.shallwe.domain.social.SwPayUseCase
import com.shallwe.domain.social.SwPersonCard
import com.shallwe.domain.social.SwProfileSnapshot
import com.shallwe.ui.shell.SwNavigator
import com.shallwe.ui.shell.SwScreen
import com.shallwe.net.SwNetCode
import com.shallwe.net.ext.SwRechargeType
import com.shallwe.ui.social.swFuncFlashSheet
import com.shallwe.ui.social.swFuncMessageSheet
import com.shallwe.ui.social.swFuncPaySheet
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncLoading
import kotlinx.parcelize.Parcelize

@Parcelize
private data class SwLikesUiState(
    val swVarTab: Int = 0,
    val swVarPeople: List<SwPersonCard> = emptyList(),
    val swVarProfile: SwProfileSnapshot = SwProfileSnapshot(),
    val swVarLoading: Boolean = true,
    val swVarPayKind: String = "",
    val swVarScenario: String = "",
    val swVarFlashId: String = "",
    val swVarNotice: String = "",
    val swVarUnlockId: String = "",
    val swVarPendingFlash: String = "",
) : Parcelable

@Composable
fun SwLikesContent(
    navigator: SwNavigator,
    onExplore: () -> Unit = {},
    showTitle: Boolean = true,
    modifier: Modifier = Modifier,
) {
    val likesUseCase = remember { SwInject.graph.likesUseCase }
    val chatUseCase = remember { SwInject.graph.chatUseCase }
    val payUseCase = remember { SwInject.graph.payUseCase }
    var state by rememberSaveable { mutableStateOf(SwLikesUiState()) }
    LaunchedEffect(state.swVarTab) {
        state = state.copy(swVarLoading = true)
        val people = likesUseCase.swFuncLoad(likedByMe = state.swVarTab == 1)
        val profile = likesUseCase.swFuncProfile()
        state = state.copy(swVarLoading = false, swVarPeople = people, swVarProfile = profile)
    }
    val unlocking = state.swVarPeople.firstOrNull { it.swVarUserId == state.swVarUnlockId }
    LaunchedEffect(state.swVarUnlockId) {
        val card = unlocking ?: return@LaunchedEffect
        when (val result = likesUseCase.swFuncUnlock(card)) {
            is SwActionResult.SwMatched -> {
                state = state.copy(
                    swVarUnlockId = "",
                    swVarPeople = state.swVarPeople.filterNot { it.swVarUserId == card.swVarUserId },
                    swVarNotice = if (result.swVarRelationId.isBlank()) "It's a match" else "",
                )
                if (result.swVarRelationId.isNotBlank()) {
                    navigator.goTo(SwScreen.Chat(card.swVarUserId, result.swVarRelationId, card.swVarNickname, card.swVarCover))
                }
            }
            is SwActionResult.SwNeedPay -> {
                val vip = state.swVarProfile.swVarVip
                state = state.copy(
                    swVarUnlockId = "",
                    swVarPayKind = if (result.swVarCode == SwNetCode.WLM_LIMIT && vip) SwRechargeType.WLM else SwRechargeType.VIP,
                    swVarScenario = "wlm_vip_model",
                )
            }
            is SwActionResult.SwFailed -> state = state.copy(swVarUnlockId = "", swVarNotice = result.swVarMessage)
            SwActionResult.SwOk -> state = state.copy(swVarUnlockId = "")
        }
    }
    LaunchedEffect(state.swVarPendingFlash) {
        val message = state.swVarPendingFlash
        val card = state.swVarPeople.firstOrNull { it.swVarUserId == state.swVarFlashId } ?: return@LaunchedEffect
        if (message.isEmpty()) return@LaunchedEffect
        when (val result = chatUseCase.swFuncFlash(card, "ILike", message)) {
            is SwActionResult.SwMatched -> {
                state = state.copy(
                    swVarFlashId = "",
                    swVarPendingFlash = "",
                    swVarPeople = state.swVarPeople.filterNot { it.swVarUserId == card.swVarUserId },
                )
                if (result.swVarRelationId.isNotBlank()) {
                    navigator.goTo(SwScreen.Chat(card.swVarUserId, result.swVarRelationId, card.swVarNickname, card.swVarCover))
                }
            }
            is SwActionResult.SwNeedPay -> state = state.copy(
                swVarFlashId = "",
                swVarPendingFlash = "",
                swVarPayKind = SwRechargeType.FLC,
                swVarScenario = "fc_limit",
            )
            is SwActionResult.SwFailed -> state = state.copy(swVarFlashId = "", swVarPendingFlash = "", swVarNotice = result.swVarMessage)
            SwActionResult.SwOk -> state = state.copy(swVarFlashId = "", swVarPendingFlash = "")
        }
    }
    Box(modifier.fillMaxSize().background(SwFitTokens.swVarProfilePage)) {
        Column(Modifier.fillMaxSize()) {
            if (showTitle) {
                Box(Modifier.padding(start = 24.dp, top = 20.dp, end = 24.dp, bottom = 12.dp)) {
                    SwFitTokens.swFuncText(
                        "Likes",
                        TextStyle(color = SwFitTokens.swVarProfileInk, fontFamily = SwFitTokens.swVarFont, fontWeight = androidx.compose.ui.text.font.FontWeight.Bold, fontSize = 28.sp),
                    )
                }
            }
            Row(
                Modifier
                    .padding(horizontal = 16.dp)
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .background(Color.White),
            ) {
                listOf("Who Likes Me", "I Liked").forEachIndexed { index, label ->
                    val selected = state.swVarTab == index
                    Box(
                        Modifier
                            .weight(1f)
                            .background(if (selected) SwFitTokens.swVarPink else Color.Transparent)
                            .clickable { state = state.copy(swVarTab = index) }
                            .padding(vertical = 12.dp),
                        contentAlignment = androidx.compose.ui.Alignment.Center,
                    ) {
                        SwFitTokens.swFuncText(
                            label,
                            TextStyle(color = if (selected) SwFitTokens.swVarOnAccent else SwFitTokens.swVarProfileMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp),
                        )
                    }
                }
            }
            when {
                state.swVarLoading -> Box(Modifier.weight(1f).fillMaxSize()) { swFuncLoading("Loading likes") }
                state.swVarPeople.isEmpty() -> Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    SwFitTokens.swFuncText(
                        if (state.swVarTab == 0) "No Likes Yet" else "No Likes From You",
                        TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 18.sp),
                    )
                    SwFitTokens.swFuncText(
                        if (state.swVarTab == 0) {
                            "Explore new matches or polish your profile to stand out."
                        } else {
                            "You haven't liked anyone yet."
                        },
                        TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp),
                    )
                    if (state.swVarTab == 1) {
                        SwFitTokens.swFuncButton("Explore Matches", onClick = onExplore)
                    }
                }
                else -> androidx.compose.foundation.lazy.LazyColumn(
                    contentPadding = PaddingValues(start = 20.dp, top = 16.dp, end = 20.dp, bottom = 108.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp),
                    modifier = Modifier.weight(1f),
                ) {
                    items(state.swVarPeople, key = { it.swVarUserId }) { card ->
                        val locked = state.swVarTab == 0 && !state.swVarProfile.swVarVip
                        Column(
                            Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(16.dp))
                                .background(Color.White)
                                .clickable {
                                    if (locked) {
                                        state = state.copy(swVarPayKind = SwRechargeType.VIP, swVarScenario = "wlm_vip_model")
                                    } else if (state.swVarTab == 1) {
                                        state = state.copy(swVarFlashId = card.swVarUserId)
                                    } else {
                                        navigator.goTo(SwScreen.Detail(card.swVarUserId, SwOpenFrom.SwLikes))
                                    }
                                },
                        ) {
                            SwFitTokens.swFuncAvatar(
                                card.swVarCover.ifBlank { card.swVarAvatar },
                                card.swVarNickname,
                                Modifier.fillMaxWidth().height(168.dp).then(if (locked) Modifier.blur(16.dp) else Modifier),
                                swVarRadius = 0.dp,
                            )
                            Column(Modifier.padding(horizontal = 16.dp, vertical = 14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                SwFitTokens.swFuncText(
                                    card.swVarNickname,
                                    TextStyle(color = SwFitTokens.swVarProfileInk, fontFamily = SwFitTokens.swVarFont, fontWeight = androidx.compose.ui.text.font.FontWeight.SemiBold, fontSize = 16.sp),
                                )
                                SwFitTokens.swFuncText(
                                    listOfNotNull(card.swVarAge.takeIf { it > 0 }?.toString(), card.swVarAim.takeIf { it.isNotBlank() }).joinToString(" · "),
                                    TextStyle(color = SwFitTokens.swVarProfileMuted, fontSize = 13.sp),
                                )
                                Box(
                                    Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(12.dp))
                                        .background(SwFitTokens.swVarPink)
                                        .padding(vertical = 10.dp),
                                    contentAlignment = androidx.compose.ui.Alignment.Center,
                                ) {
                                    SwFitTokens.swFuncText(
                                        if (state.swVarTab == 0) "Unlock" else "Flash Chat",
                                        TextStyle(color = SwFitTokens.swVarOnAccent, fontWeight = androidx.compose.ui.text.font.FontWeight.SemiBold, fontSize = 14.sp),
                                    )
                                }
                            }
                        }
                    }
                }
            }
            if (state.swVarTab == 0 && state.swVarPeople.isNotEmpty() && (!state.swVarProfile.swVarVip || state.swVarProfile.swVarWlmCount == 0)) {
                Box(Modifier.padding(16.dp)) {
                    SwFitTokens.swFuncButton(if (state.swVarProfile.swVarVip) "Get more likes" else "See who likes you") {
                        state = state.copy(
                            swVarPayKind = if (state.swVarProfile.swVarVip) SwRechargeType.WLM else SwRechargeType.VIP,
                            swVarScenario = "wlm_vip_bottom",
                        )
                    }
                }
            }
        }
        val flashing = state.swVarPeople.firstOrNull { it.swVarUserId == state.swVarFlashId }
        if (flashing != null && state.swVarPendingFlash.isEmpty()) {
            swFuncFlashSheet(flashing, state.swVarProfile.swVarAvatar, onClose = { state = state.copy(swVarFlashId = "") }) { message ->
                state = state.copy(swVarPendingFlash = message)
            }
        }
        if (state.swVarPayKind == SwRechargeType.VIP) {
            LaunchedEffect(state.swVarScenario) {
                val scenario = state.swVarScenario
                state = state.copy(swVarPayKind = "")
                navigator.goTo(SwScreen.Pay(SwRechargeType.VIP, scenario, "Likes"))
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
        if (state.swVarNotice.isNotBlank()) {
            swFuncMessageSheet(state.swVarNotice) { state = state.copy(swVarNotice = "") }
        }
    }
}
