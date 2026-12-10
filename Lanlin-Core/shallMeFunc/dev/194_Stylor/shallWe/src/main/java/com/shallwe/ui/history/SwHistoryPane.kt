package com.shallwe.ui.history

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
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
    Column(Modifier.fillMaxSize().background(SwFitTokens.swVarChatPage)) {
        Box(
            Modifier
                .fillMaxWidth()
                .drawBehind {
                    drawLine(
                        color = SwFitTokens.swVarInputLine,
                        start = Offset(0f, size.height),
                        end = Offset(size.width, size.height),
                        strokeWidth = 1.dp.toPx(),
                    )
                }
                .padding(start = 16.dp, top = 16.dp, end = 24.dp, bottom = 16.dp),
        ) {
            SwFitTokens.swFuncText(
                "Message List",
                TextStyle(
                    color = SwFitTokens.swVarChatInk,
                    fontFamily = SwFitTokens.swVarFont,
                    fontWeight = FontWeight.Bold,
                    fontSize = 24.sp,
                ),
            )
        }
        if (loading && threads.isEmpty()) {
            Box(Modifier.weight(1f).fillMaxWidth()) { swFuncLoading() }
            return@Column
        }
        if (!loading && threads.isEmpty()) {
            Box(Modifier.weight(1f).fillMaxWidth().padding(bottom = 88.dp), contentAlignment = Alignment.Center) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Canvas(Modifier.size(64.dp)) {
                        val ink = SwFitTokens.swVarChatMuted
                        val bubble = Path().apply {
                            addRoundRect(
                                androidx.compose.ui.geometry.RoundRect(
                                    Rect(size.width * 0.12f, size.height * 0.16f, size.width * 0.88f, size.height * 0.68f),
                                    androidx.compose.ui.geometry.CornerRadius(12.dp.toPx(), 12.dp.toPx()),
                                ),
                            )
                        }
                        drawPath(bubble, ink, style = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round))
                        val tail = Path().apply {
                            moveTo(size.width * 0.28f, size.height * 0.66f)
                            lineTo(size.width * 0.22f, size.height * 0.86f)
                            lineTo(size.width * 0.46f, size.height * 0.66f)
                        }
                        drawPath(tail, ink, style = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round))
                    }
                    Spacer(Modifier.height(16.dp))
                    SwFitTokens.swFuncText(
                        "No conversations yet",
                        TextStyle(color = SwFitTokens.swVarChatMuted, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Medium, fontSize = 16.sp),
                    )
                    Spacer(Modifier.height(8.dp))
                    SwFitTokens.swFuncText(
                        "Start a chat from the home page",
                        TextStyle(color = SwFitTokens.swVarChatMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp, textAlign = TextAlign.Center),
                    )
                }
            }
        } else {
            LazyColumn(
                modifier = Modifier.weight(1f).fillMaxWidth(),
                contentPadding = PaddingValues(start = 16.dp, top = 8.dp, end = 16.dp, bottom = 108.dp),
            ) {
                items(threads, key = { it.swVarUserId + it.swVarRelationId }) { thread ->
                    val preview = when {
                        thread.swVarLastMessage.contains("Photo", true) || thread.swVarLastMessage == "Pic" -> "Photo"
                        thread.swVarLastMessage.contains("Video", true) -> "Video"
                        else -> thread.swVarLastMessage.ifBlank { "Say hello" }.let { text ->
                            if (text.length > 50) text.take(50) + "..." else text
                        }
                    }
                    Column(Modifier.fillMaxWidth()) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clickable { onOpen(thread) }
                                .padding(horizontal = 16.dp, vertical = 12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            SwFitTokens.swFuncAvatar(thread.swVarAvatar, thread.swVarNickname, Modifier.size(40.dp), swVarCircle = true)
                            Spacer(Modifier.width(12.dp))
                            Column(Modifier.weight(1f)) {
                                SwFitTokens.swFuncText(
                                    thread.swVarNickname,
                                    TextStyle(color = SwFitTokens.swVarChatInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
                                )
                                Spacer(Modifier.height(4.dp))
                                SwFitTokens.swFuncText(
                                    preview,
                                    TextStyle(color = SwFitTokens.swVarChatMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 14.sp),
                                )
                            }
                        }
                        Box(Modifier.fillMaxWidth().height(1.dp).background(SwFitTokens.swVarInputLine))
                    }
                }
            }
        }
    }
}
