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
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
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
import com.shallwe.net.ext.SwRechargeType
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncBackButton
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
                .background(SwFitTokens.swVarCard)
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
    swFuncScrim {
        SwFitTokens.swFuncTitle("User Agreement", 22)
        SwFitTokens.swFuncText(
            "Please read and agree before using ${com.shallwe.host.SwHostConfig.swVarDisplayName}.",
            TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp),
        )
        Box(Modifier.clickable {
            context.swFuncOpenLink("${com.shallwe.host.SwHostConfig.swVarTermsUrl}")
        }) {
            SwFitTokens.swFuncText(
                "View User Agreement",
                TextStyle(color = SwFitTokens.swVarPink, fontSize = 14.sp),
            )
        }
        SwFitTokens.swFuncButton("I Agree", onClick = onAgree)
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
internal fun swFuncConnectingSheet(mine: String, target: String, onLater: () -> Unit, onChat: () -> Unit) {
    val highlight = "1 Free Flash Chat"
    val body = "Hear's 1 Free Flash Chat —— message anyone directly, no match needed!"
    Box(
        Modifier
            .fillMaxSize()
            .background(SwFitTokens.swVarCanvas)
            .clickable(onClick = {}),
    ) {
        Column(Modifier.fillMaxSize().padding(horizontal = 24.dp)) {
            Spacer(Modifier.height(36.dp))
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Box(
                    Modifier
                        .clip(RoundedCornerShape(12.dp))
                        .background(SwFitTokens.swVarPink)
                        .padding(horizontal = 10.dp, vertical = 4.dp),
                ) {
                    SwFitTokens.swFuncText(
                        "Free",
                        TextStyle(color = SwFitTokens.swVarOnAccent, fontFamily = SwFitTokens.swVarFont, fontSize = 12.sp, fontWeight = FontWeight.Bold),
                    )
                }
                SwFitTokens.swFuncText(
                    "Flash Chat",
                    TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp, fontWeight = FontWeight.Medium),
                )
            }
            Spacer(Modifier.height(20.dp))
            Row(
                Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                swFuncPortrait(mine, "You", Modifier.weight(1f))
                Box(
                    Modifier
                        .size(8.dp)
                        .clip(RoundedCornerShape(2.dp))
                        .background(SwFitTokens.swVarPink),
                )
                swFuncPortrait(target, "Them", Modifier.weight(1f))
            }
            Spacer(Modifier.height(28.dp))
            SwFitTokens.swFuncTitle("Wanna talk without waiting?", 28)
            Spacer(Modifier.height(12.dp))
            BasicText(
                text = buildAnnotatedString {
                    val start = body.indexOf(highlight)
                    if (start < 0) {
                        append(body)
                    } else {
                        append(body.substring(0, start))
                        withStyle(SpanStyle(color = SwFitTokens.swVarPink, fontWeight = FontWeight.Bold)) {
                            append(highlight)
                        }
                        append(body.substring(start + highlight.length))
                    }
                },
                style = TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 15.sp, lineHeight = 22.sp),
            )
            Spacer(Modifier.weight(1f))
            SwFitTokens.swFuncButton("Start Dating Now", onClick = onChat)
            Box(
                Modifier
                    .fillMaxWidth()
                    .padding(top = 8.dp, bottom = 20.dp)
                    .clickable(onClick = onLater)
                    .padding(vertical = 12.dp),
                contentAlignment = Alignment.Center,
            ) {
                SwFitTokens.swFuncText(
                    "Maybe Later",
                    TextStyle(color = SwFitTokens.swVarFaint, fontFamily = SwFitTokens.swVarFont, fontSize = 15.sp),
                )
            }
        }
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
    val greetings = SW_FLASH_ROW_A + SW_FLASH_ROW_B
    val cover = card.swVarCover.ifBlank { card.swVarAvatar }
    Box(
        Modifier
            .fillMaxSize()
            .background(SwFitTokens.swVarCanvas)
            .clickable(onClick = {}),
    ) {
        Column(Modifier.fillMaxSize()) {
            Row(
                Modifier.fillMaxWidth().padding(start = 16.dp, end = 20.dp, top = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                swFuncBackButton(onClose)
                Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f)) {
                    SwFitTokens.swFuncText(
                        "Flash Chat",
                        TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 22.sp),
                    )
                    SwFitTokens.swFuncText(
                        "Pick one greeting",
                        TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp),
                    )
                }
            }
            Row(
                Modifier.fillMaxWidth().padding(start = 24.dp, end = 24.dp, top = 20.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                SwFitTokens.swFuncAvatar(
                    cover,
                    card.swVarNickname,
                    Modifier
                        .size(width = 88.dp, height = 112.dp)
                        .border(1.dp, SwFitTokens.swVarLine, RoundedCornerShape(12.dp)),
                    swVarRadius = 12.dp,
                )
                Column(Modifier.weight(1f).padding(horizontal = 14.dp)) {
                    SwFitTokens.swFuncText(
                        card.swVarNickname,
                        TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 18.sp),
                    )
                    val meta = listOfNotNull(
                        card.swVarAge.takeIf { it > 0 }?.toString(),
                        if (card.swVarOnline) "Online" else null,
                    ).joinToString(" · ")
                    if (meta.isNotBlank()) {
                        Spacer(Modifier.height(4.dp))
                        SwFitTokens.swFuncText(meta, TextStyle(color = SwFitTokens.swVarFaint, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp))
                    }
                }
                Box(
                    Modifier
                        .size(52.dp)
                        .border(2.dp, SwFitTokens.swVarPink, CircleShape),
                ) {
                    SwFitTokens.swFuncAvatar(mine, "You", Modifier.fillMaxSize(), swVarCircle = true)
                }
            }
            Column(
                Modifier
                    .weight(1f)
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = 24.dp, vertical = 20.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                greetings.forEach { line ->
                    val selected = line == picked
                    Box(
                        Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(SwFitTokens.swVarCardRadius))
                            .background(if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarCardRaised)
                            .border(1.dp, if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarLine, RoundedCornerShape(SwFitTokens.swVarCardRadius))
                            .clickable { picked = line }
                            .padding(horizontal = 16.dp, vertical = 14.dp),
                    ) {
                        SwFitTokens.swFuncText(
                            line,
                            TextStyle(
                                color = if (selected) SwFitTokens.swVarOnAccent else SwFitTokens.swVarInk,
                                fontFamily = SwFitTokens.swVarFont,
                                fontSize = 15.sp,
                            ),
                        )
                    }
                }
            }
            Box(Modifier.padding(start = 24.dp, end = 24.dp, bottom = 24.dp)) {
                SwFitTokens.swFuncButton("Start Flash Chat Now") { onSend(picked) }
            }
        }
    }
}

@Composable
private fun swFuncPortrait(url: String, caption: String, modifier: Modifier = Modifier) {
    Column(modifier, horizontalAlignment = Alignment.CenterHorizontally) {
        SwFitTokens.swFuncAvatar(
            url,
            caption,
            Modifier
                .fillMaxWidth()
                .aspectRatio(3f / 4f)
                .border(1.dp, SwFitTokens.swVarLine, RoundedCornerShape(SwFitTokens.swVarCardRadius)),
            swVarRadius = SwFitTokens.swVarCardRadius,
        )
        Spacer(Modifier.height(8.dp))
        SwFitTokens.swFuncText(
            caption,
            TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp),
        )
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
    swFuncScrim(if (buying) null else onClose) {
        if (success) {
            SwFitTokens.swFuncTitle(if (premium) "You're Premium" else "Purchase successful", 22)
            swFuncPrivilegeGrid(catalog.swVarPrivileges)
            SwFitTokens.swFuncButton("Got it") { onPurchased() }
        } else {
            if (avatar.isNotBlank()) {
                SwFitTokens.swFuncAvatar(avatar, "Member", Modifier.size(72.dp), swVarCircle = true)
            }
            SwFitTokens.swFuncTitle(if (premium) "${com.shallwe.host.SwHostConfig.swVarDisplayName} Premium" else swFuncPackTitle(kind), 22)
            swFuncPrivilegeGrid(catalog.swVarPrivileges)
            if (catalog.swVarOffers.isEmpty()) {
                Box(Modifier.fillMaxWidth().heightIn(min = 120.dp, max = 120.dp)) { swFuncLoading() }
            } else {
                swFuncOfferGrid(catalog.swVarOffers, picked) { picked = it }
            }
            if (catalog.swVarChannels.size > 1) {
                swFuncChannelRow(catalog.swVarChannels, channel) { channel = it }
            }
            SwFitTokens.swFuncButton(if (buying) "Please wait" else "Continue", enabled = !buying && picked.isNotBlank(), onClick = onBuy)
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Box(Modifier.clickable {
                    context.swFuncOpenLink("${com.shallwe.host.SwHostConfig.swVarTermsUrl}")
                }) { SwFitTokens.swFuncText("User Agreement", TextStyle(color = SwFitTokens.swVarFaint, fontSize = 12.sp)) }
                Box(Modifier.clickable {
                    context.swFuncOpenLink("${com.shallwe.host.SwHostConfig.swVarPrivacyUrl}")
                }) { SwFitTokens.swFuncText("Privacy Policy", TextStyle(color = SwFitTokens.swVarFaint, fontSize = 12.sp)) }
            }
            if (premium) {
                SwFitTokens.swFuncText(
                    "Subscription renews until you cancel it in Google Play.",
                    TextStyle(color = SwFitTokens.swVarFaint, fontSize = 11.sp),
                )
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
            .background(SwFitTokens.swVarCanvas)
            .clickable(onClick = {}),
    ) {
        Column(Modifier.fillMaxSize()) {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                swFuncBackButton(onClose)
                Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    SwFitTokens.swFuncTitle("${com.shallwe.host.SwHostConfig.swVarDisplayName} Premium", 20)
                    Box(Modifier.size(60.dp, 2.dp).background(SwFitTokens.swVarPink))
                }
                Box(Modifier.size(40.dp))
            }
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
            Box(Modifier.fillMaxWidth().background(SwFitTokens.swVarCanvas).padding(horizontal = 20.dp, vertical = 16.dp)) {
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
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        offers.chunked(2).forEach { row ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                row.forEach { offer ->
                    val selected = offer.swVarTplId == picked
                    Column(
                        Modifier
                            .weight(1f)
                            .clip(RoundedCornerShape(12.dp))
                            .background(if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarCardRaised)
                            .border(1.dp, if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarLine, RoundedCornerShape(12.dp))
                            .clickable { onPick(offer.swVarTplId) }
                            .padding(12.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        val ink = if (selected) SwFitTokens.swVarOnAccent else SwFitTokens.swVarInk
                        val price = if (selected) SwFitTokens.swVarOnAccent else SwFitTokens.swVarPink
                        val faint = if (selected) SwFitTokens.swVarArchiveTitle else SwFitTokens.swVarMuted
                        SwFitTokens.swFuncText(offer.swVarTitle.ifBlank { offer.swVarCount }, TextStyle(color = ink, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 14.sp))
                        SwFitTokens.swFuncText(offer.swVarPrice, TextStyle(color = price, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 13.sp))
                        if (offer.swVarDayPrice.isNotBlank()) {
                            SwFitTokens.swFuncText("${offer.swVarDayPrice} / day", TextStyle(color = faint, fontSize = 11.sp))
                        }
                    }
                }
                if (row.size == 1) Box(Modifier.weight(1f))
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
                    .background(if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarCardRaised)
                    .border(1.dp, if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarLine, RoundedCornerShape(20.dp))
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
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items.chunked(2).forEach { row ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                row.forEach { item ->
                    Column(
                        Modifier
                            .weight(1f)
                            .clip(RoundedCornerShape(12.dp))
                            .background(SwFitTokens.swVarCardRaised)
                            .border(1.dp, SwFitTokens.swVarLine, RoundedCornerShape(12.dp))
                            .padding(12.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        SwFitTokens.swFuncText(
                            item.swVarTitle,
                            TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 13.sp),
                        )
                        if (item.swVarRemark.isNotBlank()) {
                            SwFitTokens.swFuncText(
                                item.swVarRemark,
                                TextStyle(color = SwFitTokens.swVarMuted, fontSize = 11.sp),
                            )
                        }
                    }
                }
                if (row.size == 1) Box(Modifier.weight(1f))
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
