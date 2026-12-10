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
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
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
import com.shallwe.ui.token.swFuncPullRefresh

@Composable
fun SwHistoryContent(navigator: SwNavigator) {
    val chatUseCase = remember { SwInject.graph.chatUseCase }
    var threads by rememberSaveable { mutableStateOf<List<SwThreadItem>>(emptyList()) }
    var loading by rememberSaveable { mutableStateOf(true) }
    var refreshing by rememberSaveable { mutableStateOf(false) }
    var generation by rememberSaveable { mutableStateOf(0) }
    var query by rememberSaveable { mutableStateOf("") }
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
    fun onRefresh() {
        if (!refreshing) generation += 1
    }
    fun onQuery(value: String) {
        query = value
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
    val shown = threads.filter { thread ->
        val needle = query.trim()
        needle.isEmpty() || thread.swVarNickname.contains(needle, true) || thread.swVarLastMessage.contains(needle, true)
    }
    Column(Modifier.fillMaxSize().background(SwFitTokens.swVarBackdrop)) {
        Column(Modifier.fillMaxWidth().padding(start = 20.dp, top = 16.dp, end = 20.dp, bottom = 8.dp)) {
            SwFitTokens.swFuncText(
                "Conversations",
                TextStyle(
                    color = SwFitTokens.swVarInk,
                    fontFamily = SwFitTokens.swVarFont,
                    fontWeight = FontWeight.ExtraBold,
                    fontSize = 24.sp,
                    letterSpacing = (-0.5).sp,
                ),
            )
        }
        swFuncHistorySearch(query, ::onQuery)
        if (loading && threads.isEmpty()) {
            Box(Modifier.weight(1f).fillMaxWidth()) { swFuncLoading("Loading chats") }
            return@Column
        }
        swFuncPullRefresh(
            refreshing = refreshing,
            onRefresh = ::onRefresh,
            modifier = Modifier.weight(1f),
        ) {
            if (!loading && shown.isEmpty()) {
                Box(Modifier.fillMaxSize().padding(bottom = 80.dp), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        SwFitTokens.swFuncText(
                            if (query.isBlank()) "No conversations yet" else "No conversations found",
                            TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
                        )
                        if (query.isBlank()) {
                            SwFitTokens.swFuncText(
                                "Start chatting with a character on Discover",
                                TextStyle(color = SwFitTokens.swVarFaint, fontSize = 14.sp, textAlign = TextAlign.Center),
                            )
                        }
                    }
                }
            } else {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 120.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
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
                                .clip(RoundedCornerShape(16.dp))
                                .background(Color.White.copy(alpha = 0.8f))
                                .border(1.dp, SwFitTokens.swVarPinkSoft.copy(alpha = 0.4f), RoundedCornerShape(16.dp))
                                .clickable { onOpen(thread) }
                                .padding(14.dp),
                            horizontalArrangement = Arrangement.spacedBy(14.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            SwFitTokens.swFuncAvatar(thread.swVarAvatar, thread.swVarNickname, Modifier.size(52.dp), swVarCircle = true)
                            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                SwFitTokens.swFuncText(
                                    thread.swVarNickname,
                                    TextStyle(
                                        color = SwFitTokens.swVarInk,
                                        fontFamily = SwFitTokens.swVarFont,
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 16.sp,
                                    ),
                                )
                                SwFitTokens.swFuncText(
                                    preview,
                                    TextStyle(color = SwFitTokens.swVarMuted.copy(alpha = 0.8f), fontSize = 13.sp),
                                )
                            }
                        }
                    }
                }
            }
        }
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
