package com.shallwe.ui.history

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shallwe.di.SwInject
import com.shallwe.domain.social.SwChatUseCase
import com.shallwe.domain.social.SwThreadItem
import com.shallwe.ui.shell.SwShellAction
import com.shallwe.ui.shell.swFuncNotifyResident
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncLoading
import com.shallwe.ui.token.swFuncPullRefresh
import com.shallwe.ui.token.swFuncGlass

private sealed interface SwHistoryAction {
    data object Refresh : SwHistoryAction
    data class QueryChanged(val value: String) : SwHistoryAction
    data class Open(val thread: SwThreadItem) : SwHistoryAction
    data object ClearJump : SwHistoryAction
}

private class SwHistoryHold(
    val threads: List<SwThreadItem>,
    val loading: Boolean,
    val refreshing: Boolean,
    val query: String,
    val jump: SwShellAction?,
    val trySendAction: (SwHistoryAction) -> Unit,
)

@Composable
private fun SwHistoryPresenter(chatUseCase: SwChatUseCase): SwHistoryHold {
    var threads by rememberSaveable { mutableStateOf<List<SwThreadItem>>(emptyList()) }
    var loading by rememberSaveable { mutableStateOf(true) }
    var refreshing by rememberSaveable { mutableStateOf(false) }
    var generation by rememberSaveable { mutableStateOf(0) }
    var query by rememberSaveable { mutableStateOf("") }
    var jump by remember { mutableStateOf<SwShellAction?>(null) }
    LaunchedEffect(generation) {
        val first = threads.isEmpty()
        loading = first
        refreshing = !first
        threads = chatUseCase.swFuncThreads()
        loading = false
        refreshing = false
        chatUseCase.swFuncIncoming().collect {
            threads = chatUseCase.swFuncThreads()
        }
    }
    val trySendAction: (SwHistoryAction) -> Unit = { action ->
        when (action) {
            SwHistoryAction.Refresh -> if (!refreshing) generation += 1
            is SwHistoryAction.QueryChanged -> query = action.value
            is SwHistoryAction.Open -> jump = SwShellAction.OpenChat(
                action.thread.swVarUserId,
                action.thread.swVarRelationId,
                action.thread.swVarNickname,
                action.thread.swVarAvatar,
            )
            SwHistoryAction.ClearJump -> jump = null
        }
    }
    return SwHistoryHold(threads, loading, refreshing, query, jump, trySendAction)
}

@Composable
fun SwHistoryContent(nav: (SwShellAction) -> Unit) {
    val history = SwHistoryPresenter(remember { SwInject.graph.chatUseCase })
    val profileUseCase = remember { SwInject.graph.profileUseCase }
    LaunchedEffect(history.jump) {
        val action = history.jump ?: return@LaunchedEffect
        nav(action)
        history.trySendAction(SwHistoryAction.ClearJump)
    }
    val threads = history.threads
    val loading = history.loading
    val refreshing = history.refreshing
    val query = history.query
    val shown = threads.filter { thread ->
        val needle = query.trim()
        needle.isEmpty() || thread.swVarNickname.contains(needle, true) || thread.swVarLastMessage.contains(needle, true)
    }
    Column(Modifier.fillMaxSize().background(SwFitTokens.swVarBackdrop)) {
        Column(Modifier.fillMaxWidth().padding(start = 20.dp, top = 16.dp, end = 20.dp, bottom = 8.dp)) {
            SwFitTokens.swFuncText(
                "Chat History",
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 28.sp),
            )
            SwFitTokens.swFuncText(
                "Your beauty conversations",
                TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp),
            )
        }
        swFuncHistorySearch(query) { history.trySendAction(SwHistoryAction.QueryChanged(it)) }
        if (loading && threads.isEmpty()) {
            Box(Modifier.weight(1f).fillMaxWidth()) { swFuncLoading("Loading chats") }
        } else {
            swFuncPullRefresh(
                refreshing = refreshing,
                onRefresh = { history.trySendAction(SwHistoryAction.Refresh) },
                modifier = Modifier.weight(1f),
            ) {
            if (!loading && shown.isEmpty()) {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        SwFitTokens.swFuncText(
                            if (query.isBlank()) "No conversations yet" else "No conversations found",
                            TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
                        )
                        if (query.isBlank()) {
                            SwFitTokens.swFuncText(
                                "Start chatting with your companions",
                                TextStyle(color = SwFitTokens.swVarFaint, fontSize = 14.sp, textAlign = TextAlign.Center),
                            )
                        }
                    }
                }
            } else {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 20.dp),
                    verticalArrangement = Arrangement.spacedBy(16.dp),
                ) {
                    items(shown, key = { it.swVarUserId + it.swVarRelationId }) { thread ->
                        val preview = when {
                            thread.swVarLastMessage.contains("Photo", true) || thread.swVarLastMessage == "Pic" -> "Photo"
                            thread.swVarLastMessage.contains("Video", true) -> "Video"
                            else -> thread.swVarLastMessage.ifBlank { if (thread.swVarOnline) "Online" else "Say hello" }
                        }
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .swFuncGlass()
                                .clickable { history.trySendAction(SwHistoryAction.Open(thread)) }
                                .padding(16.dp),
                            horizontalArrangement = Arrangement.spacedBy(16.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            SwFitTokens.swFuncAvatar(thread.swVarAvatar, thread.swVarNickname, Modifier.size(56.dp), swVarCircle = true)
                            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                SwFitTokens.swFuncText(
                                    thread.swVarNickname,
                                    TextStyle(
                                        color = SwFitTokens.swVarInk,
                                        fontFamily = SwFitTokens.swVarFont,
                                        fontWeight = FontWeight.Medium,
                                        fontSize = 16.sp,
                                    ),
                                )
                                SwFitTokens.swFuncText(
                                    preview,
                                    TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp, lineHeight = 18.sp),
                                )
                            }
                        }
                    }
                }
            }
        }
        }
        swFuncNotifyResident(profileUseCase)
        Spacer(Modifier.navigationBarsPadding().height(64.dp))
    }
}

@Composable
private fun swFuncHistorySearch(value: String, onValueChange: (String) -> Unit) {
    val interaction = remember { MutableInteractionSource() }
    val focused by interaction.collectIsFocusedAsState()
    val shape = RoundedCornerShape(16.dp)
    BasicTextField(
        value = value,
        onValueChange = onValueChange,
        interactionSource = interaction,
        singleLine = true,
        textStyle = TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp),
        cursorBrush = SolidColor(SwFitTokens.swVarPink),
        modifier = Modifier
            .padding(horizontal = 20.dp, vertical = 12.dp)
            .fillMaxWidth()
            .height(48.dp)
            .clip(shape)
            .background(SwFitTokens.swVarSurface)
            .border(if (focused) 2.dp else 0.dp, if (focused) SwFitTokens.swVarPink else androidx.compose.ui.graphics.Color.Transparent, shape)
            .padding(horizontal = 16.dp),
        decorationBox = { inner ->
            Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.CenterStart) {
                if (value.isEmpty()) {
                    SwFitTokens.swFuncText(
                        "Search conversations...",
                        TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp),
                    )
                }
                inner()
            }
        },
    )
}
