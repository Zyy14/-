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
    val scroll = rememberScrollState()
    val collapsed = scroll.value > 36
    Box(Modifier.fillMaxSize().background(SwFitTokens.swVarProfilePage)) {
        val profile = state.swVarProfile
        Column(Modifier.fillMaxSize()) {
            swFuncStylorHeader(profile, collapsed) { navigator.goTo(SwScreen.Edit) }
            Column(
                Modifier
                    .weight(1f)
                    .verticalScroll(scroll)
                    .padding(start = 16.dp, end = 16.dp, bottom = 108.dp),
            ) {
                Spacer(Modifier.height(16.dp))
                swFuncStatsCard(profile.swVarVisitorCount)
                Spacer(Modifier.height(16.dp))
                swFuncSettingsCard(
                    listOf(
                        SwSettingsLine("Premium", SwAccessMark.Crown) {
                            state = state.copy(swVarPayKind = SwRechargeType.VIP, swVarScenario = "profile_vip")
                        },
                        SwSettingsLine("Flash Chat", SwAccessMark.Bolt) {
                            state = state.copy(swVarPayKind = SwRechargeType.FLC, swVarScenario = "profile_fc")
                        },
                        SwSettingsLine("Edit", SwAccessMark.Pen) { navigator.goTo(SwScreen.Edit) },
                        SwSettingsLine("Visitors", SwAccessMark.Eye) { navigator.goTo(SwScreen.Visitors) },
                        SwSettingsLine("Feedback", SwAccessMark.Comment) { state = state.copy(swVarFeedbackOpen = true) },
                        SwSettingsLine("About", SwAccessMark.Info) { state = state.copy(swVarAbout = true) },
                        SwSettingsLine("Privacy Policy", SwAccessMark.Shield) { state = state.copy(swVarNotice = "privacy") },
                        SwSettingsLine("Account", SwAccessMark.Person) { navigator.goTo(SwScreen.Settings) },
                    ),
                )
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

private data class SwSettingsLine(val title: String, val mark: SwAccessMark, val onClick: () -> Unit)

@Composable
private fun swFuncStylorHeader(profile: SwProfileSnapshot, collapsed: Boolean, onOpen: () -> Unit) {
    val avatar = if (collapsed) 40.dp else 48.dp
    Row(
        Modifier
            .fillMaxWidth()
            .background(Color.White)
            .padding(start = 24.dp, top = 12.dp, end = 24.dp, bottom = 12.dp)
            .clickable(onClick = onOpen),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        SwFitTokens.swFuncAvatar(profile.swVarAvatar, profile.swVarNickname, Modifier.size(avatar), swVarCircle = true)
        Spacer(Modifier.width(8.dp))
        Column {
            Box(
                Modifier
                    .width(48.dp)
                    .height(24.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(SwFitTokens.swVarSuccess),
                contentAlignment = Alignment.Center,
            ) {
                SwFitTokens.swFuncText(
                    "Active",
                    TextStyle(color = Color.White, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Medium, fontSize = 12.sp),
                )
            }
            if (!collapsed) {
                Spacer(Modifier.height(4.dp))
                SwFitTokens.swFuncText(
                    profile.swVarNickname.ifBlank { "You" },
                    TextStyle(color = SwFitTokens.swVarProfileInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 14.sp),
                )
            }
        }
    }
}

@Composable
private fun swFuncStatsCard(visits: Int) {
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(Color.White)
            .padding(horizontal = 24.dp, vertical = 16.dp),
    ) {
        swFuncMetric("Recent visits", visits.toString())
    }
}

@Composable
private fun swFuncMetric(title: String, value: String) {
    Column {
        SwFitTokens.swFuncText(
            title,
            TextStyle(color = SwFitTokens.swVarProfileMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp),
        )
        Spacer(Modifier.height(4.dp))
        SwFitTokens.swFuncText(
            value,
            TextStyle(color = SwFitTokens.swVarProfileInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 20.sp),
        )
    }
}

@Composable
private fun swFuncSettingsCard(lines: List<SwSettingsLine>) {
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(Color.White),
    ) {
        lines.forEachIndexed { index, line ->
            Row(
                Modifier
                    .fillMaxWidth()
                    .clickable(onClick = line.onClick)
                    .padding(horizontal = 16.dp, vertical = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    Modifier
                        .size(28.dp)
                        .clip(CircleShape)
                        .background(SwFitTokens.swVarPanel),
                    contentAlignment = Alignment.Center,
                ) {
                    swFuncAccessGlyph(line.mark, SwFitTokens.swVarPink)
                }
                Spacer(Modifier.width(12.dp))
                SwFitTokens.swFuncText(
                    line.title,
                    TextStyle(color = SwFitTokens.swVarProfileInk, fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp),
                )
                Spacer(Modifier.weight(1f))
                Canvas(Modifier.size(14.dp)) {
                    val stroke = androidx.compose.ui.graphics.drawscope.Stroke(width = 1.6.dp.toPx(), cap = androidx.compose.ui.graphics.StrokeCap.Round)
                    val path = androidx.compose.ui.graphics.Path().apply {
                        moveTo(size.width * 0.32f, size.height * 0.16f)
                        lineTo(size.width * 0.68f, size.height * 0.50f)
                        lineTo(size.width * 0.32f, size.height * 0.84f)
                    }
                    drawPath(path, SwFitTokens.swVarProfileMuted, style = stroke)
                }
            }
            if (index != lines.lastIndex) {
                Box(Modifier.padding(horizontal = 16.dp).fillMaxWidth().height(1.dp).background(SwFitTokens.swVarProfileLine))
            }
        }
    }
}


private enum class SwAccessMark { Crown, Bolt, Pen, Eye, Comment, Shield, Info, Person }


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
