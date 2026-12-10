package com.shallwe.ui.profile

import android.os.Parcelable
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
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
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import androidx.compose.runtime.remember
import com.shallwe.di.SwInject
import com.shallwe.domain.social.SwActionResult
import com.shallwe.domain.social.SwProfileSnapshot
import com.shallwe.domain.social.SwPayUseCase
import com.shallwe.domain.social.SwProfileUseCase
import com.shallwe.net.ext.SwRechargeType
import com.shallwe.ui.shell.SwNavigator
import com.shallwe.ui.shell.SwScreen
import com.shallwe.ui.social.swFuncMessageSheet
import com.shallwe.ui.social.swFuncPaySheet
import com.shallwe.ui.social.swFuncScrim
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncPageHeader
import com.shallwe.ui.token.swFuncGlass
import kotlinx.parcelize.Parcelize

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
    val swVarRate: Int = 3,
    val swVarFeedbackType: String = "Suggestion",
    val swVarFeedbackEmail: String = "",
) : Parcelable

@Composable
fun SwProfileContent(navigator: SwNavigator) {
    val profileUseCase = remember { SwInject.graph.profileUseCase }
    val payUseCase = remember { SwInject.graph.payUseCase }
    var state by rememberSaveable { mutableStateOf(SwProfileUiState()) }
    var reload by rememberSaveable { mutableStateOf(0) }
    LaunchedEffect(reload) {
        val profile = profileUseCase.swFuncLoad()
        state = state.copy(swVarProfile = profile, swVarNickname = profile.swVarNickname)
    }
    Box(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        val profile = state.swVarProfile
        val displayName = com.shallwe.host.SwHostConfig.swVarDisplayName
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 120.dp),
        ) {
            swFuncProfileHero(profile, { state = state.copy(swVarEditing = true) }) { navigator.goTo(SwScreen.Edit) }
            Column(Modifier.padding(start = 20.dp, top = 32.dp, end = 20.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(
                        Modifier.size(36.dp).clip(RoundedCornerShape(12.dp)).background(SwFitTokens.swVarPink.copy(alpha = 0.1f)),
                        contentAlignment = Alignment.Center,
                    ) { swFuncAccessGlyph(SwAccessMark.Person, SwFitTokens.swVarPink) }
                    Spacer(Modifier.width(12.dp))
                    SwFitTokens.swFuncText(
                        "Settings",
                        TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 20.sp),
                    )
                }
                Spacer(Modifier.height(16.dp))
                swFuncAuraRow("Premium", if (profile.swVarVip) "Your membership is active" else "See membership benefits", SwAccessMark.Crown, SwFitTokens.swVarChampagne) {
                    state = state.copy(swVarPayKind = SwRechargeType.VIP, swVarScenario = "profile_vip")
                }
                Spacer(Modifier.height(12.dp))
                swFuncAuraRow("Flash Chat", "Open a conversation right away", SwAccessMark.Bolt, SwFitTokens.swVarRose) {
                    state = state.copy(
                        swVarPayKind = SwRechargeType.FLC,
                        swVarScenario = "profile_fc",
                    )
                }
                Spacer(Modifier.height(12.dp))
                swFuncAuraRow("Edit Profile", "Photo, name, and about", SwAccessMark.Pen, SwFitTokens.swVarViolet) {
                    navigator.goTo(SwScreen.Edit)
                }
                Spacer(Modifier.height(12.dp))
                swFuncAuraRow(
                    "Visitors",
                    if (profile.swVarVisitorCount > 0) "${profile.swVarVisitorCount} recent visits" else "See who stopped by",
                    SwAccessMark.Eye,
                    SwFitTokens.swVarMint,
                ) { navigator.goTo(SwScreen.Visitors) }
                Spacer(Modifier.height(12.dp))
                swFuncAuraRow("Send Feedback", "Share your thoughts with us", SwAccessMark.Comment, SwFitTokens.swVarRose) {
                    state = state.copy(swVarFeedbackOpen = true)
                }
                Spacer(Modifier.height(12.dp))
                swFuncAuraRow("About $displayName", "Version 1.0.0", SwAccessMark.Info, SwFitTokens.swVarViolet) {
                    state = state.copy(swVarAbout = true)
                }
                Spacer(Modifier.height(12.dp))
                swFuncAuraRow("Privacy Policy", "View our privacy policy", SwAccessMark.Shield, SwFitTokens.swVarPink) {
                    state = state.copy(swVarNotice = "privacy")
                }
                Spacer(Modifier.height(12.dp))
                swFuncAuraRow("Account", profile.swVarEmail.ifBlank { "Sign-in and account" }, SwAccessMark.Person, SwFitTokens.swVarPurple) {
                    navigator.goTo(SwScreen.Settings)
                }
            }
        }
        if (state.swVarNotice == "terms" || state.swVarNotice == "privacy") {
            val context = androidx.compose.ui.platform.LocalContext.current
            LaunchedEffect(state.swVarNotice) {
                val url = if (state.swVarNotice == "terms") {
                    com.shallwe.host.SwHostConfig.swVarTermsUrl
                } else {
                    com.shallwe.host.SwHostConfig.swVarPrivacyUrl
                }
                context.swFuncOpenProfileLink(url)
                state = state.copy(swVarNotice = "")
            }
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
            swFuncFeedbackPage(
                mood = state.swVarRate.coerceIn(1, 5),
                type = state.swVarFeedbackType,
                body = state.swVarFeedback,
                email = state.swVarFeedbackEmail,
                onMood = { state = state.copy(swVarRate = it) },
                onType = { state = state.copy(swVarFeedbackType = it) },
                onBody = { state = state.copy(swVarFeedback = it.take(500)) },
                onEmail = { state = state.copy(swVarFeedbackEmail = it) },
                onClose = { state = state.copy(swVarFeedbackOpen = false) },
                onSubmit = { state = state.copy(swVarFeedbackOpen = false, swVarNotice = "Sending…") },
            )
        }
        if (state.swVarNotice == "Sending…") {
            LaunchedEffect(state.swVarFeedback, state.swVarFeedbackType, state.swVarRate) {
                val mood = listOf("Poor", "Fair", "Good", "Great", "Excellent").getOrElse(state.swVarRate - 1) { "Good" }
                val message = "[$mood] ${state.swVarFeedbackType}: ${state.swVarFeedback.trim()}"
                val result = profileUseCase.swFuncFeedback(message, state.swVarFeedbackEmail.trim())
                state = state.copy(
                    swVarNotice = if (result is SwActionResult.SwFailed) result.swVarMessage else "Thank you for your feedback",
                    swVarFeedback = "",
                )
            }
        }
        if (state.swVarAbout) {
            swFuncMessageSheet("${com.shallwe.host.SwHostConfig.swVarDisplayName} helps you meet people nearby, see who likes you, and start a Flash Chat.") {
                state = state.copy(swVarAbout = false)
            }
        }
        if (state.swVarNotice.isNotBlank() && state.swVarNotice != "Saving…" && state.swVarNotice != "Sending…" && state.swVarNotice != "terms" && state.swVarNotice != "privacy") {
            swFuncMessageSheet(state.swVarNotice) { state = state.copy(swVarNotice = "") }
        }
        if (state.swVarPayKind == SwRechargeType.VIP) {
            LaunchedEffect(state.swVarScenario) {
                val scenario = state.swVarScenario
                state = state.copy(swVarPayKind = "")
                navigator.goTo(SwScreen.Pay(SwRechargeType.VIP, scenario, "Profile"))
            }
        } else if (state.swVarPayKind.isNotBlank()) {
            swFuncPaySheet(
                kind = state.swVarPayKind,
                scenario = state.swVarScenario,
                entry = "Profile",
                payUseCase = payUseCase,
                dock = 88.dp,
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
private fun swFuncProfileHero(profile: SwProfileSnapshot, onRename: () -> Unit, onEdit: () -> Unit) {
    Column(
        Modifier
            .padding(20.dp)
            .fillMaxWidth()
            .clip(RoundedCornerShape(24.dp))
            .background(SwFitTokens.swVarGradient)
            .padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(Modifier.size(100.dp).clickable(onClick = onEdit), contentAlignment = Alignment.Center) {
            Box(
                Modifier
                    .size(100.dp)
                    .clip(CircleShape)
                    .background(Color.White)
                    .border(4.dp, Color.White.copy(alpha = 0.3f), CircleShape),
            ) {
                SwFitTokens.swFuncAvatar(profile.swVarAvatar, profile.swVarNickname, Modifier.fillMaxSize(), swVarCircle = true)
            }
            Box(
                Modifier
                    .align(Alignment.BottomEnd)
                    .size(28.dp)
                    .clip(CircleShape)
                    .background(SwFitTokens.swVarRose)
                    .border(2.dp, Color.White, CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                swFuncAccessGlyph(SwAccessMark.Pen, Color.White)
            }
        }
        Spacer(Modifier.height(16.dp))
        Row(Modifier.clickable(onClick = onRename), verticalAlignment = Alignment.CenterVertically) {
            SwFitTokens.swFuncText(
                profile.swVarNickname.ifBlank { "Aura" },
                TextStyle(color = Color.White, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 26.sp),
            )
            Spacer(Modifier.width(8.dp))
            Box(
                Modifier.size(28.dp).clip(RoundedCornerShape(8.dp)).background(Color.White.copy(alpha = 0.2f)),
                contentAlignment = Alignment.Center,
            ) { swFuncAccessGlyph(SwAccessMark.Pen, Color.White) }
        }
        Spacer(Modifier.height(8.dp))
        SwFitTokens.swFuncText(
            "Tap avatar to change photo",
            TextStyle(color = Color.White.copy(alpha = 0.8f), fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp),
        )
    }
}

@Composable
private fun swFuncAuraRow(title: String, subtitle: String, mark: SwAccessMark, tint: Color, onClick: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(SwFitTokens.swVarSurface)
            .border(1.dp, SwFitTokens.swVarDivider.copy(alpha = 0.2f), RoundedCornerShape(16.dp))
            .clickable(onClick = onClick)
            .padding(18.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            Modifier.size(42.dp).clip(RoundedCornerShape(12.dp)).background(tint.copy(alpha = 0.15f)),
            contentAlignment = Alignment.Center,
        ) { swFuncAccessGlyph(mark, tint) }
        Spacer(Modifier.width(16.dp))
        Column(Modifier.weight(1f)) {
            SwFitTokens.swFuncText(
                title,
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
            )
            Spacer(Modifier.height(2.dp))
            SwFitTokens.swFuncText(subtitle, TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 12.sp))
        }
        SwFitTokens.swFuncText("›", TextStyle(color = SwFitTokens.swVarMuted.copy(alpha = 0.5f), fontSize = 22.sp))
    }
}

@Composable
private fun swFuncIdentityCard(profile: SwProfileSnapshot, onOpenSelf: (String) -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(20.dp))
            .background(SwFitTokens.swVarSurface)
            .border(1.dp, SwFitTokens.swVarPinkSoft.copy(alpha = 0.45f), RoundedCornerShape(20.dp))
            .clickable { onOpenSelf(profile.swVarUserId) }
            .padding(16.dp),
        horizontalArrangement = Arrangement.spacedBy(16.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        SwFitTokens.swFuncAvatar(profile.swVarAvatar, profile.swVarNickname, Modifier.size(64.dp), swVarCircle = true)
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            SwFitTokens.swFuncText(
                profile.swVarNickname.ifBlank { "Wanderer" },
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 22.sp),
            )
            Box(
                Modifier
                    .clip(RoundedCornerShape(12.dp))
                    .background(SwFitTokens.swVarPink)
                    .padding(horizontal = 12.dp, vertical = 4.dp),
            ) {
                SwFitTokens.swFuncText(
                    if (profile.swVarVip) "Premium" else "Member",
                    TextStyle(color = SwFitTokens.swVarOnAccent, fontWeight = FontWeight.SemiBold, fontSize = 12.sp),
                )
            }
        }
    }
}

@Composable
private fun swFuncPremiumCard(title: String, detail: String, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Column(
        modifier
            .height(108.dp)
            .clip(RoundedCornerShape(20.dp))
            .background(SwFitTokens.swVarGradient)
            .clickable(onClick = onClick)
            .padding(14.dp),
        verticalArrangement = Arrangement.SpaceBetween,
    ) {
        SwFitTokens.swFuncText(
            title,
            TextStyle(color = Color.White, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 16.sp),
        )
        SwFitTokens.swFuncText(detail, TextStyle(color = Color.White.copy(alpha = 0.9f), fontSize = 12.sp))
    }
}

@Composable
private fun swFuncFlashCard(detail: String, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Column(
        modifier
            .height(108.dp)
            .clip(RoundedCornerShape(20.dp))
            .background(SwFitTokens.swVarSurface)
            .border(2.dp, SwFitTokens.swVarRose, RoundedCornerShape(20.dp))
            .clickable(onClick = onClick)
            .padding(14.dp),
        verticalArrangement = Arrangement.SpaceBetween,
    ) {
        SwFitTokens.swFuncText(
            "Flash Chat",
            TextStyle(color = SwFitTokens.swVarRose, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 16.sp),
        )
        SwFitTokens.swFuncText(detail, TextStyle(color = SwFitTokens.swVarInk, fontSize = 12.sp))
    }
}

private enum class SwAccessMark { Crown, Bolt, Pen, Eye, Comment, Shield, Info, Person }

private class SwAccessCell(
    val swVarLabel: String,
    val swVarMark: SwAccessMark,
    val swVarTint: Color,
    val swVarClick: () -> Unit,
)

@Composable
private fun swFuncAccessCell(cell: SwAccessCell, modifier: Modifier = Modifier) {
    Column(
        modifier
            .height(96.dp)
            .clip(RoundedCornerShape(18.dp))
            .background(SwFitTokens.swVarSurface.copy(alpha = 0.85f))
            .border(1.dp, cell.swVarTint.copy(alpha = 0.15f), RoundedCornerShape(18.dp))
            .clickable(onClick = cell.swVarClick)
            .padding(16.dp),
        verticalArrangement = Arrangement.Center,
    ) {
        Box(
            Modifier
                .size(36.dp)
                .clip(CircleShape)
                .background(cell.swVarTint.copy(alpha = 0.10f)),
            contentAlignment = Alignment.Center,
        ) {
            swFuncAccessGlyph(cell.swVarMark, cell.swVarTint)
        }
        Spacer(Modifier.height(8.dp))
        SwFitTokens.swFuncText(
            cell.swVarLabel,
            TextStyle(color = SwFitTokens.swVarInk, fontWeight = FontWeight.SemiBold, fontSize = 13.sp),
        )
    }
}

@Composable
private fun swFuncAccessGlyph(mark: SwAccessMark, color: Color) {
    Canvas(Modifier.size(16.dp)) {
        val stroke = Stroke(width = 1.6.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round)
        when (mark) {
            SwAccessMark.Crown -> drawPath(
                Path().apply {
                    moveTo(size.width * 0.12f, size.height * 0.74f)
                    lineTo(size.width * 0.12f, size.height * 0.36f)
                    lineTo(size.width * 0.32f, size.height * 0.54f)
                    lineTo(size.width * 0.50f, size.height * 0.18f)
                    lineTo(size.width * 0.68f, size.height * 0.54f)
                    lineTo(size.width * 0.88f, size.height * 0.36f)
                    lineTo(size.width * 0.88f, size.height * 0.74f)
                    close()
                },
                color,
            )
            SwAccessMark.Bolt -> drawPath(
                Path().apply {
                    moveTo(size.width * 0.58f, size.height * 0.06f)
                    lineTo(size.width * 0.18f, size.height * 0.54f)
                    lineTo(size.width * 0.46f, size.height * 0.54f)
                    lineTo(size.width * 0.38f, size.height * 0.94f)
                    lineTo(size.width * 0.82f, size.height * 0.40f)
                    lineTo(size.width * 0.52f, size.height * 0.40f)
                    close()
                },
                color,
            )
            SwAccessMark.Pen -> {
                drawLine(color, Offset(size.width * 0.22f, size.height * 0.78f), Offset(size.width * 0.78f, size.height * 0.22f), stroke.width, StrokeCap.Round)
                drawLine(color, Offset(size.width * 0.62f, size.height * 0.16f), Offset(size.width * 0.84f, size.height * 0.38f), stroke.width, StrokeCap.Round)
            }
            SwAccessMark.Eye -> {
                drawPath(
                    Path().apply {
                        moveTo(size.width * 0.06f, size.height * 0.50f)
                        cubicTo(size.width * 0.22f, size.height * 0.22f, size.width * 0.78f, size.height * 0.22f, size.width * 0.94f, size.height * 0.50f)
                        cubicTo(size.width * 0.78f, size.height * 0.78f, size.width * 0.22f, size.height * 0.78f, size.width * 0.06f, size.height * 0.50f)
                        close()
                    },
                    color,
                    style = stroke,
                )
                drawCircle(color, radius = size.minDimension * 0.12f, center = center)
            }
            SwAccessMark.Comment -> drawPath(
                Path().apply {
                    moveTo(size.width * 0.12f, size.height * 0.18f)
                    lineTo(size.width * 0.88f, size.height * 0.18f)
                    lineTo(size.width * 0.88f, size.height * 0.62f)
                    lineTo(size.width * 0.42f, size.height * 0.62f)
                    lineTo(size.width * 0.18f, size.height * 0.86f)
                    lineTo(size.width * 0.22f, size.height * 0.62f)
                    lineTo(size.width * 0.12f, size.height * 0.62f)
                    close()
                },
                color,
            )
            SwAccessMark.Shield -> drawPath(
                Path().apply {
                    moveTo(size.width * 0.50f, size.height * 0.08f)
                    lineTo(size.width * 0.86f, size.height * 0.24f)
                    lineTo(size.width * 0.86f, size.height * 0.48f)
                    cubicTo(size.width * 0.86f, size.height * 0.74f, size.width * 0.68f, size.height * 0.88f, size.width * 0.50f, size.height * 0.94f)
                    cubicTo(size.width * 0.32f, size.height * 0.88f, size.width * 0.14f, size.height * 0.74f, size.width * 0.14f, size.height * 0.48f)
                    lineTo(size.width * 0.14f, size.height * 0.24f)
                    close()
                },
                color,
            )
            SwAccessMark.Info -> {
                drawCircle(color, radius = size.minDimension * 0.42f, style = stroke)
                drawCircle(color, radius = size.minDimension * 0.07f, center = Offset(center.x, size.height * 0.32f))
                drawLine(color, Offset(center.x, size.height * 0.46f), Offset(center.x, size.height * 0.74f), stroke.width, StrokeCap.Round)
            }
            SwAccessMark.Person -> {
                drawCircle(color, radius = size.minDimension * 0.16f, center = Offset(center.x, size.height * 0.30f))
                drawPath(
                    Path().apply {
                        moveTo(size.width * 0.16f, size.height * 0.88f)
                        cubicTo(size.width * 0.18f, size.height * 0.58f, size.width * 0.82f, size.height * 0.58f, size.width * 0.84f, size.height * 0.88f)
                        close()
                    },
                    color,
                )
            }
        }
    }
}

@Composable
private fun swFuncSoulDivider() {
    Box(
        Modifier
            .padding(start = 16.dp, end = 16.dp)
            .fillMaxWidth()
            .height(1.dp)
            .background(SwFitTokens.swVarDivider),
    )
}

@Composable
private fun swFuncSoulRow(title: String, trailing: String = "", onClick: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 16.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        SwFitTokens.swFuncText(
            title,
            TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 15.sp),
        )
        Spacer(Modifier.weight(1f))
        if (trailing.isNotBlank()) {
            SwFitTokens.swFuncText(trailing, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 13.sp))
            Spacer(Modifier.width(8.dp))
        }
        SwFitTokens.swFuncText("›", TextStyle(color = SwFitTokens.swVarMuted, fontSize = 18.sp))
    }
}

@Composable
private fun swFuncFeedbackPage(
    mood: Int,
    type: String,
    body: String,
    email: String,
    onMood: (Int) -> Unit,
    onType: (String) -> Unit,
    onBody: (String) -> Unit,
    onEmail: (String) -> Unit,
    onClose: () -> Unit,
    onSubmit: () -> Unit,
) {
    val moods = listOf("😢" to "Poor", "😕" to "Fair", "😐" to "Good", "😊" to "Great", "😍" to "Excellent")
    val types = listOf("Suggestion", "Bug Report", "Feature Request", "Compliment", "Other")
    Column(Modifier.fillMaxSize().background(SwFitTokens.swVarBackdrop)) {
        swFuncPageHeader("Feedback", onClose)
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Box(
                Modifier.size(60.dp).clip(RoundedCornerShape(18.dp)).background(SwFitTokens.swVarGradient),
                contentAlignment = Alignment.Center,
            ) {
                SwFitTokens.swFuncText("✎", TextStyle(color = Color.White, fontSize = 24.sp))
            }
            SwFitTokens.swFuncText(
                "We'd love to hear from you!",
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 20.sp),
            )
            SwFitTokens.swFuncText(
                "Your feedback helps us improve ${com.shallwe.host.SwHostConfig.swVarDisplayName}.",
                TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp),
            )
            SwFitTokens.swFuncText(
                "How do you feel about ${com.shallwe.host.SwHostConfig.swVarDisplayName}?",
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
            )
            Row(Modifier.fillMaxWidth().swFuncGlass().padding(12.dp), horizontalArrangement = Arrangement.SpaceEvenly) {
                moods.forEachIndexed { index, pair ->
                    val selected = mood == index + 1
                    Column(
                        Modifier
                            .clip(RoundedCornerShape(15.dp))
                            .background(if (selected) SwFitTokens.swVarRose else SwFitTokens.swVarCardRaised)
                            .clickable { onMood(index + 1) }
                            .padding(8.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        SwFitTokens.swFuncText(pair.first, TextStyle(fontSize = if (selected) 28.sp else 24.sp))
                        SwFitTokens.swFuncText(pair.second, TextStyle(color = if (selected) Color.White else SwFitTokens.swVarFaint, fontSize = 10.sp))
                    }
                }
            }
            SwFitTokens.swFuncText(
                "Feedback Type",
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
            )
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                types.take(3).forEach { item ->
                    val selected = item == type
                    Box(
                        Modifier
                            .clip(RoundedCornerShape(20.dp))
                            .background(if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarCard)
                            .clickable { onType(item) }
                            .padding(horizontal = 12.dp, vertical = 8.dp),
                    ) {
                        SwFitTokens.swFuncText(item, TextStyle(color = if (selected) Color.White else SwFitTokens.swVarMuted, fontSize = 12.sp))
                    }
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                types.drop(3).forEach { item ->
                    val selected = item == type
                    Box(
                        Modifier
                            .clip(RoundedCornerShape(20.dp))
                            .background(if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarCard)
                            .clickable { onType(item) }
                            .padding(horizontal = 12.dp, vertical = 8.dp),
                    ) {
                        SwFitTokens.swFuncText(item, TextStyle(color = if (selected) Color.White else SwFitTokens.swVarMuted, fontSize = 12.sp))
                    }
                }
            }
            SwFitTokens.swFuncField(body, "Tell us more") { onBody(it) }
            SwFitTokens.swFuncField(email, "Contact email") { onEmail(it) }
            SwFitTokens.swFuncButton("Submit", enabled = body.isNotBlank(), onClick = onSubmit)
        }
    }
}

private fun android.content.Context.swFuncOpenProfileLink(url: String) {
    runCatching { startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url))) }
}
