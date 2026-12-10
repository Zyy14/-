package com.shallwe.ui.history

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shallwe.domain.social.SwChatUseCase
import com.shallwe.domain.social.SwProfileSnapshot
import com.shallwe.domain.social.SwThreadItem
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncLoading
import com.shallwe.ui.token.swFuncPullRefresh
import org.koin.compose.koinInject

@Composable
fun swFuncHistoryPane(
    onOpenChat: (SwThreadItem) -> Unit,
    onOpenVisitors: () -> Unit = {},
    onOpenLikes: () -> Unit = {},
    chatUseCase: SwChatUseCase = koinInject(),
) {
    var threads by rememberSaveable { mutableStateOf<List<SwThreadItem>>(emptyList()) }
    var loading by rememberSaveable { mutableStateOf(true) }
    var refreshing by rememberSaveable { mutableStateOf(false) }
    var profile by rememberSaveable { mutableStateOf(SwProfileSnapshot()) }
    var generation by rememberSaveable { mutableStateOf(0) }
    LaunchedEffect(generation) {
        val first = threads.isEmpty()
        loading = first
        refreshing = !first
        profile = chatUseCase.swFuncProfile()
        threads = chatUseCase.swFuncThreads()
        loading = false
        refreshing = false
        chatUseCase.swFuncIncoming().collect {
            threads = chatUseCase.swFuncThreads()
        }
    }
    Column(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        Box(Modifier.padding(start = 20.dp, top = 20.dp, end = 20.dp, bottom = 8.dp)) {
            SwFitTokens.swFuncTitle("Chat")
        }
        Row(Modifier.padding(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            swFuncChatEntry("Who Likes Me", profile.swVarWlmCount, onOpenLikes)
            swFuncChatEntry("Visitors", profile.swVarVisitorCount, onOpenVisitors)
        }
        if (loading && threads.isEmpty()) {
            Box(Modifier.weight(1f).fillMaxWidth()) { swFuncLoading("Loading chats") }
            return@Column
        }
    swFuncPullRefresh(refreshing = refreshing, onRefresh = { if (!refreshing) generation += 1 }, modifier = Modifier.weight(1f)) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (!loading && threads.isEmpty()) {
            item {
                SwFitTokens.swFuncText(
                    "No Messages",
                    TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp),
                )
            }
        }
        items(threads, key = { it.swVarUserId + it.swVarRelationId }) { thread ->
            Row(
                modifier = Modifier.clickable { onOpenChat(thread) }.padding(vertical = 6.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                SwFitTokens.swFuncAvatar(thread.swVarAvatar, thread.swVarNickname, Modifier.size(56.dp), swVarCircle = true)
                Column(Modifier.weight(1f)) {
                    SwFitTokens.swFuncText(thread.swVarNickname, TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 15.sp))
                    SwFitTokens.swFuncText(
                        thread.swVarLastMessage.ifBlank { if (thread.swVarOnline) "Online" else "Say hello" },
                        TextStyle(color = SwFitTokens.swVarMuted, fontSize = 13.sp),
                    )
                }
                SwFitTokens.swFuncDot(thread.swVarOnline)
            }
        }
    }
    }
}
}

@Composable
private fun swFuncChatEntry(label: String, count: Int, onClick: () -> Unit) {
    Row(
        Modifier.clip(androidx.compose.foundation.shape.RoundedCornerShape(16.dp)).background(SwFitTokens.swVarCard).clickable(onClick = onClick).padding(horizontal = 14.dp, vertical = 10.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        SwFitTokens.swFuncText(label, TextStyle(color = SwFitTokens.swVarInk, fontSize = 13.sp))
        SwFitTokens.swFuncText(count.toString(), TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp))
    }
}
