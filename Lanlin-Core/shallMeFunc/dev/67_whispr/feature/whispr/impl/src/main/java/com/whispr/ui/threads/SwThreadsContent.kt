package com.whispr.ui.threads

import android.Manifest
import android.content.Intent
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Chat
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalInspectionMode
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import com.whispr.domain.social.SwChatUseCase
import com.whispr.domain.social.SwThreadItem
import com.whispr.ui.chrome.Avatar
import com.whispr.ui.chrome.CardSurface
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.StatusBlock
import com.whispr.ui.chrome.TokenText
import com.whispr.ui.chrome.TrackLoading
import com.whispr.ui.shell.notificationsOn
import com.whispr.ui.token.LocalTokens
import com.whispr.ui.token.SwTokens
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

data class SwThreadsState(val threads: List<SwThreadItem>, val refreshing: Boolean = false)

sealed interface SwThreadsUiModel {
    data object SwLoading : SwThreadsUiModel
    data class SwReady(val state: SwThreadsState) : SwThreadsUiModel
    data class SwError(val message: String) : SwThreadsUiModel
}

class SwThreadsPresenter(private val useCase: SwChatUseCase, private val onOpen: (SwThreadItem) -> Unit) {
    var uiModel by mutableStateOf<SwThreadsUiModel>(SwThreadsUiModel.SwLoading)
        private set
    private var started = false
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    fun start() {
        if (started) return
        started = true
        scope.launch { load(false) }
    }

    fun intent(block: SwThreadsIntent.() -> Unit) {
        SwThreadsIntent(
            onRetry = { scope.launch { load(false) } },
            onRefresh = { scope.launch { load(true) } },
            onOpen = onOpen,
        ).block()
    }

    private suspend fun load(refresh: Boolean) {
        val previous = (uiModel as? SwThreadsUiModel.SwReady)?.state?.threads
        if (previous == null) uiModel = SwThreadsUiModel.SwLoading else uiModel = SwThreadsUiModel.SwReady(SwThreadsState(previous, true))
        uiModel = try {
            SwThreadsUiModel.SwReady(SwThreadsState(useCase.swFuncThreads()))
        } catch (error: Exception) {
            if (refresh && previous != null) SwThreadsUiModel.SwReady(SwThreadsState(previous))
            else SwThreadsUiModel.SwError(error.message ?: "Couldn't load conversations")
        }
    }
}

class SwThreadsIntent(val onRetry: () -> Unit, val onRefresh: () -> Unit, val onOpen: (SwThreadItem) -> Unit)

@Composable
fun ThreadsContent(
    model: SwThreadsUiModel,
    intent: (SwThreadsIntent.() -> Unit) -> Unit,
    accessReady: Boolean = true,
    onNotify: (Boolean) -> Unit = {},
) {
    val tokens = LocalTokens.current
    val context = LocalContext.current
    val preview = LocalInspectionMode.current
    var enabled by remember { mutableStateOf(if (preview) true else notificationsOn(context)) }
    var askedSystem by remember { mutableStateOf(false) }
    var awaitingSettings by remember { mutableStateOf(false) }
    val lifecycleOwner = LocalLifecycleOwner.current
    val notifyLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        enabled = granted || notificationsOn(context)
        onNotify(enabled)
        if (!enabled) awaitingSettings = false
    }
    DisposableEffect(lifecycleOwner, awaitingSettings) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                val on = notificationsOn(context)
                enabled = on
                if (awaitingSettings) {
                    awaitingSettings = false
                    onNotify(on)
                }
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }
    LaunchedEffect(accessReady) {
        if (!accessReady || preview) return@LaunchedEffect
        enabled = notificationsOn(context)
    }
    val requestNotify = {
        if (Build.VERSION.SDK_INT >= 33 && !askedSystem) {
            askedSystem = true
            notifyLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        } else {
            awaitingSettings = true
            context.startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName))
        }
    }
    ScreenBackground {
        Box(Modifier.fillMaxSize()) {
            Column(Modifier.fillMaxSize().padding(bottom = 88.dp)) {
                Box(Modifier.fillMaxWidth().background(tokens.backgroundStart.copy(alpha = 0.9f)).padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall)) {
                    TokenText("Conversations", tokens.pageTitle)
                }
                Box(Modifier.weight(1f)) {
                    when (model) {
                        SwThreadsUiModel.SwLoading -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { TrackLoading() }
                        is SwThreadsUiModel.SwError -> StatusBlock(Icons.Outlined.ErrorOutline, "Something went wrong", model.message, "Retry") { intent { onRetry() } }
                        is SwThreadsUiModel.SwReady -> if (model.state.threads.isEmpty()) {
                            StatusBlock(Icons.Outlined.Chat, "No conversations yet", "Start a conversation from the Home tab and it will appear here.")
                        } else {
                            val listState = rememberLazyListState()
                            var pull by remember { mutableFloatStateOf(0f) }
                            LazyColumn(
                                state = listState,
                                modifier = Modifier.pointerInput(listState) {
                                    detectVerticalDragGestures(
                                        onVerticalDrag = { _, drag ->
                                            if (listState.firstVisibleItemIndex == 0 && listState.firstVisibleItemScrollOffset == 0 && drag > 0) pull += drag
                                        },
                                        onDragEnd = {
                                            if (pull > 120f) intent { onRefresh() }
                                            pull = 0f
                                        },
                                    )
                                }.padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall),
                                verticalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
                            ) {
                                items(model.state.threads, key = { it.swVarRelationId }) { thread ->
                                    ThreadCard(thread, tokens) { intent { onOpen(thread) } }
                                }
                            }
                        }
                    }
                }
                if (accessReady && !enabled) NotifyDock(tokens, requestNotify)
            }
        }
    }
}

@Composable
private fun NotifyDock(tokens: SwTokens, onEnable: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall)
            .clip(RoundedCornerShape(tokens.radiusLarge))
            .background(tokens.cardBase)
            .clickable(onClick = onEnable)
            .padding(tokens.spaceMedium),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            TokenText("Don't Miss Any Message", tokens.listTitle, maxLines = 1)
            TokenText("Enable Notifications to Stay Updated with New Message.", tokens.cardSubtitle, maxLines = 2)
        }
        Box(
            Modifier.padding(start = tokens.spaceSmall).clip(RoundedCornerShape(tokens.radiusCircle)).background(tokens.moodCalm).padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall),
        ) {
            TokenText("Enable", tokens.moodTag.copy(color = Color.White))
        }
    }
}

@Composable
private fun ThreadCard(thread: SwThreadItem, tokens: SwTokens, onOpen: () -> Unit) {
    CardSurface(Modifier.fillMaxWidth().clickable(onClick = onOpen)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Avatar(thread.swVarAvatar, thread.swVarNickname, tokens.avatarLarge)
            Column(Modifier.padding(start = tokens.spaceSmall).weight(1f)) {
                TokenText(thread.swVarNickname, tokens.listTitle, maxLines = 1)
                TokenText(thread.swVarLastMessage.ifBlank { "Tap to start your first conversation" }, tokens.cardSubtitle, maxLines = 1)
            }
        }
    }
}

private class SwThreadsPreviewProvider : PreviewParameterProvider<SwThreadsUiModel> {
    override val values = sequenceOf(
        SwThreadsUiModel.SwReady(SwThreadsState(listOf(SwThreadItem("1", "r1", "Avery", "", "Photo", false)))),
        SwThreadsUiModel.SwError("Offline"),
    )
}

@Preview
@Composable
private fun ThreadsPreview(@PreviewParameter(SwThreadsPreviewProvider::class) model: SwThreadsUiModel) {
    androidx.compose.runtime.CompositionLocalProvider(LocalTokens provides SwTokens.whispr()) {
        ThreadsContent(model, {})
    }
}
