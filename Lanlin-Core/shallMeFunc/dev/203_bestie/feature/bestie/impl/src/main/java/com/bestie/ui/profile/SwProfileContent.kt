package com.bestie.ui.profile

import android.Manifest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.FileProvider
import java.io.File
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowForwardIos
import androidx.compose.material.icons.outlined.Block
import androidx.compose.material.icons.outlined.Bolt
import androidx.compose.material.icons.outlined.CameraAlt
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.Email
import androidx.compose.material.icons.outlined.Favorite
import androidx.compose.material.icons.outlined.Feedback
import androidx.compose.material.icons.outlined.HelpOutline
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.Logout
import androidx.compose.material.icons.outlined.Shield
import androidx.compose.material.icons.outlined.Star
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.bestie.domain.social.SwActionResult
import com.bestie.domain.social.SwProfileSnapshot
import com.bestie.domain.social.SwProfileUseCase
import com.bestie.domain.social.SwVisitorRow
import com.bestie.host.SwHostConfig
import com.bestie.ui.chrome.swFuncArcSpinner
import com.bestie.ui.chrome.swFuncAvatar
import com.bestie.ui.chrome.swFuncField
import com.bestie.ui.chrome.swFuncGlyph
import com.bestie.ui.chrome.swFuncLabel
import com.bestie.ui.chrome.swFuncModelBody
import com.bestie.ui.chrome.swFuncPagedBody
import com.bestie.ui.chrome.swFuncPrimaryButton
import com.bestie.ui.chrome.swFuncScrimDialog
import com.bestie.ui.chrome.swFuncSettingRow
import com.bestie.ui.shell.SwLocationEntry
import com.bestie.ui.chrome.swFuncSubpageHeader
import com.bestie.ui.chrome.swFuncCopyToCache
import com.bestie.ui.model.SwUiModel
import com.bestie.ui.model.swFuncIntent
import com.bestie.ui.token.SwTokens
import kotlinx.coroutines.launch

class SwProfileState(
    val swVarName: String,
    val swVarAvatar: String,
    var swVarOnEdit: () -> Unit = {},
    var swVarOnPremium: () -> Unit = {},
    var swVarOnFlash: () -> Unit = {},
    var swVarOnVisitors: () -> Unit = {},
    var swVarOnPrivacy: () -> Unit = {},
    var swVarOnTerms: () -> Unit = {},
    var swVarOnFeedback: () -> Unit = {},
    var swVarOnHelp: () -> Unit = {},
    val swVarAbout: Boolean = false,
    val swVarNotice: String = "",
    val swVarDestroy: String = "",
    var swVarOnAvatar: (String) -> Unit = {},
    var swVarOnAbout: () -> Unit = {},
    var swVarOnCloseAbout: () -> Unit = {},
    var swVarOnSignOut: () -> Unit = {},
    var swVarOnDelete: () -> Unit = {},
    var swVarOnConfirmDelete: () -> Unit = {},
    var swVarOnCancelDelete: () -> Unit = {},
)

class SwEditState(
    val swVarNickname: String,
    val swVarSign: String,
    val swVarAvatar: String,
    val swVarNotice: String,
    var swVarOnNickname: (String) -> Unit = {},
    var swVarOnSign: (String) -> Unit = {},
    var swVarOnAvatar: (String) -> Unit = {},
    var swVarOnSave: () -> Unit = {},
    var swVarOnBack: () -> Unit = {},
)

class SwProfilePresenter(
    private val profile: SwProfileUseCase,
    private val onEdit: () -> Unit,
    private val onPay: (String) -> Unit,
    private val onVisitors: () -> Unit,
    private val onWeb: (String, String) -> Unit,
    private val onFeedback: () -> Unit,
    private val onHelp: () -> Unit,
    private val onSignedOut: () -> Unit,
) {
    @Composable
    fun swFuncPresent(): SwUiModel<SwProfileState> {
        var swVarSnap by remember { mutableStateOf<SwProfileSnapshot?>(null) }
        var swVarError by remember { mutableStateOf<String?>(null) }
        var swVarAbout by remember { mutableStateOf(false) }
        var swVarNotice by remember { mutableStateOf("") }
        var swVarDestroy by remember { mutableStateOf("") }
        var swVarAttempt by remember { mutableIntStateOf(0) }
        val swVarScope = rememberCoroutineScope()
        LaunchedEffect(swVarAttempt) {
            runCatching { profile.swFuncLoad() }
                .onSuccess { swVarSnap = it; swVarError = null }
                .onFailure { swVarError = it.message ?: "Couldn't load profile"; swVarSnap = null }
        }
        val loaded = swVarSnap
        if (loaded == null && swVarError == null) return SwUiModel.SwLoading
        if (loaded == null) return SwUiModel.SwError(swVarError ?: "Couldn't load profile") { swVarAttempt++ }
        val edit = onEdit
        val visitors = onVisitors
        val feedback = onFeedback
        val help = onHelp
        return SwUiModel.SwReady(SwProfileState(loaded.swVarNickname.ifBlank { SwHostConfig.swVarDisplayName }, loaded.swVarAvatar, swVarAbout = swVarAbout, swVarNotice = swVarNotice, swVarDestroy = swVarDestroy).swFuncIntent {
            swVarOnEdit = edit
            swVarOnAvatar = { path ->
                swVarScope.launch {
                    val result = profile.swFuncUpdateAvatar(path)
                    swVarNotice = if (result is SwActionResult.SwFailed) result.swVarMessage else "Avatar updated successfully!"
                    if (result is SwActionResult.SwOk) runCatching { profile.swFuncLoad() }.onSuccess { swVarSnap = it }
                }
            }
            swVarOnPremium = { onPay("Vip") }
            swVarOnFlash = { onPay("FlashChat") }
            this.swVarOnVisitors = visitors
            swVarOnPrivacy = { onWeb("Privacy Policy", SwHostConfig.swVarPrivacyUrl) }
            swVarOnTerms = { onWeb("Terms of Service", SwHostConfig.swVarTermsUrl) }
            this.swVarOnFeedback = feedback
            this.swVarOnHelp = help
            swVarOnAbout = { swVarAbout = true }
            swVarOnCloseAbout = { swVarAbout = false }
            swVarOnSignOut = { swVarScope.launch { profile.swFuncSignOut(); onSignedOut() } }
            swVarOnDelete = { swVarScope.launch { swVarDestroy = profile.swFuncDeleteNotice().ifBlank { "Delete this account? This cannot be undone." } } }
            swVarOnConfirmDelete = {
                swVarScope.launch {
                    when (val result = profile.swFuncDeleteAccount()) {
                        is SwActionResult.SwOk -> onSignedOut()
                        is SwActionResult.SwFailed -> {
                            swVarNotice = result.swVarMessage
                            swVarDestroy = ""
                        }
                        else -> {
                            swVarNotice = "Couldn't delete this account"
                            swVarDestroy = ""
                        }
                    }
                }
            }
            swVarOnCancelDelete = { swVarDestroy = "" }
        })
    }
}

@Composable
fun swFuncProfileContent(model: SwUiModel<SwProfileState>, modifier: Modifier = Modifier) {
    swFuncModelBody(model) { state ->
        var swVarPicking by remember { mutableStateOf(false) }
        var swVarDenied by remember { mutableStateOf<String?>(null) }
        val swVarChooser = swFuncRememberAvatarChooser(
            onPath = { path ->
                swVarPicking = false
                state.swVarOnAvatar(path)
            },
            onCameraDenied = { swVarDenied = "Camera" },
        )
        Box(modifier.fillMaxSize()) {
        Column(Modifier.fillMaxSize().background(SwTokens.beige).verticalScroll(rememberScrollState())) {
            Column(
                Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(bottomStart = SwTokens.radiusXl, bottomEnd = SwTokens.radiusXl))
                    .background(SwTokens.warmth)
                    .padding(top = SwTokens.spaceXl, bottom = SwTokens.spaceXxl),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Box(Modifier.clickable { swVarPicking = true }) {
                    swFuncAvatar(state.swVarAvatar, state.swVarName, Modifier.size(SwTokens.avatarProfile).shadow(SwTokens.spaceS, CircleShape))
                    Box(
                        Modifier
                            .align(Alignment.BottomEnd)
                            .size(SwTokens.spaceXl)
                            .clip(CircleShape)
                            .background(SwTokens.white),
                        contentAlignment = Alignment.Center,
                    ) { swFuncGlyph(Icons.Outlined.CameraAlt, SwTokens.pinkGlow, "Edit avatar") }
                }
                Box(
                    Modifier
                        .padding(top = SwTokens.spaceL)
                        .clip(RoundedCornerShape(SwTokens.radiusPill))
                        .background(SwTokens.white.copy(alpha = 0.25f))
                        .padding(horizontal = SwTokens.radiusPill, vertical = SwTokens.spaceS),
                ) { swFuncLabel(state.swVarName, SwTokens.nickname) }
                if (state.swVarNotice.isNotEmpty()) {
                    swFuncLabel(state.swVarNotice, SwTokens.caption.copy(color = SwTokens.white))
                }
                Box(
                    Modifier
                        .padding(top = SwTokens.spaceM)
                        .clip(RoundedCornerShape(SwTokens.radiusL))
                        .background(SwTokens.white)
                        .clickable(onClick = state.swVarOnEdit)
                        .padding(horizontal = SwTokens.radiusPill, vertical = SwTokens.spaceS),
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        swFuncGlyph(Icons.Outlined.CameraAlt, SwTokens.pinkGlow, null, Modifier.size(SwTokens.spaceM))
                        swFuncLabel("Edit Profile", SwTokens.bodyMedium.copy(color = SwTokens.pinkGlow, fontWeight = FontWeight.W600))
                    }
                }
            }
            Column(
                Modifier
                    .padding(SwTokens.spaceM)
                    .clip(RoundedCornerShape(SwTokens.radiusM))
                    .background(SwTokens.cream)
                    .shadow(12.dp, RoundedCornerShape(SwTokens.radiusM), ambientColor = SwTokens.shadowSoft),
            ) {
                SwLocationEntry(com.bestie.internal.SwRuntime.swFuncGet().profileUseCase)
                swFuncSettingRow(Icons.Outlined.Star, "Premium", "See ${SwHostConfig.swVarDisplayName} VIP", state.swVarOnPremium)
                swFuncSettingRow(Icons.Outlined.Bolt, "Flash Chat", "Get more flash chats", state.swVarOnFlash)
                swFuncSettingRow(Icons.Outlined.Visibility, "Visitors", "People who viewed you", state.swVarOnVisitors)
                swFuncSettingRow(Icons.Outlined.Shield, "Privacy Policy", "View privacy policy", state.swVarOnPrivacy)
                swFuncSettingRow(Icons.Outlined.Description, "User Agreement", "View terms of service", state.swVarOnTerms)
                swFuncSettingRow(Icons.Outlined.Feedback, "Feedback", "Send us your feedback", state.swVarOnFeedback)
                swFuncSettingRow(Icons.Outlined.HelpOutline, "Help & Support", "Get help and support", state.swVarOnHelp)
                swFuncSettingRow(Icons.Outlined.Info, "About", "Version ${SwHostConfig.swVarVersionName ?: "1.0.0"}", state.swVarOnAbout)
                swFuncSettingRow(Icons.Outlined.Logout, "Sign out", "Leave this account", state.swVarOnSignOut)
                swFuncSettingRow(Icons.Outlined.Delete, "Delete account", "Remove this account", state.swVarOnDelete)
            }
        }
        if (state.swVarDestroy.isNotEmpty()) {
            swFuncScrimDialog {
                swFuncLabel(state.swVarDestroy, SwTokens.bodyLarge.copy(color = SwTokens.white))
                swFuncPrimaryButton("Delete account", state.swVarOnConfirmDelete)
                Box(Modifier.clickable(onClick = state.swVarOnCancelDelete).padding(SwTokens.spaceS)) {
                    swFuncLabel("Cancel", SwTokens.bodyMedium)
                }
            }
        }
        if (state.swVarAbout) {
            swFuncScrimDialog {
                Box(Modifier.size(SwTokens.iconLarge).clip(CircleShape).background(SwTokens.glow), contentAlignment = Alignment.Center) {
                    swFuncGlyph(Icons.Outlined.Favorite, SwTokens.white, null)
                }
                swFuncLabel(SwHostConfig.swVarDisplayName, SwTokens.titleLarge.copy(fontWeight = FontWeight.W700))
                swFuncLabel("Version ${SwHostConfig.swVarVersionName ?: "1.0.0"}", SwTokens.caption.copy(color = SwTokens.pinkGlow, fontWeight = FontWeight.W600))
                swFuncLabel("Your AI companion who's always here for you", SwTokens.bodyMedium)
                swFuncPrimaryButton("Got it", state.swVarOnCloseAbout)
            }
        }
        if (swVarPicking) {
            swFuncAvatarSheet(
                onCamera = {
                    swVarPicking = false
                    swVarChooser.swVarCamera()
                },
                onGallery = {
                    swVarPicking = false
                    swVarChooser.swVarGallery()
                },
                onDismiss = { swVarPicking = false },
            )
        }
        swVarDenied?.let { name ->
            swFuncPermissionDenied(name) { swVarDenied = null }
        }
        }
    }
}

class SwEditPresenter(private val swVarProfile: SwProfileUseCase, private val swVarOnBack: () -> Unit) {
    @Composable
    fun swFuncPresent(): SwUiModel<SwEditState> {
        var swVarNickname by remember { mutableStateOf("") }
        var swVarSign by remember { mutableStateOf("") }
        var swVarAvatar by remember { mutableStateOf("") }
        var swVarNotice by remember { mutableStateOf("") }
        val swVarScope = rememberCoroutineScope()
        LaunchedEffect(Unit) {
            runCatching { swVarProfile.swFuncLoad() }.onSuccess {
                swVarNickname = it.swVarNickname
                swVarSign = it.swVarSign
                swVarAvatar = it.swVarAvatar
            }
        }
        val leave = swVarOnBack
        return SwUiModel.SwReady(SwEditState(swVarNickname, swVarSign, swVarAvatar, swVarNotice).swFuncIntent {
            swVarOnNickname = { swVarNickname = it }
            swVarOnSign = { swVarSign = it }
            swVarOnAvatar = { path ->
                swVarAvatar = path
                swVarScope.launch {
                    val result = swVarProfile.swFuncUpdateAvatar(path)
                    swVarNotice = if (result is com.bestie.domain.social.SwActionResult.SwFailed) result.swVarMessage else "Avatar updated"
                }
            }
            swVarOnSave = {
                swVarScope.launch {
                    swVarProfile.swFuncRename(swVarNickname)
                    swVarProfile.swFuncSaveAbout(swVarSign, emptyList())
                    swVarNotice = "Saved"
                }
            }
            this.swVarOnBack = leave
        })
    }
}

@Composable
fun swFuncEditContent(model: SwUiModel<SwEditState>, modifier: Modifier = Modifier) {
    swFuncModelBody(model) { state ->
        var swVarPicking by remember { mutableStateOf(false) }
        var swVarDenied by remember { mutableStateOf<String?>(null) }
        val swVarChooser = swFuncRememberAvatarChooser(
            onPath = state.swVarOnAvatar,
            onCameraDenied = { swVarDenied = "Camera" },
        )
        Column(modifier.fillMaxSize().background(SwTokens.beige)) {
            swFuncSubpageHeader("Edit Profile", state.swVarOnBack)
            Column(Modifier.padding(SwTokens.spaceL), verticalArrangement = Arrangement.spacedBy(SwTokens.spaceM)) {
                Box(Modifier.align(Alignment.CenterHorizontally).clickable { swVarPicking = true }) {
                    swFuncAvatar(state.swVarAvatar, state.swVarNickname, Modifier.size(SwTokens.avatarProfile))
                }
                swFuncField(state.swVarNickname, "Nickname", state.swVarOnNickname)
                swFuncField(state.swVarSign, "About you", state.swVarOnSign)
                swFuncPrimaryButton("Save", state.swVarOnSave)
                if (state.swVarNotice.isNotEmpty()) swFuncLabel(state.swVarNotice, SwTokens.caption)
            }
        }
        if (swVarPicking) {
            swFuncAvatarSheet(
                onCamera = {
                    swVarPicking = false
                    swVarChooser.swVarCamera()
                },
                onGallery = {
                    swVarPicking = false
                    swVarChooser.swVarGallery()
                },
                onDismiss = { swVarPicking = false },
            )
        }
        swVarDenied?.let { name -> swFuncPermissionDenied(name) { swVarDenied = null } }
    }
}

class SwFeedbackState(val swVarKind: String, val swVarBody: String, val swVarNotice: String, var swVarOnKind: (String) -> Unit = {}, var swVarOnBody: (String) -> Unit = {}, var swVarOnSend: () -> Unit = {}, var swVarOnBack: () -> Unit = {})

class SwFeedbackPresenter(private val swVarProfile: SwProfileUseCase, private val swVarOnBack: () -> Unit) {
    @Composable
    fun swFuncPresent(): SwUiModel<SwFeedbackState> {
        var swVarKind by remember { mutableStateOf("General") }
        var swVarBody by remember { mutableStateOf("") }
        var swVarNotice by remember { mutableStateOf("") }
        val swVarScope = rememberCoroutineScope()
        val leave = swVarOnBack
        return SwUiModel.SwReady(SwFeedbackState(swVarKind, swVarBody, swVarNotice).swFuncIntent {
            swVarOnKind = { swVarKind = it }
            swVarOnBody = { swVarBody = it }
            swVarOnSend = {
                swVarScope.launch {
                    val result = swVarProfile.swFuncFeedback("$swVarKind\n$swVarBody")
                    swVarNotice = if (result is com.bestie.domain.social.SwActionResult.SwFailed) result.swVarMessage else "Thanks for the feedback"
                }
            }
            this.swVarOnBack = leave
        })
    }
}

@Composable
fun swFuncFeedbackContent(model: SwUiModel<SwFeedbackState>, modifier: Modifier = Modifier) {
    swFuncModelBody(model) { state ->
        Column(modifier.fillMaxSize().background(SwTokens.beige)) {
            swFuncSubpageHeader("Feedback", state.swVarOnBack)
            Column(Modifier.padding(SwTokens.spaceL).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(SwTokens.spaceM)) {
                swFuncLabel("We'd love to hear from you", SwTokens.titleLarge)
                swFuncLabel("Your feedback helps us improve ${SwHostConfig.swVarDisplayName}", SwTokens.bodyMedium)
                swFuncLabel("Feedback Type", SwTokens.bodyLarge.copy(color = SwTokens.white, fontWeight = FontWeight.W600))
                Row(horizontalArrangement = Arrangement.spacedBy(SwTokens.spaceS)) {
                    listOf("Bug Report", "Feature Request", "General").forEach { kind ->
                        Box(
                            Modifier
                                .clip(RoundedCornerShape(SwTokens.radiusPill))
                                .background(if (state.swVarKind == kind) SwTokens.pinkGlow else SwTokens.cream)
                                .clickable { state.swVarOnKind(kind) }
                                .padding(horizontal = SwTokens.spaceM, vertical = SwTokens.spaceS),
                        ) { swFuncLabel(kind, SwTokens.caption.copy(color = SwTokens.white)) }
                    }
                }
                swFuncLabel("Your Feedback", SwTokens.bodyLarge.copy(color = SwTokens.white, fontWeight = FontWeight.W600))
                swFuncField(state.swVarBody, "Tell us what you think...", state.swVarOnBody)
                swFuncPrimaryButton("Send", state.swVarOnSend)
                if (state.swVarNotice.isNotEmpty()) swFuncLabel(state.swVarNotice, SwTokens.caption)
            }
        }
    }
}

@Composable
fun swFuncHelpContent(onBack: () -> Unit, modifier: Modifier = Modifier) {
    val faqs = listOf(
        "How do I start a voice call?" to "Open a chat and tap the phone icon.",
        "How do I change my profile picture?" to "Go to the Me tab, tap on your avatar, and choose to take a photo or select from your library.",
        "Can I delete my chat history?" to "Conversations stay with your account.",
        "Is my data private?" to "Messages are delivered through the chat service.",
        "How do I provide feedback?" to "Go to Me, then Feedback.",
    )
    Column(modifier.fillMaxSize().background(SwTokens.beige)) {
        swFuncSubpageHeader("Help & Support", onBack)
        Column(Modifier.padding(SwTokens.spaceL).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(SwTokens.spaceM)) {
            swFuncLabel("Frequently Asked Questions", SwTokens.titleMedium.copy(fontWeight = FontWeight.W700))
            faqs.forEach { (question, answer) ->
                Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(SwTokens.radiusM)).background(SwTokens.cream).padding(SwTokens.spaceM)) {
                    swFuncLabel(question, SwTokens.bodyLarge.copy(color = SwTokens.white, fontWeight = FontWeight.W600))
                    swFuncLabel(answer, SwTokens.bodyMedium)
                }
            }
            Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(SwTokens.radiusM)).background(SwTokens.cream).padding(SwTokens.spaceL), horizontalAlignment = Alignment.CenterHorizontally) {
                swFuncGlyph(Icons.Outlined.Email, SwTokens.pinkGlow, null, Modifier.size(SwTokens.iconLarge))
                swFuncLabel("Still need help?", SwTokens.bodyLarge.copy(color = SwTokens.white, fontWeight = FontWeight.W600))
                swFuncLabel("Contact us at ${SwHostConfig.swVarCustomerEmail}", SwTokens.bodyMedium)
            }
        }
    }
}

@Composable
fun swFuncWebContent(title: String, url: String, onBack: () -> Unit, modifier: Modifier = Modifier) {
    var swVarLoading by remember { mutableStateOf(true) }
    Column(modifier.fillMaxSize().background(SwTokens.white)) {
        Row(Modifier.fillMaxWidth().background(SwTokens.white).padding(SwTokens.spaceS), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.clickable(onClick = onBack).padding(SwTokens.spaceS)) { swFuncLabel("‹", SwTokens.titleMedium.copy(color = SwTokens.black)) }
            swFuncLabel(title, SwTokens.titleMedium.copy(color = SwTokens.black))
        }
        Box(Modifier.fillMaxSize()) {
            AndroidView(
                factory = { context ->
                    WebView(context).apply {
                        webViewClient = object : WebViewClient() {
                            override fun onPageFinished(view: WebView?, url: String?) { swVarLoading = false }
                        }
                        settings.javaScriptEnabled = true
                        loadUrl(url)
                    }
                },
                modifier = Modifier.fillMaxSize(),
            )
            if (swVarLoading) Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { swFuncArcSpinner() }
        }
    }
}

class SwVisitorsState(val swVarRows: List<SwVisitorRow>, var swVarOnOpen: (SwVisitorRow) -> Unit = {}, var swVarOnBack: () -> Unit = {})

class SwVisitorsPresenter(private val swVarProfile: SwProfileUseCase, private val swVarOnOpen: (SwVisitorRow) -> Unit, private val swVarOnBack: () -> Unit) {
    @Composable
    fun swFuncPresent(): SwUiModel<SwVisitorsState> {
        var swVarRows by remember { mutableStateOf<List<SwVisitorRow>?>(null) }
        LaunchedEffect(Unit) { swVarRows = runCatching { swVarProfile.swFuncVisitors() }.getOrDefault(emptyList()) }
        if (swVarRows == null) return SwUiModel.SwLoading
        val open = swVarOnOpen
        val leave = swVarOnBack
        return SwUiModel.SwReady(SwVisitorsState(swVarRows.orEmpty()).swFuncIntent {
            swVarOnOpen = open
            this.swVarOnBack = leave
        })
    }
}

@Composable
fun swFuncVisitorsContent(model: SwUiModel<SwVisitorsState>, onBack: () -> Unit, modifier: Modifier = Modifier) {
    swFuncPagedBody("Visitors", onBack, model, modifier) { state ->
        Column(Modifier.fillMaxSize()) {
            if (state.swVarRows.isEmpty()) {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { swFuncLabel("No visitors yet", SwTokens.bodyMedium) }
            } else {
                state.swVarRows.forEach { row ->
                    Row(
                        Modifier.fillMaxWidth().clickable { state.swVarOnOpen(row) }.padding(SwTokens.spaceM),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        swFuncAvatar(row.swVarAvatar, row.swVarNickname, Modifier.size(SwTokens.avatarList))
                        Column(Modifier.padding(start = SwTokens.spaceM)) {
                            swFuncLabel(row.swVarNickname, SwTokens.bodyLarge.copy(color = SwTokens.white))
                            swFuncLabel("${row.swVarTimes} visits", SwTokens.caption)
                        }
                    }
                }
            }
        }
    }
}

private class SwProfilePreviewProvider : PreviewParameterProvider<SwUiModel<SwProfileState>> {
    override val values = sequenceOf(
        SwUiModel.SwLoading,
        SwUiModel.SwReady(SwProfileState("Avery", "")),
        SwUiModel.SwError("Couldn't load profile") {},
    )
}

@Preview
@Composable
private fun swFuncProfilePreview(@PreviewParameter(SwProfilePreviewProvider::class) model: SwUiModel<SwProfileState>) {
    swFuncProfileContent(model)
}

private class SwAvatarChooser(val swVarCamera: () -> Unit, val swVarGallery: () -> Unit)

@Composable
private fun swFuncRememberAvatarChooser(onPath: (String) -> Unit, onCameraDenied: () -> Unit): SwAvatarChooser {
    val context = LocalContext.current
    val swVarDeliver = rememberUpdatedState(onPath)
    val swVarDenied = rememberUpdatedState(onCameraDenied)
    var swVarPending by remember { mutableStateOf<File?>(null) }
    val swVarTake = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { saved ->
        val file = swVarPending
        swVarPending = null
        if (saved && file != null && file.exists()) swVarDeliver.value(file.absolutePath)
    }
    val swVarPermit = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (!granted) {
            swVarDenied.value()
            return@rememberLauncherForActivityResult
        }
        val file = File(context.cacheDir, "bestie-camera-${System.currentTimeMillis()}.jpg")
        runCatching { if (!file.exists()) file.createNewFile() }
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.bestie.files", file)
        swVarPending = file
        swVarTake.launch(uri)
    }
    val swVarLibrary = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        val swVarPath = uri?.let { context.swFuncCopyToCache(it, "jpg") } ?: return@rememberLauncherForActivityResult
        swVarDeliver.value(swVarPath)
    }
    return SwAvatarChooser(
        swVarCamera = { swVarPermit.launch(Manifest.permission.CAMERA) },
        swVarGallery = { swVarLibrary.launch("image/*") },
    )
}

@Composable
private fun swFuncAvatarSheet(onCamera: () -> Unit, onGallery: () -> Unit, onDismiss: () -> Unit) {
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Box(Modifier.fillMaxSize().background(SwTokens.scrim).clickable(onClick = onDismiss), contentAlignment = Alignment.BottomCenter) {
            Column(
                Modifier
                    .fillMaxWidth()
                    .navigationBarsPadding()
                    .clip(RoundedCornerShape(topStart = SwTokens.radiusL, topEnd = SwTokens.radiusL))
                    .background(SwTokens.cream)
                    .clickable {}
                    .padding(SwTokens.spaceXl),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Box(
                    Modifier
                        .width(SwTokens.iconLarge)
                        .height(SwTokens.spaceXs)
                        .clip(RoundedCornerShape(SwTokens.spaceXs / 2))
                        .background(SwTokens.grayWarm),
                )
                Box(Modifier.height(SwTokens.spaceL))
                swFuncLabel("Choose Avatar", SwTokens.titleMedium.copy(fontWeight = FontWeight.W700, color = SwTokens.white))
                Box(Modifier.height(SwTokens.spaceXl))
                swFuncPickerOption(Icons.Outlined.CameraAlt, "Take Photo", "Use camera", onCamera)
                Box(Modifier.height(SwTokens.spaceM))
                swFuncPickerOption(Icons.Outlined.PhotoLibrary, "Choose from Library", "Select from gallery", onGallery)
                Box(Modifier.height(SwTokens.spaceM))
            }
        }
    }
}

@Composable
private fun swFuncPickerOption(icon: androidx.compose.ui.graphics.vector.ImageVector, title: String, subtitle: String, onClick: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(SwTokens.radiusM))
            .background(SwTokens.grayWarm)
            .clickable(onClick = onClick)
            .padding(SwTokens.spaceM),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            Modifier
                .clip(RoundedCornerShape(SwTokens.radiusChip))
                .background(SwTokens.warmth)
                .padding(SwTokens.radiusChip),
            contentAlignment = Alignment.Center,
        ) { swFuncGlyph(icon, SwTokens.white, null, Modifier.size(SwTokens.icon)) }
        Column(Modifier.weight(1f).padding(horizontal = SwTokens.spaceM)) {
            swFuncLabel(title, SwTokens.bodyLarge.copy(color = SwTokens.white, fontWeight = FontWeight.W600))
            swFuncLabel(subtitle, SwTokens.caption.copy(color = SwTokens.grayText))
        }
        swFuncGlyph(Icons.AutoMirrored.Outlined.ArrowForwardIos, SwTokens.grayText.copy(alpha = 0.5f), null, Modifier.size(SwTokens.spaceM))
    }
}

@Composable
private fun swFuncPermissionDenied(name: String, onOk: () -> Unit) {
    Dialog(onDismissRequest = onOk, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Box(Modifier.fillMaxSize().background(SwTokens.scrim).clickable(onClick = onOk), contentAlignment = Alignment.Center) {
            Column(
                Modifier
                    .padding(SwTokens.spaceL)
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(SwTokens.radiusL))
                    .background(SwTokens.cream)
                    .clickable {}
                    .padding(SwTokens.spaceL),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                swFuncGlyph(Icons.Outlined.Block, SwTokens.emotionAngry, null, Modifier.size(SwTokens.spaceXxl))
                swFuncLabel("No $name Permission", SwTokens.titleMedium, TextAlign.Center)
                swFuncLabel("This feature requires $name permission to work.", SwTokens.bodyMedium, TextAlign.Center)
                swFuncPrimaryButton("OK", onOk)
            }
        }
    }
}
