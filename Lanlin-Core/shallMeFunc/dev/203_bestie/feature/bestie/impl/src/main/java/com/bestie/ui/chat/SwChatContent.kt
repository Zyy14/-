package com.bestie.ui.chat

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import androidx.compose.ui.unit.dp
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.Image
import androidx.compose.material.icons.outlined.Send
import androidx.compose.material.icons.outlined.Videocam
import com.bestie.domain.social.SwActionResult
import com.bestie.domain.social.SwChatItem
import com.bestie.domain.social.SwChatUseCase
import com.bestie.domain.social.SwThreadItem
import com.bestie.host.SwHostConfig
import com.bestie.ui.chrome.swFuncAvatar
import com.bestie.ui.chrome.swFuncCropImage
import com.bestie.ui.chrome.swFuncEmptyBlock
import com.bestie.ui.chrome.swFuncGlyph
import com.bestie.ui.chrome.swFuncLabel
import com.bestie.ui.chrome.swFuncModelBody
import com.bestie.ui.chrome.swFuncPagedBody
import com.bestie.ui.chrome.swFuncPrimaryButton
import com.bestie.ui.chrome.swFuncScrimDialog
import com.bestie.ui.chrome.swFuncCopyToCache
import com.bestie.ui.chrome.swFuncPullDown
import com.bestie.ui.model.SwUiModel
import com.bestie.ui.model.swFuncIntent
import com.bestie.ui.shell.SwNotifyEntry
import com.bestie.ui.token.SwTokens
import kotlinx.coroutines.launch

class SwChatListState(
    val swVarThreads: List<SwThreadItem>,
    var swVarOnOpen: (SwThreadItem) -> Unit = {},
    var swVarOnRefresh: () -> Unit = {},
)

class SwThreadState(
    val swVarTitle: String,
    val swVarAvatar: String,
    val swVarLines: List<SwChatItem>,
    val swVarDraft: String,
    val swVarShowInput: Boolean,
    val swVarNotice: String,
    var swVarOnBack: () -> Unit = {},
    var swVarOnDraft: (String) -> Unit = {},
    var swVarOnSend: () -> Unit = {},
    var swVarOnPhoto: (String) -> Unit = {},
    var swVarOnVideo: (String) -> Unit = {},
    var swVarOnDismiss: () -> Unit = {},
)

class SwVoiceState(
    val swVarName: String,
    val swVarAvatar: String,
    val swVarLive: Boolean,
    val swVarSeconds: Int,
    var swVarOnBack: () -> Unit = {},
    var swVarOnToggle: () -> Unit = {},
)

class SwChatListPresenter(private val chat: SwChatUseCase, private val onOpen: (SwThreadItem) -> Unit) {
    @Composable
    fun swFuncPresent(): SwUiModel<SwChatListState> {
        var swVarThreads by remember { mutableStateOf<List<SwThreadItem>?>(null) }
        var swVarError by remember { mutableStateOf<String?>(null) }
        var swVarGeneration by remember { mutableIntStateOf(0) }
        LaunchedEffect(swVarGeneration) {
            runCatching { chat.swFuncThreads() }
                .onSuccess { swVarThreads = it; swVarError = null }
                .onFailure { swVarError = it.message ?: "Couldn't load chats" }
        }
        if (swVarThreads == null && swVarError == null) return SwUiModel.SwLoading
        if (swVarThreads == null) return SwUiModel.SwError(swVarError ?: "Couldn't load chats") { swVarGeneration++ }
        val openThread = onOpen
        return SwUiModel.SwReady(SwChatListState(swVarThreads.orEmpty()).swFuncIntent {
            swVarOnOpen = openThread
            swVarOnRefresh = { swVarGeneration++ }
        })
    }
}

class SwThreadPresenter(
    private val chat: SwChatUseCase,
    private val userId: String,
    private val relationId: String,
    private val nickname: String,
    private val avatar: String,
    private val onBack: () -> Unit,
) {
    @Composable
    fun swFuncPresent(): SwUiModel<SwThreadState> {
        var swVarLines by remember { mutableStateOf<List<SwChatItem>?>(null) }
        var swVarHeaderAvatar by remember { mutableStateOf(avatar) }
        var swVarDraft by remember { mutableStateOf("") }
        var swVarNotice by remember { mutableStateOf("") }
        val swVarScope = rememberCoroutineScope()
        val title = nickname.ifBlank { "Chat" }
        val team = title.equals("${SwHostConfig.swVarDisplayName} Team", true) || title.equals("${SwHostConfig.swVarProductName} Team", true)
        LaunchedEffect(relationId) {
            val opened = runCatching { chat.swFuncOpen(relationId) }.getOrNull()
            swVarHeaderAvatar = opened?.first?.swVarCard?.swVarAvatar?.ifBlank { avatar } ?: avatar
            swVarLines = opened?.second.orEmpty()
        }
        LaunchedEffect(relationId) {
            chat.swFuncIncoming().collect { incoming ->
                if (incoming.swVarRelationId == relationId) {
                    swVarLines = swVarLines.orEmpty() + incoming.swVarItem
                }
            }
        }
        fun swFuncReload() {
            swVarScope.launch {
                swVarLines = runCatching { chat.swFuncOpen(relationId).second }.getOrElse { swVarLines.orEmpty() }
            }
        }
        val state = SwThreadState(title, swVarHeaderAvatar, swVarLines.orEmpty(), swVarDraft, !team, swVarNotice)
        if (swVarLines == null) return SwUiModel.SwLoading
        val leave = onBack
        return SwUiModel.SwReady(state.swFuncIntent {
            this.swVarOnBack = leave
            swVarOnDraft = { swVarDraft = it }
            swVarOnSend = {
                val body = swVarDraft.trim()
                if (body.isNotEmpty()) {
                swVarDraft = ""
                swVarScope.launch {
                    when (val result = chat.swFuncSend(relationId, userId, nickname, avatar, body)) {
                        is SwActionResult.SwFailed -> swVarNotice = result.swVarMessage
                        else -> swFuncReload()
                    }
                }
                }
            }
            swVarOnPhoto = { path ->
                swVarLines = swVarLines.orEmpty() + SwChatItem(swVarId = "local-$path", swVarMine = true, swVarBody = path, swVarKind = "Pic")
                swVarScope.launch {
                    when (val result = chat.swFuncSendMedia(relationId, userId, nickname, avatar, path, false)) {
                        is SwActionResult.SwFailed -> swVarNotice = result.swVarMessage
                        else -> swFuncReload()
                    }
                }
            }
            swVarOnVideo = { path ->
                swVarLines = swVarLines.orEmpty() + SwChatItem(swVarId = "local-$path", swVarMine = true, swVarBody = path, swVarKind = "Video")
                swVarScope.launch {
                    when (val result = chat.swFuncSendMedia(relationId, userId, nickname, avatar, path, true)) {
                        is SwActionResult.SwFailed -> swVarNotice = result.swVarMessage
                        else -> swFuncReload()
                    }
                }
            }
            swVarOnDismiss = { swVarNotice = "" }
        })
    }
}

class SwVoicePresenter(private val name: String, private val avatar: String, private val onBack: () -> Unit) {
    @Composable
    fun swFuncPresent(): SwUiModel<SwVoiceState> {
        var swVarLive by remember { mutableStateOf(false) }
        var swVarSeconds by remember { mutableIntStateOf(0) }
        LaunchedEffect(swVarLive) {
            while (swVarLive) {
                kotlinx.coroutines.delay(1000)
                swVarSeconds++
            }
        }
        val leave = onBack
        return SwUiModel.SwReady(SwVoiceState(name, avatar, swVarLive, swVarSeconds).swFuncIntent {
            this.swVarOnBack = {
                swVarLive = false
                leave()
            }
            swVarOnToggle = { swVarLive = !swVarLive }
        })
    }
}

@Composable
fun swFuncChatListContent(model: SwUiModel<SwChatListState>, modifier: Modifier = Modifier) {
    Column(modifier.fillMaxSize().background(SwTokens.beige)) {
        Box(Modifier.fillMaxWidth().background(SwTokens.cream).padding(SwTokens.spaceL)) {
            swFuncLabel("Chat", SwTokens.titleLarge)
        }
        SwNotifyEntry(com.bestie.internal.SwRuntime.swFuncGet().profileUseCase)
        swFuncModelBody(model) { state ->
            if (state.swVarThreads.isEmpty()) {
                BoxWithConstraints(Modifier.fillMaxWidth().weight(1f)) {
                    val viewport = maxHeight
                    Column(
                        Modifier
                            .fillMaxWidth()
                            .height(viewport)
                            .swFuncPullDown { state.swVarOnRefresh() }
                            .verticalScroll(rememberScrollState()),
                    ) {
                        Box(Modifier.fillMaxWidth().height(viewport)) {
                            swFuncEmptyBlock(Icons.Outlined.ChatBubbleOutline, "No Conversations Yet", "Start chatting with your Bestie")
                        }
                        Spacer(Modifier.height(SwTokens.hairline))
                    }
                }
            } else {
                LazyColumn(Modifier.weight(1f).swFuncPullDown { state.swVarOnRefresh() }) {
                    items(state.swVarThreads, key = { it.swVarRelationId }) { thread ->
                        Row(
                            Modifier
                                .fillMaxWidth()
                                .background(SwTokens.cream)
                                .clickable { state.swVarOnOpen(thread) }
                                .padding(horizontal = SwTokens.spaceL, vertical = SwTokens.spaceM),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Box {
                                swFuncAvatar(thread.swVarAvatar, thread.swVarNickname, Modifier.size(SwTokens.avatarList))
                                if (thread.swVarOnline) {
                                    Box(
                                        Modifier
                                            .align(Alignment.BottomEnd)
                                            .size(SwTokens.onlineBadge)
                                            .clip(CircleShape)
                                            .background(SwTokens.emotionHappy)
                                            .border(SwTokens.stroke, SwTokens.white, CircleShape),
                                    )
                                }
                            }
                            Column(Modifier.weight(1f).padding(start = SwTokens.spaceM)) {
                                swFuncLabel(thread.swVarNickname, SwTokens.bodyLarge.copy(color = SwTokens.white, fontWeight = FontWeight.W600))
                                swFuncLabel(thread.swVarLastMessage, SwTokens.bodyMedium.copy(color = SwTokens.grayDark))
                            }
                        }
                        Box(Modifier.fillMaxWidth().height(1.dp).background(SwTokens.grayMilk))
                    }
                }
            }
        }
    }
}

@Composable
fun swFuncThreadContent(
    model: SwUiModel<SwThreadState>,
    title: String,
    avatar: String,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val ready = (model as? SwUiModel.SwReady)?.swVarState
    val swVarPhoto = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        val swVarPath = uri?.let { context.swFuncCopyToCache(it, "jpg") } ?: return@rememberLauncherForActivityResult
        ready?.swVarOnPhoto?.invoke(swVarPath)
    }
    val swVarVideo = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        val swVarPath = uri?.let { context.swFuncCopyToCache(it, "mp4") } ?: return@rememberLauncherForActivityResult
        ready?.swVarOnVideo?.invoke(swVarPath)
    }
    swFuncPagedBody(title.ifBlank { "Chat" }, onBack, model, modifier, trailing = {
        swFuncAvatar(ready?.swVarAvatar ?: avatar, title, Modifier.size(SwTokens.avatarHeader))
    }) { state ->
        val swVarList = rememberLazyListState()
        LaunchedEffect(state.swVarLines.size) {
            if (state.swVarLines.isNotEmpty()) swVarList.animateScrollToItem(state.swVarLines.lastIndex)
        }
        Column(Modifier.fillMaxSize().background(SwTokens.black)) {
            LazyColumn(state = swVarList, modifier = Modifier.weight(1f).padding(SwTokens.spaceM), verticalArrangement = Arrangement.spacedBy(SwTokens.spaceM)) {
                items(state.swVarLines, key = { it.swVarId }) { line -> swFuncBubble(line, state.swVarAvatar, state.swVarTitle) }
            }
            if (state.swVarShowInput) {
                Row(
                    Modifier.fillMaxWidth().background(SwTokens.cream).padding(SwTokens.spaceM),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(Modifier.size(SwTokens.iconLarge).clip(CircleShape).clickable { swVarPhoto.launch("image/*") }, contentAlignment = Alignment.Center) {
                        swFuncGlyph(Icons.Outlined.Image, SwTokens.pinkLight, "Photo")
                    }
                    Box(Modifier.size(SwTokens.iconLarge).clip(CircleShape).clickable { swVarVideo.launch("video/*") }, contentAlignment = Alignment.Center) {
                        swFuncGlyph(Icons.Outlined.Videocam, SwTokens.pinkLight, "Video")
                    }
                    BasicTextField(
                        value = state.swVarDraft,
                        onValueChange = state.swVarOnDraft,
                        textStyle = SwTokens.bodyLarge.copy(color = SwTokens.white),
                        modifier = Modifier
                            .weight(1f)
                            .clip(RoundedCornerShape(SwTokens.radiusL))
                            .background(SwTokens.grayWarm)
                            .padding(horizontal = SwTokens.spaceM, vertical = SwTokens.spaceS),
                        decorationBox = { inner ->
                            Box {
                                if (state.swVarDraft.isEmpty()) swFuncLabel("Type a message...", SwTokens.bodyMedium)
                                inner()
                            }
                        },
                    )
                    Spacer(Modifier.width(SwTokens.spaceS))
                    Box(Modifier.size(SwTokens.iconSend).clip(CircleShape).background(SwTokens.glow).clickable(onClick = state.swVarOnSend), contentAlignment = Alignment.Center) {
                        swFuncGlyph(Icons.Outlined.Send, SwTokens.white, "Send")
                    }
                }
            }
            if (state.swVarNotice.isNotEmpty()) {
                swFuncScrimDialog {
                    swFuncLabel(state.swVarNotice, SwTokens.bodyLarge.copy(color = SwTokens.white))
                    swFuncPrimaryButton("OK", state.swVarOnDismiss)
                }
            }
        }
    }
}

@Composable
private fun swFuncBubble(line: SwChatItem, avatar: String, name: String) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = if (line.swVarMine) Arrangement.End else Arrangement.Start) {
        if (!line.swVarMine) {
            swFuncAvatar(avatar, name, Modifier.size(SwTokens.avatarBubble))
            Spacer(Modifier.width(SwTokens.spaceS))
        }
        Column(horizontalAlignment = if (line.swVarMine) Alignment.End else Alignment.Start) {
            Box(
                Modifier
                    .clip(
                        RoundedCornerShape(
                            topStart = SwTokens.radiusPill,
                            topEnd = SwTokens.radiusPill,
                            bottomStart = if (line.swVarMine) SwTokens.radiusPill else SwTokens.spaceXs,
                            bottomEnd = if (line.swVarMine) SwTokens.spaceXs else SwTokens.radiusPill,
                        ),
                    )
                    .background(if (line.swVarMine) SwTokens.pinkGlow else SwTokens.cream)
                    .padding(horizontal = SwTokens.spaceM, vertical = SwTokens.radiusChip),
            ) {
                if (line.swVarKind == "Pic" || line.swVarKind == "Video") {
                    Column {
                        swFuncCropImage(if (line.swVarKind == "Video") line.swVarCover.ifBlank { line.swVarBody } else line.swVarBody, line.swVarKind, Modifier.size(160.dp, 120.dp))
                        swFuncLabel(if (line.swVarKind == "Video") "Video" else "Photo", SwTokens.caption)
                    }
                } else {
                    swFuncLabel(line.swVarBody, SwTokens.bodyMedium.copy(color = SwTokens.white))
                }
            }
        }
    }
}

@Composable
fun swFuncVoiceContent(model: SwUiModel<SwVoiceState>, modifier: Modifier = Modifier) {
    swFuncModelBody(model) { state ->
        Box(modifier.fillMaxSize()) {
            swFuncCropImage(state.swVarAvatar, state.swVarName, Modifier.fillMaxSize())
            Box(Modifier.fillMaxSize().background(SwTokens.black.copy(alpha = 0.45f)))
            Column(Modifier.fillMaxSize().padding(SwTokens.spaceM), horizontalAlignment = Alignment.CenterHorizontally) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.clickable(onClick = state.swVarOnBack).padding(SwTokens.spaceS)) { swFuncLabel("‹", SwTokens.titleMedium) }
                    Spacer(Modifier.weight(1f))
                    swFuncLabel(state.swVarName, SwTokens.titleMedium)
                    Spacer(Modifier.weight(1f))
                    Spacer(Modifier.size(SwTokens.spaceXxl))
                }
                Spacer(Modifier.weight(1f))
                swFuncAvatar(state.swVarAvatar, state.swVarName, Modifier.size(140.dp))
                Spacer(Modifier.height(SwTokens.spaceL))
                swFuncLabel(if (state.swVarLive) swFuncFormatCall(state.swVarSeconds) else "Ready when you are", SwTokens.bodyLarge.copy(color = SwTokens.white))
                Spacer(Modifier.weight(1f))
                swFuncPrimaryButton(if (state.swVarLive) "End call" else "Start call", state.swVarOnToggle)
            }
        }
    }
}

private fun swFuncFormatCall(seconds: Int): String {
    val minutes = seconds / 60
    val rest = seconds % 60
    return "%02d:%02d".format(minutes, rest)
}

private class SwChatListPreviewProvider : PreviewParameterProvider<SwUiModel<SwChatListState>> {
    override val values = sequenceOf(
        SwUiModel.SwLoading,
        SwUiModel.SwReady(SwChatListState(emptyList())),
        SwUiModel.SwReady(SwChatListState(listOf(SwThreadItem("1", "r", "Mira", "", "Photo", true)))),
    )
}

@Preview
@Composable
private fun swFuncChatListPreview(@PreviewParameter(SwChatListPreviewProvider::class) model: SwUiModel<SwChatListState>) {
    swFuncChatListContent(model)
}
