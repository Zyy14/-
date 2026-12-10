package com.shallwe.ui.history

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shallwe.domain.social.SwChatUseCase
import com.shallwe.domain.social.SwProfileSnapshot
import com.shallwe.domain.social.SwThreadItem
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncChevron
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
    Column(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas).padding(horizontal = 18.dp)) {
        Column(Modifier.padding(top = 8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            SwFitTokens.swFuncText(
                "Chat",
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 24.sp),
            )
            SwFitTokens.swFuncText(
                "Your recent conversations stay here for a quick return.",
                TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp, lineHeight = 20.sp),
            )
        }
        Row(Modifier.padding(top = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            swFuncChatEntry("Who Likes Me", profile.swVarWlmCount, onOpenLikes)
            swFuncChatEntry("Visitors", profile.swVarVisitorCount, onOpenVisitors)
        }
        if (loading && threads.isEmpty()) {
            Box(Modifier.weight(1f).fillMaxWidth()) { swFuncLoading("Loading chats") }
            return@Column
        }
        swFuncPullRefresh(refreshing = refreshing, onRefresh = { if (!refreshing) generation += 1 }, modifier = Modifier.weight(1f).padding(top = 16.dp)) {
            if (!loading && threads.isEmpty()) {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Column(
                        Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(SwFitTokens.swVarCardRadius))
                            .background(SwFitTokens.swVarCard)
                            .border(1.dp, SwFitTokens.swVarLine, RoundedCornerShape(SwFitTokens.swVarCardRadius))
                            .padding(24.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        SwFitTokens.swFuncText(
                            "No messages yet",
                            TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
                        )
                        SwFitTokens.swFuncText(
                            "Start a chat from someone nearby and it will show up here.",
                            TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp, lineHeight = 21.sp),
                        )
                    }
                }
            } else {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(bottom = 24.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    items(threads, key = { it.swVarUserId + it.swVarRelationId }) { thread ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .shadow(8.dp, RoundedCornerShape(SwFitTokens.swVarCardRadius), ambientColor = Color.Black.copy(alpha = 0.24f), spotColor = Color.Black.copy(alpha = 0.24f))
                                .clip(RoundedCornerShape(SwFitTokens.swVarCardRadius))
                                .background(SwFitTokens.swVarCard)
                                .clickable { onOpenChat(thread) }
                                .padding(12.dp),
                            horizontalArrangement = Arrangement.spacedBy(16.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            SwFitTokens.swFuncAvatar(thread.swVarAvatar, thread.swVarNickname, Modifier.size(85.dp), swVarRadius = 12.dp)
                            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                SwFitTokens.swFuncText(
                                    thread.swVarNickname,
                                    TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
                                )
                                SwFitTokens.swFuncText(
                                    thread.swVarLastMessage.ifBlank { if (thread.swVarOnline) "Online" else "Say hello" },
                                    TextStyle(color = SwFitTokens.swVarMuted, fontSize = 13.sp, lineHeight = 18.sp),
                                )
                            }
                            swFuncChevron()
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun swFuncChatEntry(label: String, count: Int, onClick: () -> Unit) {
    Row(
        Modifier
            .clip(RoundedCornerShape(12.dp))
            .background(SwFitTokens.swVarCardRaised)
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 10.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        SwFitTokens.swFuncText(label, TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp))
        SwFitTokens.swFuncText(count.toString(), TextStyle(color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 13.sp))
    }
}
