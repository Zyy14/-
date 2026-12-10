package com.shallwe.ui.account

import android.net.Uri
import android.os.Parcelable
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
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
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.bumble.appyx.core.modality.BuildContext
import com.bumble.appyx.core.node.Node
import com.bumble.appyx.core.node.NodeView
import com.shallwe.domain.social.SwActionResult
import com.shallwe.domain.social.SwProfileSnapshot
import com.shallwe.domain.social.SwProfileUseCase
import com.shallwe.domain.social.SwVisitorRow
import com.shallwe.ui.social.swFuncConfirmSheet
import com.shallwe.ui.social.swFuncCopy
import com.shallwe.ui.social.swFuncMessageSheet
import com.shallwe.ui.social.swFuncOpenLink
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncBackButton
import com.shallwe.ui.token.swFuncChevron
import com.shallwe.ui.token.swFuncLoading
import kotlinx.parcelize.Parcelize
import org.koin.compose.koinInject
import java.io.File

class SwSettingsNode(
    buildContext: BuildContext,
    private val swVarOnBack: () -> Unit,
    private val swVarOnLoggedOut: () -> Unit,
) : Node(
    buildContext = buildContext,
    view = object : NodeView {
        @Composable
        override fun View(modifier: Modifier) {
            swFuncSettingsView(swVarOnBack, swVarOnLoggedOut, modifier)
        }
    },
)

@Parcelize
private data class SwSettingsUiState(
    val swVarEmail: String = "",
    val swVarNotice: String = "",
    val swVarDeleteBody: String = "",
    val swVarRead: Boolean = false,
    val swVarConfirmDelete: Boolean = false,
    val swVarConfirmLogout: Boolean = false,
) : Parcelable

@Composable
private fun swFuncSettingsView(
    onBack: () -> Unit,
    onLoggedOut: () -> Unit,
    modifier: Modifier,
    profileUseCase: SwProfileUseCase = koinInject(),
) {
    val context = LocalContext.current
    var state by rememberSaveable { mutableStateOf(SwSettingsUiState()) }
    LaunchedEffect(Unit) {
        state = state.copy(swVarEmail = profileUseCase.swFuncLoad().swVarEmail)
    }
    Column(modifier.fillMaxSize().background(SwFitTokens.swVarCanvas).verticalScroll(rememberScrollState()).padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        swFuncBackButton(onBack)
        SwFitTokens.swFuncTitle("Settings")
        swFuncSettingRow("Account", state.swVarEmail.ifBlank { "Email" }) {}
        swFuncSettingRow("Version", context.packageManager.getPackageInfo(context.packageName, 0).versionName.orEmpty()) {}
        swFuncSettingRow("User Agreement", "") {
            context.swFuncOpenLink(com.shallwe.host.SwHostConfig.swVarTermsUrl)
        }
        swFuncSettingRow("Privacy Policy", "") {
            context.swFuncOpenLink(com.shallwe.host.SwHostConfig.swVarPrivacyUrl)
        }
        swFuncSettingRow("Delete Account", "") { state = state.copy(swVarDeleteBody = "load") }
        swFuncSettingRow("Log Out", "") { state = state.copy(swVarConfirmLogout = true) }
        Box(Modifier.fillMaxWidth().clickable {
            context.swFuncCopy(com.shallwe.host.SwHostConfig.swVarCustomerEmail)
            state = state.copy(swVarNotice = "Copied ${com.shallwe.host.SwHostConfig.swVarCustomerEmail}")
        }.padding(vertical = 12.dp), contentAlignment = Alignment.Center) {
            SwFitTokens.swFuncText(com.shallwe.host.SwHostConfig.swVarCustomerEmail, TextStyle(color = SwFitTokens.swVarPink, fontSize = 13.sp))
        }
    }
    if (state.swVarDeleteBody == "load") {
        LaunchedEffect(Unit) {
            val notice = profileUseCase.swFuncDeleteNotice()
            state = state.copy(swVarDeleteBody = notice)
        }
    }
    if (state.swVarDeleteBody.isNotBlank() && state.swVarDeleteBody != "load" && !state.swVarConfirmDelete) {
        Column(
            Modifier.fillMaxSize().background(SwFitTokens.swVarScrim).padding(20.dp),
            verticalArrangement = Arrangement.Bottom,
        ) {
            Column(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp)).background(SwFitTokens.swVarSurface).padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                SwFitTokens.swFuncTitle("Delete Account", 22)
                SwFitTokens.swFuncText(state.swVarDeleteBody, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp))
                Row(Modifier.clickable { state = state.copy(swVarRead = !state.swVarRead) }, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    SwFitTokens.swFuncText(if (state.swVarRead) "☑" else "☐", TextStyle(color = SwFitTokens.swVarPink, fontSize = 16.sp))
                    SwFitTokens.swFuncText("I have read this", TextStyle(color = SwFitTokens.swVarInk, fontSize = 14.sp))
                }
                SwFitTokens.swFuncButton("Delete", enabled = state.swVarRead) { state = state.copy(swVarConfirmDelete = true) }
                SwFitTokens.swFuncSecondaryButton("Cancel") { state = state.copy(swVarDeleteBody = "", swVarRead = false) }
            }
        }
    }
    if (state.swVarConfirmDelete) {
        swFuncConfirmSheet(
            "Delete Account",
            state.swVarDeleteBody,
            "Delete",
            { state = state.copy(swVarConfirmDelete = false) },
        ) {
            state = state.copy(swVarConfirmDelete = false, swVarNotice = "Deleting…")
        }
    }
    if (state.swVarNotice == "Deleting…") {
        LaunchedEffect(Unit) {
            val result = profileUseCase.swFuncDeleteAccount()
            if (result is SwActionResult.SwOk) onLoggedOut() else {
                state = state.copy(swVarNotice = (result as? SwActionResult.SwFailed)?.swVarMessage ?: "Couldn't delete the account")
            }
        }
    }
    if (state.swVarConfirmLogout) {
        swFuncConfirmSheet("Log Out", "You will need to sign in again.", "Log Out", { state = state.copy(swVarConfirmLogout = false) }) {
            state = state.copy(swVarConfirmLogout = false, swVarNotice = "Leaving…")
        }
    }
    if (state.swVarNotice == "Leaving…") {
        LaunchedEffect(Unit) {
            profileUseCase.swFuncSignOut()
            onLoggedOut()
        }
    }
    if (state.swVarNotice.isNotBlank() && state.swVarNotice != "Deleting…" && state.swVarNotice != "Leaving…") {
        swFuncMessageSheet(state.swVarNotice) { state = state.copy(swVarNotice = "") }
    }
}

class SwVisitorsNode(
    buildContext: BuildContext,
    private val swVarOnBack: () -> Unit,
    private val swVarOnOpen: (String) -> Unit,
    private val swVarOnExplore: () -> Unit,
    private val swVarOnEdit: () -> Unit,
    private val swVarOnNeedVip: () -> Unit,
) : Node(
    buildContext = buildContext,
    view = object : NodeView {
        @Composable
        override fun View(modifier: Modifier) {
            swFuncVisitorsView(swVarOnBack, swVarOnOpen, swVarOnExplore, swVarOnEdit, swVarOnNeedVip, modifier)
        }
    },
)

@Composable
private fun swFuncVisitorsView(
    onBack: () -> Unit,
    onOpen: (String) -> Unit,
    onExplore: () -> Unit,
    onEdit: () -> Unit,
    onNeedVip: () -> Unit,
    modifier: Modifier,
    profileUseCase: SwProfileUseCase = koinInject(),
) {
    var people by rememberSaveable { mutableStateOf<List<SwVisitorRow>>(emptyList()) }
    var profile by rememberSaveable { mutableStateOf(SwProfileSnapshot()) }
    var loading by rememberSaveable { mutableStateOf(true) }
    LaunchedEffect(Unit) {
        profile = profileUseCase.swFuncLoad()
        people = profileUseCase.swFuncVisitors()
        loading = false
    }
    Column(modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            swFuncBackButton(onBack)
            SwFitTokens.swFuncTitle("Visitors", 22)
        }
        when {
            loading -> swFuncLoading("Loading visitors")
            people.isEmpty() -> Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                SwFitTokens.swFuncText("No Visitors Yet", TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 18.sp))
                SwFitTokens.swFuncButton("Explore Matches", onClick = onExplore)
                SwFitTokens.swFuncSecondaryButton("Enhance Profile", onClick = onEdit)
            }
            else -> LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(people, key = { it.swVarUserId }) { person ->
                    Row(
                        Modifier.fillMaxWidth().clickable {
                            if (profile.swVarVip) onOpen(person.swVarUserId) else onNeedVip()
                        }.padding(horizontal = 20.dp, vertical = 8.dp),
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        SwFitTokens.swFuncAvatar(person.swVarAvatar, person.swVarNickname, Modifier.size(52.dp), swVarCircle = true)
                        Column(Modifier.weight(1f)) {
                            SwFitTokens.swFuncText(person.swVarNickname, TextStyle(color = SwFitTokens.swVarInk, fontSize = 15.sp))
                            SwFitTokens.swFuncText(
                                listOfNotNull(person.swVarAge.takeIf { it.isNotBlank() }, if (person.swVarTimes > 0) "Seen ${person.swVarTimes}" else null).joinToString(" · "),
                                TextStyle(color = SwFitTokens.swVarMuted, fontSize = 13.sp),
                            )
                        }
                    }
                }
            }
        }
    }
}

class SwEditNode(
    buildContext: BuildContext,
    private val swVarOnBack: () -> Unit,
) : Node(
    buildContext = buildContext,
    view = object : NodeView {
        @Composable
        override fun View(modifier: Modifier) {
            swFuncEditView(swVarOnBack, modifier)
        }
    },
)

@Parcelize
private data class SwEditUiState(
    val swVarAvatar: String = "",
    val swVarAvatarPath: String = "",
    val swVarNickname: String = "",
    val swVarSign: String = "",
    val swVarTags: String = "",
    val swVarCovers: List<String> = emptyList(),
    val swVarPreview: String = "",
    val swVarNotice: String = "",
) : Parcelable

@Composable
private fun swFuncEditView(onBack: () -> Unit, modifier: Modifier, profileUseCase: SwProfileUseCase = koinInject()) {
    val context = LocalContext.current
    var state by rememberSaveable { mutableStateOf(SwEditUiState()) }
    val avatarPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        val path = uri?.let { context.swFuncCopyAvatar(it) } ?: return@rememberLauncherForActivityResult
        state = state.copy(swVarAvatarPath = path)
    }
    LaunchedEffect(Unit) {
        val profile = profileUseCase.swFuncLoad()
        state = state.copy(
            swVarAvatar = profile.swVarAvatar,
            swVarNickname = profile.swVarNickname,
            swVarSign = profile.swVarSign,
            swVarTags = profile.swVarTags.joinToString(", "),
            swVarCovers = profile.swVarCovers,
        )
    }
    Column(modifier.fillMaxSize().background(SwFitTokens.swVarCanvas).verticalScroll(rememberScrollState()).padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        swFuncBackButton(onBack)
        SwFitTokens.swFuncTitle("Edit Profile", 24)
        Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
            Box(
                Modifier
                    .size(88.dp)
                    .semantics { contentDescription = "Change avatar" }
                    .clickable { avatarPicker.launch("image/*") },
            ) {
                SwFitTokens.swFuncAvatar(state.swVarAvatar, "You", Modifier.fillMaxSize(), swVarCircle = true)
                Box(
                    Modifier
                        .align(Alignment.BottomEnd)
                        .size(28.dp)
                        .clip(CircleShape)
                        .background(SwFitTokens.swVarPink)
                        .border(2.dp, SwFitTokens.swVarCanvas, CircleShape),
                    contentAlignment = Alignment.Center,
                ) {
                    swFuncCameraMark()
                }
            }
        }
        if (state.swVarCovers.isNotEmpty()) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                state.swVarCovers.take(4).forEach { cover ->
                    Box(Modifier.size(72.dp).clip(RoundedCornerShape(12.dp)).clickable { state = state.copy(swVarPreview = cover) }) {
                        SwFitTokens.swFuncAvatar(cover, "Cover", Modifier.fillMaxSize())
                    }
                }
            }
        }
        SwFitTokens.swFuncField(state.swVarNickname, "Nickname") { state = state.copy(swVarNickname = it) }
        SwFitTokens.swFuncField(state.swVarSign, "About me") { state = state.copy(swVarSign = it) }
        SwFitTokens.swFuncField(state.swVarTags, "Interests, separated by commas") { state = state.copy(swVarTags = it) }
        SwFitTokens.swFuncButton("Save") { state = state.copy(swVarNotice = "Saving…") }
    }
    if (state.swVarAvatarPath.isNotBlank()) {
        val path = state.swVarAvatarPath
        LaunchedEffect(path) {
            when (val result = profileUseCase.swFuncUpdateAvatar(path)) {
                SwActionResult.SwOk -> {
                    val profile = profileUseCase.swFuncLoad()
                    state = state.copy(swVarAvatarPath = "", swVarAvatar = profile.swVarAvatar, swVarNotice = "Avatar updated")
                }
                is SwActionResult.SwFailed -> state = state.copy(swVarAvatarPath = "", swVarNotice = result.swVarMessage)
                else -> state = state.copy(swVarAvatarPath = "", swVarNotice = "Upload failed")
            }
        }
    }
    if (state.swVarPreview.isNotBlank()) {
        Box(Modifier.fillMaxSize().background(SwFitTokens.swVarScrim).clickable { state = state.copy(swVarPreview = "") }) {
            SwFitTokens.swFuncAvatar(state.swVarPreview, "Cover", Modifier.fillMaxWidth().padding(24.dp).size(420.dp))
        }
    }
    if (state.swVarNotice == "Saving…") {
        LaunchedEffect(state.swVarNickname, state.swVarSign) {
            val renamed = profileUseCase.swFuncRename(state.swVarNickname.trim())
            val tags = state.swVarTags.split(",").map { it.trim() }.filter { it.isNotEmpty() }
            val about = profileUseCase.swFuncSaveAbout(state.swVarSign.trim(), tags)
            val failed = listOf(renamed, about).filterIsInstance<SwActionResult.SwFailed>().firstOrNull()
            state = state.copy(swVarNotice = failed?.swVarMessage ?: "Saved")
        }
    }
    if (state.swVarNotice.isNotBlank() && state.swVarNotice != "Saving…") {
        swFuncMessageSheet(state.swVarNotice) {
            val close = state.swVarNotice == "Saved"
            state = state.copy(swVarNotice = "")
            if (close) onBack()
        }
    }
}

@Composable
private fun swFuncCameraMark() {
    Canvas(Modifier.size(14.dp)) {
        val ink = androidx.compose.ui.graphics.Color.White
        val stroke = Stroke(width = 1.4.dp.toPx(), cap = StrokeCap.Round)
        drawRoundRect(
            color = ink,
            topLeft = Offset(size.width * 0.08f, size.height * 0.28f),
            size = androidx.compose.ui.geometry.Size(size.width * 0.84f, size.height * 0.58f),
            cornerRadius = CornerRadius(2.dp.toPx(), 2.dp.toPx()),
            style = stroke,
        )
        val bump = Path().apply {
            moveTo(size.width * 0.32f, size.height * 0.28f)
            lineTo(size.width * 0.40f, size.height * 0.14f)
            lineTo(size.width * 0.60f, size.height * 0.14f)
            lineTo(size.width * 0.68f, size.height * 0.28f)
        }
        drawPath(bump, ink, style = stroke)
        drawCircle(
            color = ink,
            radius = size.width * 0.16f,
            center = Offset(size.width * 0.5f, size.height * 0.56f),
            style = stroke,
        )
    }
}

private fun android.content.Context.swFuncCopyAvatar(uri: Uri): String? {
    val file = File(cacheDir, "sw_avatar_${System.currentTimeMillis()}.jpg")
    return runCatching {
        contentResolver.openInputStream(uri)?.use { input ->
            file.outputStream().use { input.copyTo(it) }
        } ?: return null
        file.absolutePath
    }.getOrNull()
}

@Composable
private fun swFuncSettingRow(label: String, value: String, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(SwFitTokens.swVarCard).clickable(onClick = onClick).padding(16.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        SwFitTokens.swFuncText(label, TextStyle(color = SwFitTokens.swVarInk, fontSize = 15.sp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            if (value.isNotBlank()) SwFitTokens.swFuncText(value, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 13.sp))
            swFuncChevron()
        }
    }
}
