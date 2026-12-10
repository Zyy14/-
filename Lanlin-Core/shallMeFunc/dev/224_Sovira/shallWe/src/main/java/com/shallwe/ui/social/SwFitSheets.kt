package com.shallwe.ui.social

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.border
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.text.BasicText
import android.content.ClipData
import android.content.ClipboardManager
import com.shallwe.domain.social.SwActionResult
import com.shallwe.domain.social.SwAppUpdate
import com.shallwe.domain.social.SwPayCatalog
import com.shallwe.domain.social.SwPayChannel
import com.shallwe.domain.social.SwPayUseCase
import com.shallwe.domain.social.SwPersonCard
import com.shallwe.domain.social.SwPrivilege
import com.shallwe.domain.social.SwProductOffer
import com.shallwe.domain.social.SwReportReason
import com.shallwe.net.SwNetCode
import com.shallwe.di.SwInject
import com.shallwe.net.ext.SwRechargeType
import com.shallwe.ui.shell.SwNavigator
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncPageHeader
import com.shallwe.ui.token.swFuncGlass
import com.shallwe.ui.token.swFuncLoading
import kotlinx.coroutines.launch

internal fun Context.swFuncFindActivity(): Activity? {
    var current: Context = this
    while (current is ContextWrapper) {
        if (current is Activity) return current
        current = current.baseContext
    }
    return null
}

internal fun Context.swFuncCopy(text: String) {
    val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
    clipboard.setPrimaryClip(ClipData.newPlainText("shallwe", text))
}

internal const val SW_SERVICE_EMAIL = "service@shallwe-app.com"

internal fun swFuncPayKind(code: Int, vip: Boolean): String {
    if (!vip) return SwRechargeType.VIP
    return when (code) {
        SwNetCode.FLASHCHAT_LIMIT -> SwRechargeType.FLC
        SwNetCode.WLM_LIMIT -> SwRechargeType.WLM
        SwNetCode.PRIVATE_PHOTO_LIMIT -> SwRechargeType.PP
        SwNetCode.PRIVATE_VIDEO_LIMIT -> SwRechargeType.PV
        else -> SwRechargeType.VIP
    }
}

internal fun Context.swFuncOpenLink(url: String) {
    runCatching { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) }
}

@Composable
internal fun swFuncScrim(onDismiss: (() -> Unit)? = null, content: @Composable () -> Unit) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(SwFitTokens.swVarScrim)
            .then(if (onDismiss != null) Modifier.clickable(onClick = onDismiss) else Modifier),
        contentAlignment = Alignment.BottomCenter,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(topStart = 32.dp, topEnd = 32.dp))
                .background(SwFitTokens.swVarPanel)
                .padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            content()
        }
    }
}

@Composable
internal fun swFuncAgreementSheet(onAgree: () -> Unit) {
    val context = LocalContext.current
    var checked by remember { mutableStateOf(false) }
    Box(Modifier.fillMaxSize().background(SwFitTokens.swVarBackdrop), contentAlignment = Alignment.Center) {
        Column(
            Modifier
                .padding(24.dp)
                .fillMaxWidth()
                .clip(RoundedCornerShape(24.dp))
                .background(SwFitTokens.swVarPanel)
                .border(1.5.dp, Color.White.copy(alpha = 0.28f), RoundedCornerShape(24.dp))
                .padding(24.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Box(
                Modifier.size(72.dp).clip(CircleShape).background(SwFitTokens.swVarGradient),
                contentAlignment = Alignment.Center,
            ) {
                SwFitTokens.swFuncText("♥", TextStyle(color = Color.White, fontSize = 32.sp))
            }
            SwFitTokens.swFuncText(
                "Welcome to ${com.shallwe.host.SwHostConfig.swVarDisplayName}",
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 24.sp),
            )
            val copy = buildAnnotatedString {
                append("Before you start, please read and agree to our ")
                withStyle(SpanStyle(color = SwFitTokens.swVarPink, fontWeight = FontWeight.SemiBold)) { append("Privacy Policy") }
                append(" and ")
                withStyle(SpanStyle(color = SwFitTokens.swVarPink, fontWeight = FontWeight.SemiBold)) { append("Terms of Service") }
                append(".")
            }
            BasicText(copy, style = TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp, lineHeight = 20.sp))
            Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                Box(Modifier.clickable { context.swFuncOpenLink(com.shallwe.host.SwHostConfig.swVarPrivacyUrl) }) {
                    SwFitTokens.swFuncText("Privacy Policy", TextStyle(color = SwFitTokens.swVarPink, fontSize = 13.sp))
                }
                Box(Modifier.clickable { context.swFuncOpenLink(com.shallwe.host.SwHostConfig.swVarTermsUrl) }) {
                    SwFitTokens.swFuncText("Terms of Service", TextStyle(color = SwFitTokens.swVarPink, fontSize = 13.sp))
                }
            }
            Row(
                Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .background(SwFitTokens.swVarCard)
                    .border(2.dp, if (checked) SwFitTokens.swVarPink else SwFitTokens.swVarLine, RoundedCornerShape(16.dp))
                    .clickable { checked = !checked }
                    .padding(16.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Box(
                    Modifier
                        .size(24.dp)
                        .clip(RoundedCornerShape(6.dp))
                        .background(if (checked) SwFitTokens.swVarPink else Color.Transparent)
                        .border(2.dp, if (checked) Color.Transparent else SwFitTokens.swVarMuted, RoundedCornerShape(6.dp)),
                    contentAlignment = Alignment.Center,
                ) {
                    if (checked) SwFitTokens.swFuncText("✓", TextStyle(color = Color.White, fontSize = 14.sp))
                }
                SwFitTokens.swFuncText(
                    "I have read and agree to the Privacy Policy and Terms of Service",
                    TextStyle(color = SwFitTokens.swVarInk, fontSize = 14.sp),
                )
            }
            SwFitTokens.swFuncButton("Continue", enabled = checked, onClick = onAgree)
        }
    }
}

@Composable
internal fun swFuncMessageSheet(text: String, onDismiss: () -> Unit) {
    swFuncScrim(onDismiss) {
        SwFitTokens.swFuncText(text, TextStyle(color = SwFitTokens.swVarInk, fontSize = 16.sp))
        SwFitTokens.swFuncButton("OK", onClick = onDismiss)
    }
}

@Composable
internal fun swFuncConnectingSheet(
    mine: String,
    target: String,
    mineName: String = "You",
    targetName: String = "Them",
    targetMeta: String = "",
    onLater: () -> Unit,
    onChat: () -> Unit,
) {
    val body = "Hear's 1 Free Flash Chat —— message anyone directly, no match needed!"
    Column(
        Modifier
            .fillMaxSize()
            .background(SwFitTokens.swVarBackdrop)
            .statusBarsPadding()
            .padding(horizontal = 20.dp, vertical = 16.dp),
    ) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            SwFitTokens.swFuncText(
                "Link",
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.ExtraBold, fontSize = 28.sp),
            )
            Box(Modifier.clickable(onClick = onLater).padding(8.dp)) {
                SwFitTokens.swFuncText("Close", TextStyle(color = SwFitTokens.swVarPink, fontWeight = FontWeight.SemiBold, fontSize = 14.sp))
            }
        }
        Spacer(Modifier.height(8.dp))
        Box(
            Modifier
                .fillMaxWidth()
                .height(6.dp)
                .clip(RoundedCornerShape(3.dp))
                .background(SwFitTokens.swVarPinkSoft),
        ) {
            Box(
                Modifier
                    .fillMaxHeight()
                    .fillMaxWidth(0.42f)
                    .background(SwFitTokens.swVarGradient),
            )
        }
        Spacer(Modifier.height(28.dp))
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            swFuncLinkPortrait(mine, mineName, Modifier.weight(1f))
            swFuncLinkPortrait(target, targetName, Modifier.weight(1f))
        }
        Spacer(Modifier.height(16.dp))
        SwFitTokens.swFuncText(
            "$mineName  →  $targetName",
            TextStyle(color = SwFitTokens.swVarViolet, fontWeight = FontWeight.SemiBold, fontSize = 14.sp),
        )
        if (targetMeta.isNotBlank()) {
            SwFitTokens.swFuncText(targetMeta, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 13.sp))
        }
        Spacer(Modifier.height(12.dp))
        BasicText(
            text = body,
            modifier = Modifier.fillMaxWidth(),
            style = TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 16.sp, lineHeight = 22.sp),
        )
        Spacer(Modifier.weight(1f))
        SwFitTokens.swFuncButton("Start Dating Now", onClick = onChat)
        Spacer(Modifier.height(10.dp))
        SwFitTokens.swFuncSecondaryButton("Maybe Later", onClick = onLater)
    }
}

@Composable
private fun swFuncLinkPortrait(photo: String, name: String, modifier: Modifier = Modifier) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Box(
            Modifier
                .fillMaxWidth()
                .height(160.dp)
                .clip(RoundedCornerShape(16.dp))
                .background(SwFitTokens.swVarCardRaised),
        ) {
            if (photo.isNotBlank()) {
                AsyncImage(
                    model = photo,
                    contentDescription = name,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize(),
                )
            }
        }
        SwFitTokens.swFuncText(
            name,
            TextStyle(color = SwFitTokens.swVarInk, fontWeight = FontWeight.Bold, fontSize = 15.sp, textAlign = TextAlign.Center),
        )
    }
}

private val SW_FLASH_ROW_A = listOf(
    "You look amazing in your profile picture.",
    "Hey~ How’s it going?",
    "You are gorgeous！",
    "Hello stranger！",
    "Hey! What brings you here?",
    "Hey! Funny Meeting you here.",
)

private val SW_FLASH_ROW_B = listOf(
    "Good to see you!",
    "Howdy!",
    "Heyyy!",
    "Whassup?",
    "Will u catch me If I'm fallen for u? 😍",
    "Hey, we're so close in distance!",
)

@Composable
internal fun swFuncFlashSheet(card: SwPersonCard, mine: String, onClose: () -> Unit, onSend: (String) -> Unit) {
    var picked by remember { mutableStateOf(SW_FLASH_ROW_A[1]) }
    val cover = card.swVarCover.ifBlank { card.swVarAvatar }
    val facts = listOfNotNull(
        card.swVarAge.takeIf { it > 0 }?.toString(),
        if (card.swVarOnline) "Online" else null,
        card.swVarDistance.takeIf { it.isNotBlank() },
    ).joinToString(" · ")
    Box(Modifier.fillMaxSize().background(Color.Black).clickable(onClick = {})) {
        if (cover.isNotBlank()) {
            AsyncImage(
                model = cover,
                contentDescription = card.swVarNickname,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        }
        Box(Modifier.align(Alignment.TopEnd).padding(16.dp).clickable(onClick = onClose)) {
            SwFitTokens.swFuncText("Close", TextStyle(color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 14.sp))
        }
        Column(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp))
                .background(SwFitTokens.swVarSurface)
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                SwFitTokens.swFuncAvatar(mine, "You", Modifier.size(64.dp), swVarCircle = true)
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    SwFitTokens.swFuncText(
                        card.swVarNickname.ifBlank { "Nearby" },
                        TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 22.sp),
                    )
                    if (facts.isNotBlank()) {
                        SwFitTokens.swFuncText(facts, TextStyle(color = SwFitTokens.swVarRose, fontSize = 13.sp))
                    }
                }
            }
            swFuncFlashLineRow(SW_FLASH_ROW_A, picked) { picked = it }
            swFuncFlashLineRow(SW_FLASH_ROW_B, picked) { picked = it }
            SwFitTokens.swFuncButton("Start Flash Chat Now") { onSend(picked) }
        }
    }
}

@Composable
private fun swFuncFlashLineRow(lines: List<String>, picked: String, onPick: (String) -> Unit) {
    Row(
        Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        lines.forEach { line ->
            val selected = line == picked
            Box(
                Modifier
                    .width(168.dp)
                    .height(36.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(if (selected) SwFitTokens.swVarRose else SwFitTokens.swVarCanvas)
                    .border(1.dp, SwFitTokens.swVarRose, RoundedCornerShape(14.dp))
                    .clickable { onPick(line) }
                    .padding(horizontal = 10.dp),
                contentAlignment = Alignment.CenterStart,
            ) {
                BasicText(
                    text = line,
                    modifier = Modifier.fillMaxWidth(),
                    maxLines = 1,
                    softWrap = false,
                    overflow = TextOverflow.Ellipsis,
                    style = TextStyle(
                        color = if (selected) SwFitTokens.swVarOnAccent else SwFitTokens.swVarInk,
                        fontFamily = SwFitTokens.swVarFont,
                        fontSize = 12.sp,
                        lineHeight = 16.sp,
                    ),
                )
            }
        }
    }
}

@Composable
fun SwPayContent(kind: String, scenario: String, entry: String, navigator: SwNavigator) {
    val payUseCase = remember { SwInject.graph.payUseCase }
    var notice by remember { mutableStateOf("") }
    swFuncPaySheet(
        kind = kind,
        scenario = scenario,
        entry = entry,
        payUseCase = payUseCase,
        onClose = { navigator.pop() },
        onPurchased = { navigator.pop() },
        onFailed = { notice = it },
    )
    if (notice.isNotBlank()) {
        swFuncMessageSheet(notice) { notice = "" }
    }
}

@Composable
internal fun swFuncPaySheet(
    kind: String,
    scenario: String,
    entry: String = "Home",
    payUseCase: SwPayUseCase,
    onClose: () -> Unit,
    onPurchased: () -> Unit,
    onFailed: (String) -> Unit,
    avatar: String = "",
    dock: Dp = 0.dp,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var catalog by remember { mutableStateOf(SwPayCatalog()) }
    var picked by remember { mutableStateOf("") }
    var channel by remember { mutableStateOf(0) }
    var buying by remember { mutableStateOf(false) }
    var success by remember { mutableStateOf(false) }
    val premium = kind == SwRechargeType.VIP
    LaunchedEffect(kind) {
        val loaded = payUseCase.swFuncCatalog(kind)
        catalog = loaded
        picked = loaded.swVarOffers.firstOrNull { it.swVarDefault }?.swVarTplId
            ?: loaded.swVarOffers.firstOrNull()?.swVarTplId.orEmpty()
        channel = loaded.swVarChannels.indexOfFirst { it.swVarGoogle }.coerceAtLeast(0)
    }
    val onBuy: () -> Unit = {
        val offer = catalog.swVarOffers.firstOrNull { it.swVarTplId == picked }
        val selected = catalog.swVarChannels.singleOrNull() ?: catalog.swVarChannels.getOrNull(channel)
        val activity = context.swFuncFindActivity()
        if (offer != null && activity != null) {
        buying = true
        scope.launch {
            if (selected == null || selected.swVarGoogle) {
                when (val result = payUseCase.swFuncBuy(activity, offer, kind, entry, scenario)) {
                    SwActionResult.SwOk -> success = true
                    is SwActionResult.SwFailed -> onFailed(result.swVarMessage.ifBlank { "Try Google Play" })
                    else -> onFailed("Try Google Play")
                }
            } else {
                val url = payUseCase.swFuncWebPay(offer, kind, entry, scenario, selected.swVarId, selected.swVarCode)
                if (url.isNullOrBlank()) {
                    onFailed("Try Google Play")
                } else {
                    context.swFuncOpenLink(url)
                    success = true
                }
            }
            buying = false
        }
        }
        Unit
    }
    if (kind == SwRechargeType.FLC) {
        swFuncFlashPayDialog(
            catalog = catalog,
            picked = picked,
            channel = channel,
            buying = buying,
            success = success,
            onPick = { picked = it },
            onChannel = { channel = it },
            onClose = { if (!buying) onClose() },
            onBuy = onBuy,
            onPurchased = onPurchased,
        )
        return
    }
    if (premium) {
        swFuncPremiumScreen(
            catalog = catalog,
            picked = picked,
            channel = channel,
            buying = buying,
            success = success,
            avatar = avatar,
            onPick = { picked = it },
            onChannel = { channel = it },
            onClose = { if (!buying) onClose() },
            onBuy = onBuy,
            onPurchased = onPurchased,
        )
        return
    }
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(SwFitTokens.swVarScrim)
            .then(if (buying) Modifier else Modifier.clickable(onClick = onClose)),
        contentAlignment = Alignment.BottomCenter,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .fillMaxHeight(0.92f)
                .navigationBarsPadding()
                .padding(bottom = dock)
                .clip(RoundedCornerShape(topStart = 32.dp, topEnd = 32.dp))
                .background(SwFitTokens.swVarPanel)
                .clickable(onClick = {})
                .padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Column(
                Modifier.weight(1f).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                if (success) {
                    SwFitTokens.swFuncTitle("Purchase successful", 22)
                    swFuncPrivilegeGrid(catalog.swVarPrivileges)
                } else {
                    if (avatar.isNotBlank()) {
                        SwFitTokens.swFuncAvatar(avatar, "Member", Modifier.size(72.dp), swVarCircle = true)
                    }
                    SwFitTokens.swFuncTitle(swFuncPackTitle(kind), 22)
                    swFuncPrivilegeGrid(catalog.swVarPrivileges)
                    if (catalog.swVarOffers.isEmpty()) {
                        Box(Modifier.fillMaxWidth().heightIn(min = 120.dp, max = 120.dp)) { swFuncLoading() }
                    } else {
                        swFuncOfferGrid(catalog.swVarOffers, picked) { picked = it }
                    }
                    if (catalog.swVarChannels.size > 1) {
                        swFuncChannelRow(catalog.swVarChannels, channel) { channel = it }
                    }
                }
            }
            if (success) {
                SwFitTokens.swFuncButton("Got it") { onPurchased() }
            } else {
                SwFitTokens.swFuncButton(if (buying) "Please wait" else "Continue", enabled = !buying && picked.isNotBlank(), onClick = onBuy)
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Box(Modifier.clickable {
                        context.swFuncOpenLink("${com.shallwe.host.SwHostConfig.swVarTermsUrl}")
                    }) { SwFitTokens.swFuncText("User Agreement", TextStyle(color = SwFitTokens.swVarFaint, fontSize = 12.sp)) }
                    Box(Modifier.clickable {
                        context.swFuncOpenLink("${com.shallwe.host.SwHostConfig.swVarPrivacyUrl}")
                    }) { SwFitTokens.swFuncText("Privacy Policy", TextStyle(color = SwFitTokens.swVarFaint, fontSize = 12.sp)) }
                }
            }
        }
    }
}

@Composable
private fun swFuncFlashPayDialog(
    catalog: SwPayCatalog,
    picked: String,
    channel: Int,
    buying: Boolean,
    success: Boolean,
    onPick: (String) -> Unit,
    onChannel: (Int) -> Unit,
    onClose: () -> Unit,
    onBuy: () -> Unit,
    onPurchased: () -> Unit,
) {
    val context = LocalContext.current
    Box(
        Modifier
            .fillMaxSize()
            .background(SwFitTokens.swVarScrim)
            .clickable(enabled = !buying, onClick = onClose),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            Modifier
                .padding(horizontal = 24.dp)
                .fillMaxWidth()
                .heightIn(max = 520.dp)
                .clip(RoundedCornerShape(28.dp))
                .background(SwFitTokens.swVarSurface)
                .clickable(onClick = {})
                .padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                SwFitTokens.swFuncTitle("Flash Chat", 22)
                Box(Modifier.clickable(enabled = !buying, onClick = onClose).padding(4.dp)) {
                    SwFitTokens.swFuncText("Close", TextStyle(color = SwFitTokens.swVarRose, fontSize = 13.sp))
                }
            }
            Column(
                Modifier.heightIn(max = 280.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                if (success) {
                    SwFitTokens.swFuncText("Purchase successful", TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp))
                    swFuncPrivilegeGrid(catalog.swVarPrivileges)
                } else {
                    swFuncPrivilegeGrid(catalog.swVarPrivileges)
                    if (catalog.swVarOffers.isEmpty()) {
                        Box(Modifier.fillMaxWidth().heightIn(min = 96.dp)) { swFuncLoading() }
                    } else {
                        swFuncOfferGrid(catalog.swVarOffers, picked, onPick)
                    }
                    if (catalog.swVarChannels.size > 1) {
                        swFuncChannelRow(catalog.swVarChannels, channel, onChannel)
                    }
                }
            }
            if (success) {
                SwFitTokens.swFuncButton("Got it", onClick = onPurchased)
            } else {
                SwFitTokens.swFuncButton(if (buying) "Please wait" else "Continue", enabled = !buying && picked.isNotBlank(), onClick = onBuy)
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Box(Modifier.clickable {
                        context.swFuncOpenLink("${com.shallwe.host.SwHostConfig.swVarTermsUrl}")
                    }) { SwFitTokens.swFuncText("User Agreement", TextStyle(color = SwFitTokens.swVarFaint, fontSize = 12.sp)) }
                    Box(Modifier.clickable {
                        context.swFuncOpenLink("${com.shallwe.host.SwHostConfig.swVarPrivacyUrl}")
                    }) { SwFitTokens.swFuncText("Privacy Policy", TextStyle(color = SwFitTokens.swVarFaint, fontSize = 12.sp)) }
                }
            }
        }
    }
}

@Composable
private fun swFuncPremiumScreen(
    catalog: SwPayCatalog,
    picked: String,
    channel: Int,
    buying: Boolean,
    success: Boolean,
    avatar: String,
    onPick: (String) -> Unit,
    onChannel: (Int) -> Unit,
    onClose: () -> Unit,
    onBuy: () -> Unit,
    onPurchased: () -> Unit,
) {
    val context = LocalContext.current
    Box(
        Modifier
            .fillMaxSize()
            .background(SwFitTokens.swVarBackdrop)
            .clickable(onClick = {}),
    ) {
        Column(Modifier.fillMaxSize().statusBarsPadding()) {
            swFuncPageHeader("${com.shallwe.host.SwHostConfig.swVarDisplayName} Premium", onClose)
            Column(
                Modifier
                    .weight(1f)
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                if (success) {
                    SwFitTokens.swFuncTitle("You're Premium", 22)
                    swFuncPrivilegeGrid(catalog.swVarPrivileges)
                } else {
                    if (avatar.isNotBlank()) {
                        SwFitTokens.swFuncAvatar(avatar, "Member", Modifier.size(72.dp), swVarCircle = true)
                    }
                    swFuncPrivilegeGrid(catalog.swVarPrivileges)
                    if (catalog.swVarOffers.isEmpty()) {
                        Box(Modifier.fillMaxWidth().heightIn(min = 160.dp)) { swFuncLoading() }
                    } else {
                        swFuncOfferGrid(catalog.swVarOffers, picked, onPick)
                    }
                    if (catalog.swVarChannels.size > 1) {
                        swFuncChannelRow(catalog.swVarChannels, channel, onChannel)
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        Box(Modifier.clickable {
                            context.swFuncOpenLink("${com.shallwe.host.SwHostConfig.swVarTermsUrl}")
                        }) { SwFitTokens.swFuncText("User Agreement", TextStyle(color = SwFitTokens.swVarFaint, fontSize = 12.sp)) }
                        Box(Modifier.clickable {
                            context.swFuncOpenLink("${com.shallwe.host.SwHostConfig.swVarPrivacyUrl}")
                        }) { SwFitTokens.swFuncText("Privacy Policy", TextStyle(color = SwFitTokens.swVarFaint, fontSize = 12.sp)) }
                    }
                    SwFitTokens.swFuncText(
                        "Subscription renews until you cancel it in Google Play.",
                        TextStyle(color = SwFitTokens.swVarFaint, fontSize = 11.sp),
                    )
                }
                Box(Modifier.heightIn(min = 12.dp))
            }
            Box(
                Modifier
                    .fillMaxWidth()
                    .background(SwFitTokens.swVarBackdrop)
                    .navigationBarsPadding()
                    .padding(horizontal = 20.dp, vertical = 16.dp),
            ) {
                if (success) {
                    SwFitTokens.swFuncButton("Got it", onClick = onPurchased)
                } else {
                    SwFitTokens.swFuncButton(
                        if (buying) "Please wait" else "Get Premium",
                        enabled = !buying && picked.isNotBlank(),
                        onClick = onBuy,
                    )
                }
            }
        }
    }
}

@Composable
private fun swFuncOfferGrid(offers: List<SwProductOffer>, picked: String, onPick: (String) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        offers.forEach { offer ->
            val selected = offer.swVarTplId == picked
            Row(
                Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(20.dp))
                    .background(SwFitTokens.swVarSurface)
                    .border(if (selected) 2.dp else 1.dp, if (selected) SwFitTokens.swVarRose else SwFitTokens.swVarLine, RoundedCornerShape(20.dp))
                    .clickable { onPick(offer.swVarTplId) }
                    .padding(horizontal = 16.dp, vertical = 16.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    Modifier
                        .size(18.dp)
                        .clip(CircleShape)
                        .background(if (selected) SwFitTokens.swVarRose else Color.Transparent)
                        .border(2.dp, if (selected) SwFitTokens.swVarRose else SwFitTokens.swVarMuted, CircleShape),
                )
                Column(verticalArrangement = Arrangement.spacedBy(4.dp), modifier = Modifier.weight(1f)) {
                    SwFitTokens.swFuncText(
                        offer.swVarTitle.ifBlank { offer.swVarCount },
                        TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
                    )
                    if (offer.swVarDayPrice.isNotBlank()) {
                        SwFitTokens.swFuncText(
                            "${offer.swVarDayPrice} / day",
                            TextStyle(color = SwFitTokens.swVarMuted, fontSize = 12.sp),
                        )
                    }
                }
                SwFitTokens.swFuncText(
                    offer.swVarPrice,
                    TextStyle(color = if (selected) SwFitTokens.swVarRose else SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 16.sp),
                )
            }
        }
    }
}

@Composable
private fun swFuncChannelRow(channels: List<SwPayChannel>, channel: Int, onChannel: (Int) -> Unit) {
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        channels.forEachIndexed { index, item ->
            val selected = index == channel
            Box(
                Modifier
                    .clip(RoundedCornerShape(20.dp))
                    .background(if (selected) SwFitTokens.swVarRose else SwFitTokens.swVarSurface)
                    .border(1.dp, if (selected) SwFitTokens.swVarRose else SwFitTokens.swVarLine, RoundedCornerShape(20.dp))
                    .clickable { onChannel(index) }
                    .padding(horizontal = 12.dp, vertical = 8.dp),
            ) {
                SwFitTokens.swFuncText(
                    item.swVarName,
                    TextStyle(color = if (selected) SwFitTokens.swVarOnAccent else SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 12.sp),
                )
            }
        }
    }
}

@Composable
private fun swFuncPrivilegeGrid(items: List<SwPrivilege>) {
    if (items.isEmpty()) return
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        items.chunked(2).forEach { row ->
            Row(
                Modifier.fillMaxWidth().height(IntrinsicSize.Min),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                row.forEach { item ->
                    Column(
                        Modifier
                            .weight(1f)
                            .fillMaxHeight()
                            .clip(RoundedCornerShape(20.dp))
                            .background(SwFitTokens.swVarCard)
                            .border(1.dp, SwFitTokens.swVarGlassLine, RoundedCornerShape(20.dp))
                            .padding(horizontal = 14.dp, vertical = 14.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        SwFitTokens.swFuncText(
                            item.swVarTitle,
                            TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 14.sp),
                        )
                        if (item.swVarRemark.isNotBlank()) {
                            SwFitTokens.swFuncText(
                                item.swVarRemark,
                                TextStyle(color = SwFitTokens.swVarMuted, fontSize = 12.sp, lineHeight = 16.sp),
                            )
                        }
                    }
                }
                if (row.size == 1) Spacer(Modifier.weight(1f))
            }
        }
    }
}

private fun swFuncPackTitle(kind: String): String {
    return when (kind) {
        SwRechargeType.FLC -> "Flash Chat"
        SwRechargeType.WLM -> "Who Likes Me"
        SwRechargeType.PP -> "Private Photo"
        SwRechargeType.PV -> "Private Video"
        else -> "${com.shallwe.host.SwHostConfig.swVarDisplayName} Premium"
    }
}

@Composable
internal fun swFuncReportSheet(
    reasons: List<SwReportReason>,
    onClose: () -> Unit,
    onSubmit: (types: List<String>, detail: String) -> Unit,
) {
    var picked by remember { mutableStateOf("") }
    var note by remember { mutableStateOf("") }
    swFuncScrim(onClose) {
        SwFitTokens.swFuncTitle("Report", 22)
        Column(Modifier.heightIn(max = 240.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            reasons.forEach { reason ->
                val selected = reason.swVarType == picked
                Box(
                    Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(12.dp))
                        .background(if (selected) SwFitTokens.swVarCardRaised else SwFitTokens.swVarCard)
                        .clickable { picked = reason.swVarType }
                        .padding(14.dp),
                ) {
                    SwFitTokens.swFuncText(reason.swVarName, TextStyle(color = if (selected) SwFitTokens.swVarInk else SwFitTokens.swVarMuted, fontSize = 14.sp))
                }
            }
            if (reasons.isEmpty()) swFuncLoading()
        }
        SwFitTokens.swFuncField(note, "Add a note") { note = it }
        SwFitTokens.swFuncButton("Submit", enabled = picked.isNotBlank()) { onSubmit(listOf(picked), note.trim()) }
    }
}

@Composable
internal fun swFuncConfirmSheet(title: String, body: String, confirm: String, onCancel: () -> Unit, onConfirm: () -> Unit) {
    swFuncScrim(onCancel) {
        SwFitTokens.swFuncTitle(title, 22)
        if (body.isNotBlank()) {
            SwFitTokens.swFuncText(body, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp))
        }
        SwFitTokens.swFuncButton(confirm, onClick = onConfirm)
        SwFitTokens.swFuncSecondaryButton("Cancel", onClick = onCancel)
    }
}

@Composable
internal fun swFuncUpdateSheet(update: SwAppUpdate, onClose: () -> Unit) {
    val context = LocalContext.current
    swFuncScrim(if (update.swVarForce) null else onClose) {
        SwFitTokens.swFuncTitle(if (update.swVarForce) "Update required" else "New version", 22)
        SwFitTokens.swFuncText(update.swVarVersion, TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp))
        if (update.swVarNotes.isNotBlank()) {
            SwFitTokens.swFuncText(update.swVarNotes, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp))
        }
        SwFitTokens.swFuncButton("Update") {
            if (update.swVarUrl.isNotBlank()) context.swFuncOpenLink(update.swVarUrl)
        }
        if (!update.swVarForce) SwFitTokens.swFuncSecondaryButton("Later", onClick = onClose)
    }
}
