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
import com.shallwe.domain.social.SwActionResult
import com.shallwe.domain.social.SwProfileSnapshot
import com.shallwe.domain.social.SwPayUseCase
import com.shallwe.domain.social.SwProfileUseCase
import com.shallwe.net.ext.SwRechargeType
import com.shallwe.ui.social.swFuncMessageSheet
import com.shallwe.ui.social.swFuncPaySheet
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
    var state by rememberSaveable { mutableStateOf(SwProfileUiState()) }
    var reload by rememberSaveable { mutableStateOf(0) }
    LaunchedEffect(reload) {
        val profile = profileUseCase.swFuncLoad()
        state = state.copy(swVarProfile = profile, swVarNickname = profile.swVarNickname)
    }
    Box(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        val profile = state.swVarProfile
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(start = 24.dp, top = 18.dp, end = 24.dp, bottom = 24.dp),
        ) {
            swFuncProfileHeader(profile, onOpenSelf, onEdit)
            Spacer(Modifier.height(24.dp))
            swFuncSectionTitle("Assets")
            Spacer(Modifier.height(12.dp))
            swFuncAssetCard("Visitors", profile.swVarVisitorCount.toString(), Modifier.fillMaxWidth(), onOpenVisitors)
            Spacer(Modifier.height(12.dp))
            swFuncFlashRechargeCard(profile.swVarFlashCount) {
                state = state.copy(
                    swVarPayKind = if (profile.swVarVip) SwRechargeType.FLC else SwRechargeType.VIP,
                    swVarScenario = "profile_fc",
                )
            }
            Spacer(Modifier.height(24.dp))
            swFuncSectionTitle("Profile")
            Spacer(Modifier.height(12.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                swFuncArchiveCard("Age", profile.swVarAge.ifBlank { "Add" }, Modifier.weight(1f), onEdit)
                swFuncArchiveCard("City", profile.swVarCity.ifBlank { "Add" }, Modifier.weight(1f), onEdit)
            }
            Spacer(Modifier.height(12.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                swFuncArchiveCard("Looking For", profile.swVarAim.ifBlank { "Add" }, Modifier.weight(1f), onEdit)
                swFuncArchiveCard("About", profile.swVarSign.ifBlank { "Add" }, Modifier.weight(1f), onEdit)
            }
            val covers = profile.swVarCovers.filter { it.isNotBlank() }
            if (covers.isNotEmpty()) {
                Spacer(Modifier.height(24.dp))
                swFuncSectionTitle("Photos")
                Spacer(Modifier.height(12.dp))
                Row(
                    Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    covers.take(4).forEach { url ->
                        swFuncPhotoCard(url, profile.swVarNickname) { onOpenSelf(profile.swVarUserId) }
                    }
                }
            }
            Spacer(Modifier.height(24.dp))
            swFuncSectionTitle("Local Data & Settings")
            Spacer(Modifier.height(12.dp))
            swFuncSettingsGroup(
                items = listOf(
                    SwSettingRow("About App") { state = state.copy(swVarAbout = true) },
                    SwSettingRow("Feedback") { state = state.copy(swVarFeedbackOpen = true) },
                    SwSettingRow("Rate Us") { state = state.copy(swVarRate = 1) },
                    SwSettingRow(
                        title = if (profile.swVarVip) "Premium" else "Get Premium",
                        action = if (profile.swVarVip) profile.swVarVipExpire.ifBlank { "Renew" } else "Get",
                        actionColor = SwFitTokens.swVarPink,
                    ) {
                        state = state.copy(swVarPayKind = SwRechargeType.VIP, swVarScenario = "profile_vip")
                    },
                    SwSettingRow("Settings", onClick = onOpenSettings),
                ),
            )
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
                SwFitTokens.swFuncTitle("Rate ${com.shallwe.host.SwHostConfig.swVarDisplayName}", 22)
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
                            SwFitTokens.swFuncText("★", TextStyle(color = SwFitTokens.swVarStar, fontSize = 28.sp))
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
            swFuncMessageSheet("${com.shallwe.host.SwHostConfig.swVarDisplayName} helps you meet people, see who likes you, and start a Flash Chat.") {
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

private data class SwSettingRow(
    val title: String,
    val action: String = "",
    val actionColor: Color = SwFitTokens.swVarMuted,
    val onClick: () -> Unit,
)

@Composable
private fun swFuncProfileHeader(profile: SwProfileSnapshot, onOpenSelf: (String) -> Unit, onEdit: () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Row(
            Modifier.weight(1f).clickable { onOpenSelf(profile.swVarUserId) },
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                Modifier
                    .size(64.dp)
                    .clip(CircleShape)
                    .border(2.dp, SwFitTokens.swVarPink, CircleShape)
                    .padding(2.dp),
            ) {
                SwFitTokens.swFuncAvatar(profile.swVarAvatar, profile.swVarNickname, Modifier.fillMaxSize(), swVarCircle = true)
            }
            Spacer(Modifier.width(16.dp))
            SwFitTokens.swFuncText(
                profile.swVarNickname.ifBlank { "You" },
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 28.sp),
            )
        }
        Spacer(Modifier.width(12.dp))
        Box(
            Modifier
                .size(40.dp)
                .shadow(8.dp, CircleShape, ambientColor = Color.Black.copy(alpha = 0.18f), spotColor = Color.Black.copy(alpha = 0.18f))
                .clip(CircleShape)
                .background(SwFitTokens.swVarPink)
                .clickable(onClick = onEdit),
            contentAlignment = Alignment.Center,
        ) {
            Canvas(Modifier.size(18.dp)) {
                val ink = SwFitTokens.swVarOnAccent
                val stroke = Stroke(width = 1.6.dp.toPx(), cap = StrokeCap.Round)
                drawLine(ink, Offset(size.width * 0.22f, size.height * 0.72f), Offset(size.width * 0.72f, size.height * 0.22f), stroke.width, StrokeCap.Round)
                drawLine(ink, Offset(size.width * 0.62f, size.height * 0.16f), Offset(size.width * 0.84f, size.height * 0.38f), stroke.width, StrokeCap.Round)
            }
        }
    }
}

@Composable
private fun swFuncSectionTitle(title: String) {
    Box(Modifier.height(32.dp), contentAlignment = Alignment.CenterStart) {
        SwFitTokens.swFuncText(
            title,
            TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 24.sp),
        )
    }
}

@Composable
private fun swFuncAssetCard(title: String, value: String, modifier: Modifier, onClick: () -> Unit) {
    Row(
        modifier
            .shadow(8.dp, RoundedCornerShape(12.dp), ambientColor = Color.Black.copy(alpha = 0.22f), spotColor = Color.Black.copy(alpha = 0.22f))
            .clip(RoundedCornerShape(12.dp))
            .background(SwFitTokens.swVarCard)
            .clickable(onClick = onClick)
            .padding(12.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Box(Modifier.size(22.dp), contentAlignment = Alignment.Center) {
            Canvas(Modifier.size(16.dp)) {
                drawCircle(SwFitTokens.swVarPink, radius = size.minDimension * 0.28f)
            }
        }
        Column {
            SwFitTokens.swFuncText(title, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 12.sp))
            Spacer(Modifier.height(4.dp))
            SwFitTokens.swFuncText(
                value,
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 20.sp),
            )
        }
    }
}

@Composable
private fun swFuncArchiveCard(title: String, value: String, modifier: Modifier, onClick: () -> Unit) {
    Row(
        modifier
            .height(68.dp)
            .clip(RoundedCornerShape(12.dp))
            .background(SwFitTokens.swVarPink)
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.SpaceBetween) {
            SwFitTokens.swFuncText(title, TextStyle(color = SwFitTokens.swVarArchiveTitle, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Medium, fontSize = 13.sp))
            SwFitTokens.swFuncText(
                value,
                TextStyle(color = SwFitTokens.swVarOnAccent, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 15.sp),
            )
        }
        swFuncSmallChevron(SwFitTokens.swVarArchiveTitle)
    }
}

@Composable
private fun swFuncFlashRechargeCard(count: Int, onClick: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .height(68.dp)
            .clip(RoundedCornerShape(12.dp))
            .background(SwFitTokens.swVarPink)
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.SpaceBetween) {
            SwFitTokens.swFuncText(
                "Flash Chat",
                TextStyle(color = SwFitTokens.swVarArchiveTitle, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Medium, fontSize = 13.sp),
            )
            SwFitTokens.swFuncText(
                "$count left",
                TextStyle(color = SwFitTokens.swVarOnAccent, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 15.sp),
            )
        }
        SwFitTokens.swFuncText(
            "Recharge",
            TextStyle(color = SwFitTokens.swVarOnAccent, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 15.sp),
        )
        Spacer(Modifier.width(8.dp))
        swFuncSmallChevron(SwFitTokens.swVarArchiveTitle)
    }
}

@Composable
private fun swFuncPhotoCard(url: String, name: String, onClick: () -> Unit) {
    Column(
        Modifier
            .width(104.dp)
            .shadow(8.dp, RoundedCornerShape(12.dp), ambientColor = Color.Black.copy(alpha = 0.22f), spotColor = Color.Black.copy(alpha = 0.22f))
            .clip(RoundedCornerShape(12.dp))
            .background(SwFitTokens.swVarCard)
            .clickable(onClick = onClick),
    ) {
        AsyncImage(
            model = url,
            contentDescription = name,
            contentScale = ContentScale.Crop,
            alignment = Alignment.TopCenter,
            modifier = Modifier.fillMaxWidth().height(78.dp),
        )
        Column(Modifier.padding(8.dp)) {
            SwFitTokens.swFuncText(name.ifBlank { "You" }, TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 14.sp))
            SwFitTokens.swFuncText("Profile", TextStyle(color = SwFitTokens.swVarMuted, fontSize = 12.sp))
        }
    }
}

@Composable
private fun swFuncSettingsGroup(items: List<SwSettingRow>) {
    Column(
        Modifier
            .fillMaxWidth()
            .shadow(12.dp, RoundedCornerShape(16.dp), ambientColor = Color.Black.copy(alpha = 0.24f), spotColor = Color.Black.copy(alpha = 0.24f))
            .clip(RoundedCornerShape(16.dp))
            .background(SwFitTokens.swVarCard),
    ) {
        items.forEachIndexed { index, item ->
            Row(
                Modifier.fillMaxWidth().height(48.dp).clickable(onClick = item.onClick).padding(horizontal = 16.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                SwFitTokens.swFuncText(
                    item.title,
                    TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Medium, fontSize = 16.sp),
                )
                Spacer(Modifier.weight(1f))
                if (item.action.isNotBlank()) {
                    SwFitTokens.swFuncText(item.action, TextStyle(color = item.actionColor, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Medium, fontSize = 14.sp))
                } else {
                    swFuncSmallChevron(SwFitTokens.swVarFaint)
                }
            }
            if (index < items.lastIndex) {
                Box(Modifier.fillMaxWidth().height(1.dp).background(SwFitTokens.swVarDivider))
            }
        }
    }
}

@Composable
private fun swFuncSmallChevron(color: Color) {
    Canvas(Modifier.size(16.dp)) {
        val stroke = Stroke(width = 1.6.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round)
        val path = Path().apply {
            moveTo(size.width * 0.34f, size.height * 0.2f)
            lineTo(size.width * 0.66f, size.height * 0.5f)
            lineTo(size.width * 0.34f, size.height * 0.8f)
        }
        drawPath(path, color, style = stroke)
    }
}
