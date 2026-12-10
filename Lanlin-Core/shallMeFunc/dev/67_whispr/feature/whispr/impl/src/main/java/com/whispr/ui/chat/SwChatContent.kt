package com.whispr.ui.chat

import android.content.Context
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.Image
import androidx.compose.material.icons.outlined.Send
import androidx.compose.material.icons.outlined.Videocam
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.Image
import com.whispr.api.SwDestination
import com.whispr.domain.social.SwActionResult
import com.whispr.domain.social.SwChatItem
import com.whispr.domain.social.SwChatUseCase
import com.whispr.domain.social.SwReportReason
import com.whispr.host.SwHostConfig
import com.whispr.ui.chrome.Avatar
import com.whispr.ui.chrome.CropImage
import com.whispr.ui.chrome.Field
import com.whispr.ui.chrome.ReportSheet
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.StatusBlock
import com.whispr.ui.chrome.TokenText
import com.whispr.ui.chrome.TrackLoading
import com.whispr.ui.token.LocalTokens
import com.whispr.ui.token.SwTokens
import java.io.File
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.launch

data class SwChatState(
    val nickname: String,
    val avatar: String,
    val subtitle: String,
    val lines: List<SwChatItem>,
    val draft: String = "",
    val notice: String = "",
    val menu: Boolean = false,
    val reporting: Boolean = false,
    val reasons: List<SwReportReason> = emptyList(),
    val picked: String = "",
    val note: String = "",
)

sealed interface SwChatUiModel {
    data object SwLoading : SwChatUiModel
    data class SwReady(val state: SwChatState) : SwChatUiModel
    data class SwError(val message: String) : SwChatUiModel
}

class SwChatPresenter(
    private val useCase: SwChatUseCase,
    private val destination: SwDestination.SwChat,
    private val onBack: () -> Unit,
    private val onOpenProfile: () -> Unit,
) {
    var uiModel by mutableStateOf<SwChatUiModel>(SwChatUiModel.SwLoading)
        private set
    private var started = false
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    fun start() {
        if (started) return
        started = true
        scope.launch { load() }
        scope.launch {
            useCase.swFuncIncoming().collect { incoming ->
                if (incoming.swVarRelationId == destination.relationId) load()
            }
        }
    }

    fun intent(block: SwChatIntent.() -> Unit) {
        val ready = uiModel as? SwChatUiModel.SwReady
        SwChatIntent(
            onRetry = { scope.launch { load() } },
            onBack = onBack,
            onOpenProfile = onOpenProfile,
            onDraft = { text -> ready?.let { uiModel = it.copy(state = it.state.copy(draft = text)) } },
            onSend = { scope.launch { sendText() } },
            onMedia = { path, video -> scope.launch { sendMedia(path, video) } },
            onMenu = { updateReady { it.copy(menu = !it.menu) } },
            onReport = { scope.launch { openReport() } },
            onCloseReport = { updateReady { it.copy(reporting = false) } },
            onPickReason = { type -> updateReady { it.copy(picked = type) } },
            onNote = { text -> updateReady { it.copy(note = text) } },
            onSubmitReport = { scope.launch { submitReport() } },
            onBlock = { scope.launch { block() } },
        ).block()
    }

    private suspend fun load() {
        val draft = (uiModel as? SwChatUiModel.SwReady)?.state?.draft.orEmpty()
        if (uiModel !is SwChatUiModel.SwReady) uiModel = SwChatUiModel.SwLoading
        uiModel = try {
            val (detail, lines) = useCase.swFuncOpen(destination.relationId)
            val card = detail?.swVarCard
            SwChatUiModel.SwReady(
                SwChatState(
                    nickname = card?.swVarNickname?.ifBlank { destination.nickname } ?: destination.nickname,
                    avatar = card?.swVarAvatar?.ifBlank { destination.avatar } ?: destination.avatar,
                    subtitle = detail?.swVarCity.orEmpty(),
                    lines = lines,
                    draft = draft,
                ),
            )
        } catch (error: Exception) {
            SwChatUiModel.SwError(error.message ?: "Couldn't load messages")
        }
    }

    private suspend fun sendText() {
        val ready = uiModel as? SwChatUiModel.SwReady ?: return
        val body = ready.state.draft.trim()
        if (body.isEmpty()) return
        uiModel = ready.copy(state = ready.state.copy(draft = ""))
        val result = useCase.swFuncSend(destination.relationId, destination.userId, ready.state.nickname, ready.state.avatar, body)
        if (result is SwActionResult.SwFailed) {
            uiModel = ready.copy(state = ready.state.copy(draft = body, notice = result.swVarMessage))
        } else {
            load()
        }
    }

    private fun updateReady(block: (SwChatState) -> SwChatState) {
        val ready = uiModel as? SwChatUiModel.SwReady ?: return
        uiModel = ready.copy(state = block(ready.state))
    }

    private suspend fun openReport() {
        val ready = uiModel as? SwChatUiModel.SwReady ?: return
        val reasons = ready.state.reasons.ifEmpty { useCase.swFuncReportReasons() }
        uiModel = ready.copy(state = ready.state.copy(menu = false, reporting = true, reasons = reasons))
    }

    private suspend fun submitReport() {
        val ready = uiModel as? SwChatUiModel.SwReady ?: return
        val type = ready.state.picked
        if (type.isBlank()) return
        val result = useCase.swFuncReport(destination.userId, listOf(type), ready.state.note.trim())
        val notice = if (result is SwActionResult.SwFailed) result.swVarMessage else "Report sent"
        uiModel = ready.copy(state = ready.state.copy(reporting = false, picked = "", note = "", notice = notice))
    }

    private suspend fun block() {
        val ready = uiModel as? SwChatUiModel.SwReady
        val result = useCase.swFuncBlock(
            destination.userId,
            destination.relationId,
            ready?.state?.nickname.orEmpty(),
            ready?.state?.avatar.orEmpty(),
        )
        if (result is SwActionResult.SwFailed) {
            updateReady { it.copy(menu = false, notice = result.swVarMessage) }
        } else {
            com.whispr.ui.shell.refreshThreadList()
            onBack()
        }
    }

    private suspend fun sendMedia(path: String, video: Boolean) {
        val ready = uiModel as? SwChatUiModel.SwReady ?: return
        val local = SwChatItem("local-$path", true, path, if (video) "Video" else "Pic", path)
        uiModel = ready.copy(state = ready.state.copy(lines = ready.state.lines + local, notice = ""))
        val result = useCase.swFuncSendMedia(destination.relationId, destination.userId, ready.state.nickname, ready.state.avatar, path, video)
        if (result is SwActionResult.SwFailed) {
            val current = uiModel as? SwChatUiModel.SwReady ?: return
            uiModel = current.copy(state = current.state.copy(notice = result.swVarMessage))
        } else {
            load()
        }
    }
}

class SwChatIntent(
    val onRetry: () -> Unit,
    val onBack: () -> Unit,
    val onOpenProfile: () -> Unit,
    val onDraft: (String) -> Unit,
    val onSend: () -> Unit,
    val onMedia: (String, Boolean) -> Unit,
    val onMenu: () -> Unit,
    val onReport: () -> Unit,
    val onCloseReport: () -> Unit,
    val onPickReason: (String) -> Unit,
    val onNote: (String) -> Unit,
    val onSubmitReport: () -> Unit,
    val onBlock: () -> Unit,
)

@Composable
fun ChatContent(model: SwChatUiModel, intent: (SwChatIntent.() -> Unit) -> Unit) {
    val tokens = LocalTokens.current
    val context = LocalContext.current
    val photo = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        uri?.let { copyToCache(context, it) }?.let { intent { onMedia(it, false) } }
    }
    val video = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        uri?.let { copyToCache(context, it) }?.let { intent { onMedia(it, true) } }
    }
    ScreenBackground {
        Box(Modifier.fillMaxSize()) {
        Column(Modifier.fillMaxSize()) {
            when (model) {
                SwChatUiModel.SwLoading -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { TrackLoading() }
                is SwChatUiModel.SwError -> {
                    Header("", "", "Chat", tokens, onBack = { intent { onBack() } })
                    StatusBlock(Icons.Outlined.ErrorOutline, "Something went wrong", model.message, "Retry") { intent { onRetry() } }
                }
                is SwChatUiModel.SwReady -> {
                    Header(model.state.avatar, model.state.subtitle, model.state.nickname, tokens, { intent { onOpenProfile() } }, { intent { onBack() } }, { intent { onMenu() } })
                    val list = rememberLazyListState()
                    LazyColumn(
                        state = list,
                        modifier = Modifier.weight(1f).padding(horizontal = tokens.spaceMedium),
                        verticalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
                    ) {
                        items(model.state.lines, key = { it.swVarId }) { line -> Bubble(line, model.state.avatar, model.state.nickname, tokens) }
                    }
                    if (model.state.notice.isNotBlank()) TokenText(model.state.notice, tokens.cardSubtitle)
                    val title = model.state.nickname
                    val team = title.equals("${SwHostConfig.swVarDisplayName} Team", ignoreCase = true) ||
                        title.equals("${SwHostConfig.swVarProductName} Team", ignoreCase = true)
                    if (!team) {
                        Row(
                            Modifier.fillMaxWidth().padding(tokens.spaceMedium),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
                        ) {
                            MediaButton(Icons.Outlined.Image, "Photo", tokens) { photo.launch("image/*") }
                            MediaButton(Icons.Outlined.Videocam, "Video", tokens) { video.launch("video/*") }
                            Box(Modifier.weight(1f)) {
                                Field(model.state.draft, "Share your thoughts...", { intent { onDraft(it) } })
                            }
                            Box(
                                Modifier.size(tokens.iconButton).clip(RoundedCornerShape(tokens.radiusCircle)).background(tokens.moodCalm).clickable { intent { onSend() } },
                                contentAlignment = Alignment.Center,
                            ) {
                                Image(Icons.Outlined.Send, contentDescription = "Send", modifier = Modifier.size(20.dp), colorFilter = ColorFilter.tint(tokens.backgroundStart))
                            }
                        }
                    }
                }
            }
        }
        if (model is SwChatUiModel.SwReady && model.state.menu) {
            Box(Modifier.fillMaxSize().clickable { intent { onMenu() } }) {
                Column(
                    Modifier.align(Alignment.TopEnd).padding(tokens.spaceMedium).clip(RoundedCornerShape(tokens.radiusMedium)).background(tokens.cardBase),
                ) {
                    Box(Modifier.clickable { intent { onReport() } }.padding(tokens.spaceMedium)) { TokenText("Report", tokens.listTitle) }
                    Box(Modifier.clickable { intent { onBlock() } }.padding(tokens.spaceMedium)) { TokenText("Block", tokens.listTitle) }
                }
            }
        }
        if (model is SwChatUiModel.SwReady && model.state.reporting) {
            ReportSheet(model.state.reasons, model.state.picked, model.state.note, { intent { onPickReason(it) } }, { intent { onNote(it) } }, { intent { onCloseReport() } }, { intent { onSubmitReport() } })
        }
        }
    }
}

@Composable
private fun Header(avatar: String, subtitle: String, name: String, tokens: SwTokens, onProfile: () -> Unit = {}, onBack: () -> Unit, onMenu: (() -> Unit)? = null) {
    Row(
        Modifier.fillMaxWidth().background(tokens.backgroundStart.copy(alpha = 0.9f)).padding(horizontal = tokens.spaceSmall, vertical = tokens.spaceSmall),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(tokens.iconButton).clickable(onClick = onBack), contentAlignment = Alignment.Center) {
            androidx.compose.foundation.Canvas(Modifier.size(20.dp)) {
                drawLine(tokens.textPrimary, androidx.compose.ui.geometry.Offset(size.width * 0.7f, size.height * 0.15f), androidx.compose.ui.geometry.Offset(size.width * 0.25f, size.height * 0.5f), strokeWidth = 2.dp.toPx(), cap = androidx.compose.ui.graphics.StrokeCap.Round)
                drawLine(tokens.textPrimary, androidx.compose.ui.geometry.Offset(size.width * 0.25f, size.height * 0.5f), androidx.compose.ui.geometry.Offset(size.width * 0.7f, size.height * 0.85f), strokeWidth = 2.dp.toPx(), cap = androidx.compose.ui.graphics.StrokeCap.Round)
            }
        }
        Box(Modifier.clickable(onClick = onProfile)) { Avatar(avatar, name, tokens.avatarMedium) }
        Column(Modifier.padding(start = tokens.spaceSmall).weight(1f)) {
            TokenText(name, tokens.listTitle, maxLines = 1)
            if (subtitle.isNotBlank()) TokenText(subtitle, tokens.timestamp, maxLines = 1)
        }
        if (onMenu != null) {
            Box(Modifier.clickable(onClick = onMenu).padding(horizontal = tokens.spaceMedium)) {
                TokenText("···", tokens.listTitle)
            }
        }
    }
}

@Composable
private fun Bubble(line: SwChatItem, otherAvatar: String, name: String, tokens: SwTokens) {
    val mine = line.swVarMine
    Row(Modifier.fillMaxWidth(), horizontalArrangement = if (mine) Arrangement.End else Arrangement.Start) {
        if (!mine) {
            Avatar(otherAvatar, name, tokens.avatarSmall)
            Box(Modifier.size(tokens.spaceSmall))
        }
        Column(
            Modifier
                .widthIn(max = 280.dp)
                .clip(RoundedCornerShape(tokens.radiusMedium))
                .background(if (mine) tokens.bubbleUser else tokens.bubbleAi)
                .padding(tokens.spaceSmall),
        ) {
            if (line.swVarKind == "Pic" || line.swVarKind == "Video") {
                CropImage(line.swVarCover.ifBlank { line.swVarBody }, Modifier.fillMaxWidth().size(160.dp), if (line.swVarKind == "Video") "Video" else "Photo")
            } else {
                TokenText(line.swVarBody, tokens.bubbleText.copy(color = if (mine) tokens.backgroundStart else tokens.textPrimary))
            }
        }
    }
}

@Composable
private fun MediaButton(icon: androidx.compose.ui.graphics.vector.ImageVector, label: String, tokens: SwTokens, onClick: () -> Unit) {
    Box(Modifier.size(tokens.iconButton).clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        Image(icon, contentDescription = label, modifier = Modifier.size(24.dp), colorFilter = ColorFilter.tint(tokens.textSecondary))
    }
}

private fun copyToCache(context: Context, uri: Uri): String? = runCatching {
    val file = File(context.cacheDir, "whispr-${System.currentTimeMillis()}")
    context.contentResolver.openInputStream(uri)?.use { input -> file.outputStream().use { input.copyTo(it) } }
    file.absolutePath
}.getOrNull()

private class SwChatPreviewProvider : PreviewParameterProvider<SwChatUiModel> {
    override val values = sequenceOf(
        SwChatUiModel.SwReady(SwChatState("Avery", "", "nearby", listOf(SwChatItem("1", false, "Hello")))),
        SwChatUiModel.SwError("Couldn't load messages"),
    )
}

@Preview
@Composable
private fun ChatPreview(@PreviewParameter(SwChatPreviewProvider::class) model: SwChatUiModel) {
    androidx.compose.runtime.CompositionLocalProvider(LocalTokens provides SwTokens.whispr()) {
        ChatContent(model) {}
    }
}
