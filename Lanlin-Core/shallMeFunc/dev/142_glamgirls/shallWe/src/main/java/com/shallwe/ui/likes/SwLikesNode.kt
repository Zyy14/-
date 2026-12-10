package com.shallwe.ui.likes

import android.os.Parcelable
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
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
import com.shallwe.ui.shell.SwShellAction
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
    trySendAction: (SwShellAction) -> Unit,
    onExplore: () -> Unit = {},
    showTitle: Boolean = true,
    modifier: Modifier = Modifier,
) {
    val likesUseCase = remember { SwInject.graph.likesUseCase }
    val chatUseCase = remember { SwInject.graph.chatUseCase }
    val payUseCase = remember { SwInject.graph.payUseCase }
    var jump by remember { mutableStateOf<SwShellAction?>(null) }
    LaunchedEffect(jump) {
        val action = jump ?: return@LaunchedEffect
        trySendAction(action)
        jump = null
    }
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
                    jump = SwShellAction.OpenChat(card.swVarUserId, result.swVarRelationId, card.swVarNickname, card.swVarCover)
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
                    jump = SwShellAction.OpenChat(card.swVarUserId, result.swVarRelationId, card.swVarNickname, card.swVarCover)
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
    Box(modifier.fillMaxSize().background(SwFitTokens.swVarBackdrop)) {
        Column(Modifier.fillMaxSize()) {
            if (showTitle) {
                Box(Modifier.padding(start = 20.dp, top = 20.dp, end = 20.dp, bottom = 8.dp)) {
                    SwFitTokens.swFuncTitle("Likes")
                }
            }
            Row(Modifier.padding(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("Who Likes Me", "I Liked").forEachIndexed { index, label ->
                    val selected = state.swVarTab == index
                    Box(
                        Modifier
                            .clip(RoundedCornerShape(20.dp))
                            .background(if (selected) SwFitTokens.swVarCardRaised else SwFitTokens.swVarCard)
                            .clickable { state = state.copy(swVarTab = index) }
                            .padding(horizontal = 14.dp, vertical = 8.dp),
                    ) {
                        SwFitTokens.swFuncText(
                            label,
                            TextStyle(color = if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarMuted, fontSize = 13.sp),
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
                else -> LazyVerticalGrid(
                    columns = GridCells.Fixed(2),
                    contentPadding = PaddingValues(16.dp),
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                    modifier = Modifier.weight(1f),
                ) {
                    items(state.swVarPeople, key = { it.swVarUserId }) { card ->
                        Column(
                            Modifier
                                .clip(RoundedCornerShape(18.dp))
                                .background(SwFitTokens.swVarCard)
                                .clickable {
                                    val locked = state.swVarTab == 0 && !state.swVarProfile.swVarVip
                                    if (locked) {
                                        state = state.copy(swVarPayKind = SwRechargeType.VIP, swVarScenario = "wlm_vip_model")
                                    } else {
                                        jump = SwShellAction.OpenDetail(card.swVarUserId, SwOpenFrom.SwLikes)
                                    }
                                },
                        ) {
                            val locked = state.swVarTab == 0 && !state.swVarProfile.swVarVip
                            SwFitTokens.swFuncAvatar(
                                card.swVarCover,
                                card.swVarNickname,
                                Modifier.fillMaxWidth().height(160.dp).then(if (locked) Modifier.blur(16.dp) else Modifier),
                            )
                            Column(Modifier.padding(12.dp)) {
                                SwFitTokens.swFuncText(card.swVarNickname, TextStyle(color = SwFitTokens.swVarInk, fontSize = 14.sp))
                                SwFitTokens.swFuncText(
                                    if (state.swVarTab == 0) "Unlock" else "Flash Chat",
                                    TextStyle(color = SwFitTokens.swVarPink, fontSize = 12.sp),
                                )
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
                jump = SwShellAction.OpenPay(SwRechargeType.VIP, scenario, "Likes")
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
