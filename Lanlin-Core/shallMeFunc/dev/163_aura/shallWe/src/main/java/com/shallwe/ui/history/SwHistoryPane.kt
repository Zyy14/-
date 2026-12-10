package com.shallwe.ui.history

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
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
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shallwe.di.SwInject
import com.shallwe.domain.social.SwThreadItem
import com.shallwe.ui.shell.SwNavigator
import com.shallwe.ui.shell.SwScreen
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncLoading

@Composable
fun SwHistoryContent(navigator: SwNavigator) {
    val chatUseCase = remember { SwInject.graph.chatUseCase }
    var threads by rememberSaveable { mutableStateOf<List<SwThreadItem>>(emptyList()) }
    var loading by rememberSaveable { mutableStateOf(true) }
    LaunchedEffect(Unit) {
        loading = threads.isEmpty()
        threads = chatUseCase.swFuncThreads()
        loading = false
        chatUseCase.swFuncIncoming().collect {
            threads = chatUseCase.swFuncThreads()
        }
    }
    fun onOpen(thread: SwThreadItem) {
        navigator.goTo(
            SwScreen.Chat(
                thread.swVarUserId,
                thread.swVarRelationId,
                thread.swVarNickname,
                thread.swVarAvatar,
            ),
        )
    }
    Column(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        Box(Modifier.fillMaxWidth().padding(start = 20.dp, top = 16.dp, end = 20.dp, bottom = 12.dp)) {
            SwFitTokens.swFuncText(
                "Conversations",
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 24.sp),
            )
        }
        if (loading && threads.isEmpty()) {
            Box(Modifier.weight(1f).fillMaxWidth()) { swFuncLoading() }
            return@Column
        }
        if (!loading && threads.isEmpty()) {
            Box(Modifier.weight(1f).fillMaxWidth().padding(32.dp).padding(bottom = 80.dp), contentAlignment = Alignment.Center) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Box(
                        Modifier
                            .size(120.dp)
                            .clip(CircleShape)
                            .background(
                                Brush.linearGradient(
                                    listOf(SwFitTokens.swVarRose.copy(alpha = 0.2f), SwFitTokens.swVarPurple.copy(alpha = 0.15f)),
                                ),
                            ),
                        contentAlignment = Alignment.Center,
                    ) {
                        SwFitTokens.swFuncText(
                            "…",
                            TextStyle(color = SwFitTokens.swVarRose.copy(alpha = 0.7f), fontSize = 40.sp),
                        )
                    }
                    Spacer(Modifier.height(32.dp))
                    SwFitTokens.swFuncText(
                        "No Conversations Yet",
                        TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 22.sp),
                    )
                    Spacer(Modifier.height(12.dp))
                    SwFitTokens.swFuncText(
                        "Start chatting with your guides\nto see your conversation history here",
                        TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 15.sp, textAlign = TextAlign.Center, lineHeight = 24.sp),
                    )
                }
            }
        } else {
            LazyColumn(
                modifier = Modifier.weight(1f).fillMaxWidth(),
                contentPadding = PaddingValues(top = 12.dp, bottom = 120.dp),
            ) {
                items(threads, key = { it.swVarUserId + it.swVarRelationId }) { thread ->
                    val preview = when {
                        thread.swVarLastMessage.contains("Photo", true) || thread.swVarLastMessage == "Pic" -> "Photo"
                        thread.swVarLastMessage.contains("Video", true) -> "Video"
                        else -> thread.swVarLastMessage.ifBlank { "Say hello" }
                    }
                    Row(
                        modifier = Modifier
                            .padding(horizontal = 16.dp, vertical = 6.dp)
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(16.dp))
                            .background(SwFitTokens.swVarSurface)
                            .border(1.dp, SwFitTokens.swVarDivider.copy(alpha = 0.3f), RoundedCornerShape(16.dp))
                            .clickable { onOpen(thread) }
                            .padding(16.dp),
                        horizontalArrangement = Arrangement.spacedBy(16.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        SwFitTokens.swFuncAvatar(thread.swVarAvatar, thread.swVarNickname, Modifier.size(72.dp), swVarCircle = true)
                        Column(Modifier.weight(1f)) {
                            SwFitTokens.swFuncText(
                                thread.swVarNickname,
                                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 17.sp),
                            )
                            Spacer(Modifier.height(8.dp))
                            SwFitTokens.swFuncText(
                                preview,
                                TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp, lineHeight = 20.sp),
                            )
                        }
                    }
                }
            }
        }
    }
}
