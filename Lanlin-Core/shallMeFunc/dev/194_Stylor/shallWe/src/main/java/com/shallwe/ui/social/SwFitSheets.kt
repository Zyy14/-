package com.shallwe.ui.social

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import android.graphics.drawable.ColorDrawable
import android.net.Uri
import android.view.WindowManager
import androidx.compose.foundation.Canvas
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
import androidx.compose.foundation.layout.offset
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
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.DialogWindowProvider
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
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
    if (code == SwNetCode.FLASHCHAT_LIMIT) return SwRechargeType.FLC
    if (!vip) return SwRechargeType.VIP
    return when (code) {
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
    val terms = com.shallwe.host.SwHostConfig.swVarTermsUrl
    Box(Modifier.fillMaxSize().background(SwFitTokens.swVarScrim), contentAlignment = Alignment.Center) {
        Column(
            Modifier
                .padding(24.dp)
                .fillMaxWidth()
                .clip(RoundedCornerShape(24.dp))
                .background(SwFitTokens.swVarSurface)
                .padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            SwFitTokens.swFuncText(
                "Welcome to ${com.shallwe.host.SwHostConfig.swVarDisplayName}",
                TextStyle(
                    color = SwFitTokens.swVarInk,
                    fontFamily = SwFitTokens.swVarFont,
                    fontWeight = FontWeight.SemiBold,
                    fontSize = 20.sp,
                    textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                ),
            )
            SwFitTokens.swFuncText(
                "By continuing, you agree to our Privacy Policy and Terms of Service. Please read them before using the app.",
                TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp, lineHeight = 21.sp, textAlign = androidx.compose.ui.text.style.TextAlign.Center),
            )
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Box(
                    Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(12.dp))
                        .background(SwFitTokens.swVarCanvas)
                        .border(1.dp, SwFitTokens.swVarDivider, RoundedCornerShape(12.dp))
                        .clickable { context.swFuncOpenLink(com.shallwe.host.SwHostConfig.swVarPrivacyUrl) }
                        .padding(vertical = 12.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    SwFitTokens.swFuncText("Privacy Policy", TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp))
                }
                Box(
                    Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(12.dp))
                        .background(SwFitTokens.swVarCanvas)
                        .border(1.dp, SwFitTokens.swVarDivider, RoundedCornerShape(12.dp))
                        .clickable { context.swFuncOpenLink(terms) }
                        .padding(vertical = 12.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    SwFitTokens.swFuncText("Terms of Service", TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp))
                }
            }
            SwFitTokens.swFuncButton("Agree", onClick = onAgree)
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
private fun swFuncFullPage(onDismiss: () -> Unit, content: @Composable () -> Unit) {
    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(
            usePlatformDefaultWidth = false,
            decorFitsSystemWindows = false,
            dismissOnBackPress = true,
            dismissOnClickOutside = false,
        ),
    ) {
        val view = LocalView.current
        SideEffect {
            val window = (view.parent as? DialogWindowProvider)?.window ?: return@SideEffect
            window.setLayout(WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT)
            window.setBackgroundDrawable(ColorDrawable(android.graphics.Color.TRANSPARENT))
            window.setDimAmount(0f)
        }
        content()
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
    swFuncFullPage(onLater) {
    Box(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        if (target.isNotBlank()) {
            AsyncImage(
                model = target,
                contentDescription = targetName,
                contentScale = ContentScale.Crop,
                alignment = Alignment.TopCenter,
                modifier = Modifier.fillMaxSize(),
            )
        } else {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                SwFitTokens.swFuncText(
                    targetName.trim().firstOrNull()?.uppercase() ?: "?",
                    TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 72.sp),
                )
            }
        }
        Box(
            Modifier
                .fillMaxSize()
                .background(
                    Brush.verticalGradient(
                        0f to Color.Black.copy(alpha = 0.15f),
                        0.45f to Color.Transparent,
                        1f to Color.Black.copy(alpha = 0.72f),
                    ),
                ),
        )
        Box(
            Modifier
                .align(Alignment.TopEnd)
                .statusBarsPadding()
                .padding(16.dp),
        ) { swFuncCloseIcon(onLater) }
        Column(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .navigationBarsPadding()
                .padding(start = 24.dp, end = 24.dp, bottom = 16.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Box(
                Modifier
                    .size(56.dp)
                    .clip(CircleShape)
                    .border(2.dp, Color.White, CircleShape),
            ) {
                SwFitTokens.swFuncAvatar(mine, mineName, Modifier.fillMaxSize(), swVarCircle = true)
            }
            Spacer(Modifier.height(12.dp))
            SwFitTokens.swFuncText(
                targetName,
                TextStyle(color = Color.White, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 32.sp, textAlign = TextAlign.Center),
            )
            if (targetMeta.isNotBlank()) {
                Spacer(Modifier.height(8.dp))
                SwFitTokens.swFuncText(
                    targetMeta,
                    TextStyle(color = Color.White.copy(alpha = 0.86f), fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp),
                )
            }
            Spacer(Modifier.height(12.dp))
            BasicText(
                text = body,
                style = TextStyle(color = Color.White.copy(alpha = 0.92f), fontFamily = SwFitTokens.swVarFont, fontSize = 15.sp, lineHeight = 22.sp, textAlign = TextAlign.Center),
            )
            Spacer(Modifier.height(20.dp))
            SwFitTokens.swFuncButton("Start Dating Now", onClick = onChat)
            Spacer(Modifier.height(8.dp))
            SwFitTokens.swFuncSecondaryButton("Maybe Later", onClick = onLater)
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
    val cover = card.swVarCover.ifBlank { card.swVarAvatar }
    val facts = listOfNotNull(
        card.swVarAge.takeIf { it > 0 }?.toString(),
        if (card.swVarOnline) "Online" else null,
        card.swVarDistance.takeIf { it.isNotBlank() },
    ).joinToString(" · ")
    swFuncFullPage(onClose) {
    Box(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        Box(Modifier.fillMaxWidth().fillMaxHeight(0.62f)) {
            if (cover.isNotBlank()) {
                AsyncImage(
                    model = cover,
                    contentDescription = card.swVarNickname,
                    contentScale = ContentScale.Crop,
                    alignment = Alignment.TopCenter,
                    modifier = Modifier.fillMaxSize(),
                )
            } else {
                Box(Modifier.fillMaxSize().background(SwFitTokens.swVarPanel), contentAlignment = Alignment.Center) {
                    SwFitTokens.swFuncText(
                        card.swVarNickname.trim().firstOrNull()?.uppercase() ?: "?",
                        TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 64.sp),
                    )
                }
            }
            Box(
                Modifier
                    .fillMaxSize()
                    .background(
                        Brush.verticalGradient(
                            0f to Color.Black.copy(alpha = 0.28f),
                            0.4f to Color.Transparent,
                            1f to Color.Black.copy(alpha = 0.55f),
                        ),
                    ),
            )
            Row(
                Modifier
                    .fillMaxWidth()
                    .statusBarsPadding()
                    .padding(horizontal = 16.dp, vertical = 8.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                SwFitTokens.swFuncText(
                    "Flash Chat",
                    TextStyle(color = Color.White, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 22.sp),
                )
                swFuncCloseIcon(onClose)
            }
            Column(Modifier.align(Alignment.BottomStart).padding(start = 20.dp, end = 20.dp, bottom = 36.dp)) {
                SwFitTokens.swFuncText(
                    card.swVarNickname.ifBlank { "Nearby" },
                    TextStyle(color = Color.White, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 28.sp),
                )
                if (facts.isNotBlank()) {
                    Spacer(Modifier.height(4.dp))
                    SwFitTokens.swFuncText(
                        facts,
                        TextStyle(color = Color.White.copy(alpha = 0.9f), fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp),
                    )
                }
            }
            Box(
                Modifier
                    .align(Alignment.BottomEnd)
                    .padding(end = 20.dp, bottom = 28.dp)
                    .size(48.dp)
                    .clip(CircleShape)
                    .border(2.dp, Color.White, CircleShape),
            ) {
                SwFitTokens.swFuncAvatar(mine, "You", Modifier.fillMaxSize(), swVarCircle = true)
            }
        }
        Column(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .fillMaxHeight(0.46f)
                .clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp))
                .background(SwFitTokens.swVarPanel)
                .navigationBarsPadding()
                .padding(start = 16.dp, top = 16.dp, end = 16.dp, bottom = 12.dp),
        ) {
            Column(
                Modifier.weight(1f).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                (SW_FLASH_ROW_A + SW_FLASH_ROW_B).forEach { line ->
                    val selected = line == picked
                    Box(
                        Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(16.dp))
                            .background(if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarSurface)
                            .border(1.dp, if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarLine, RoundedCornerShape(16.dp))
                            .clickable { picked = line }
                            .padding(horizontal = 16.dp, vertical = 12.dp),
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
            Spacer(Modifier.height(10.dp))
            SwFitTokens.swFuncButton("Start Flash Chat Now") { onSend(picked) }
        }
    }
    }
}

@Composable
private fun swFuncCloseIcon(onClick: () -> Unit, ink: Color = SwFitTokens.swVarInk, enabled: Boolean = true) {
    Box(
        Modifier
            .size(40.dp)
            .clip(CircleShape)
            .background(SwFitTokens.swVarSurface)
            .border(1.dp, SwFitTokens.swVarLine, CircleShape)
            .semantics { contentDescription = "Close" }
            .clickable(enabled = enabled, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Canvas(Modifier.size(14.dp)) {
            val stroke = Stroke(width = 1.8.dp.toPx(), cap = StrokeCap.Round)
            drawLine(ink, Offset(0f, 0f), Offset(size.width, size.height), stroke.width, StrokeCap.Round)
            drawLine(ink, Offset(size.width, 0f), Offset(0f, size.height), stroke.width, StrokeCap.Round)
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
    var buying by remember { mutableStateOf(false) }
    var success by remember { mutableStateOf(false) }
    val premium = kind == SwRechargeType.VIP
    LaunchedEffect(kind) {
        val loaded = payUseCase.swFuncCatalog(kind)
        catalog = loaded
        picked = loaded.swVarOffers.firstOrNull { it.swVarDefault }?.swVarTplId
            ?: loaded.swVarOffers.firstOrNull()?.swVarTplId.orEmpty()
    }
    val onBuy: () -> Unit = {
        val offer = catalog.swVarOffers.firstOrNull { it.swVarTplId == picked }
        val activity = context.swFuncFindActivity()
        if (offer != null && activity != null) {
            buying = true
            scope.launch {
                when (val result = payUseCase.swFuncBuy(activity, offer, kind, entry, scenario)) {
                    SwActionResult.SwOk -> success = true
                    is SwActionResult.SwFailed -> onFailed(result.swVarMessage.ifBlank { "Try Google Play" })
                    else -> onFailed("Try Google Play")
                }
                buying = false
            }
        }
    }
    if (kind == SwRechargeType.FLC) {
        swFuncFlashPayDialog(
            catalog = catalog,
            picked = picked,
            buying = buying,
            success = success,
            onPick = { picked = it },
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
            buying = buying,
            success = success,
            avatar = avatar,
            onPick = { picked = it },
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
    buying: Boolean,
    success: Boolean,
    onPick: (String) -> Unit,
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
        contentAlignment = Alignment.BottomCenter,
    ) {
        Column(
            Modifier
                .fillMaxWidth()
                .fillMaxHeight(0.78f)
                .navigationBarsPadding()
                .clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp))
                .background(SwFitTokens.swVarSurface)
                .clickable(onClick = {})
                .padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                SwFitTokens.swFuncTitle("Flash Chat", 22)
                swFuncCloseIcon(onClose, enabled = !buying)
            }
            Column(
                Modifier.weight(1f).verticalScroll(rememberScrollState()),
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
    buying: Boolean,
    success: Boolean,
    avatar: String,
    onPick: (String) -> Unit,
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
                    .border(if (selected) 2.dp else 1.dp, if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarLine, RoundedCornerShape(16.dp))
                    .clickable { onPick(offer.swVarTplId) }
                    .padding(horizontal = 16.dp, vertical = 16.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    Modifier
                        .size(18.dp)
                        .clip(CircleShape)
                        .background(if (selected) SwFitTokens.swVarPink else Color.Transparent)
                        .border(2.dp, if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarMuted, CircleShape),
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
                    TextStyle(color = if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 16.sp),
                )
            }
        }
    }
}

@Composable
private fun swFuncPrivilegeGrid(items: List<SwPrivilege>) {
    if (items.isEmpty()) return
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        items.forEach { item ->
            Row(
                Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .background(Color.White)
                    .padding(16.dp),
                horizontalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                Box(
                    Modifier
                        .size(36.dp)
                        .clip(CircleShape)
                        .background(SwFitTokens.swVarPanel),
                    contentAlignment = Alignment.Center,
                ) {
                    Box(
                        Modifier
                            .size(10.dp)
                            .clip(CircleShape)
                            .background(SwFitTokens.swVarPink),
                    )
                }
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    SwFitTokens.swFuncText(
                        item.swVarTitle,
                        TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
                    )
                    if (item.swVarRemark.isNotBlank()) {
                        SwFitTokens.swFuncText(
                            item.swVarRemark,
                            TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp, lineHeight = 18.sp),
                        )
                    }
                }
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
