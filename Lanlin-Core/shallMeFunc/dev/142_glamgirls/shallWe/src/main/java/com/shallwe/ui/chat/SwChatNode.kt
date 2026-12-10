package com.shallwe.ui.chat

import android.content.Intent
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.border
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.text.BasicTextField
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
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.shallwe.net.ext.swFuncToImageUrl
import java.io.File
import androidx.compose.runtime.remember
import com.shallwe.di.SwInject
import com.shallwe.domain.social.SwOpenFrom
import com.shallwe.ui.shell.SwShellAction
import com.shallwe.domain.social.SwActionResult
import com.shallwe.domain.social.SwChatItem
import com.shallwe.domain.social.SwChatUseCase
import com.shallwe.domain.social.SwReportReason
import com.shallwe.ui.social.swFuncReportSheet
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncBackButton
import com.shallwe.ui.token.swFuncGlass
import com.shallwe.ui.token.swFuncLoading
@Composable
fun SwChatContent(
    userId: String,
    relationId: String,
    nickname: String,
    avatar: String,
    trySendAction: (SwShellAction) -> Unit,
    modifier: Modifier = Modifier,
) {
    val chatUseCase = remember { SwInject.graph.chatUseCase }
    var jump by remember { mutableStateOf<SwShellAction?>(null) }
    LaunchedEffect(jump) {
        val action = jump ?: return@LaunchedEffect
        trySendAction(action)
        jump = null
    }
    var title by rememberSaveable { mutableStateOf(nickname) }
    var photo by rememberSaveable { mutableStateOf(avatar) }
    var lines by rememberSaveable { mutableStateOf<List<SwChatItem>>(emptyList()) }
    var draft by rememberSaveable { mutableStateOf("") }
    var pending by rememberSaveable { mutableStateOf("") }
    var media by rememberSaveable { mutableStateOf("") }
    var notice by rememberSaveable { mutableStateOf("") }
    var reporting by remember { mutableStateOf(false) }
    var reportReasons by remember { mutableStateOf<List<SwReportReason>>(emptyList()) }
    var blocking by remember { mutableStateOf(false) }
    var menuOpen by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val photoPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        val path = uri?.let { context.swFuncCopyMedia(it, false) } ?: return@rememberLauncherForActivityResult
        media = "Pic|$path"
    }
    val videoPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        val path = uri?.let { context.swFuncCopyMedia(it, true) } ?: return@rememberLauncherForActivityResult
        media = "Video|$path"
    }
    var loading by rememberSaveable { mutableStateOf(true) }
    LaunchedEffect(relationId) {
        if (relationId.isBlank()) {
            loading = false
            notice = "This chat is not ready yet"
            return@LaunchedEffect
        }
        loading = true
        val (header, messages) = chatUseCase.swFuncOpen(relationId)
        loading = false
        if (header != null) {
            title = header.swVarCard.swVarNickname
            photo = header.swVarCard.swVarAvatar.ifBlank { header.swVarCard.swVarCover }
        }
        lines = messages
        chatUseCase.swFuncIncoming().collect { incoming ->
            if (incoming.swVarRelationId != relationId) return@collect
            if (lines.any { it.swVarId == incoming.swVarItem.swVarId }) return@collect
            lines = lines + incoming.swVarItem
        }
    }
    Column(modifier.fillMaxSize().background(SwFitTokens.swVarBackdrop)) {
        Row(
            Modifier.fillMaxWidth().padding(16.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            swFuncBackButton { jump = SwShellAction.Pop }
            Box(Modifier.clickable { jump = SwShellAction.OpenDetail(userId, SwOpenFrom.SwChat) }) {
                SwFitTokens.swFuncAvatar(photo, title, Modifier.size(44.dp), swVarCircle = true)
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                SwFitTokens.swFuncText(
                    title,
                    TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 17.sp),
                )
                SwFitTokens.swFuncText(
                    "Online",
                    TextStyle(color = SwFitTokens.swVarOnline, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Medium, fontSize = 12.sp),
                )
            }
            Box {
                Box(
                    modifier = Modifier
                        .size(44.dp)
                        .semantics { contentDescription = "More" }
                        .clickable { menuOpen = true },
                    contentAlignment = Alignment.Center,
                ) {
                    Canvas(Modifier.size(18.dp)) {
                        val radius = size.minDimension * 0.12f
                        val y = size.height * 0.5f
                        listOf(0.22f, 0.5f, 0.78f).forEach { fraction ->
                            drawCircle(SwFitTokens.swVarInk, radius, Offset(size.width * fraction, y))
                        }
                    }
                }
                DropdownMenu(
                    expanded = menuOpen,
                    onDismissRequest = { menuOpen = false },
                    containerColor = SwFitTokens.swVarCard,
                ) {
                    DropdownMenuItem(
                        text = {
                            SwFitTokens.swFuncText(
                                "Report",
                                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 15.sp),
                            )
                        },
                        onClick = {
                            menuOpen = false
                            reporting = true
                        },
                    )
                    DropdownMenuItem(
                        text = {
                            SwFitTokens.swFuncText(
                                "Block",
                                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 15.sp),
                            )
                        },
                        onClick = {
                            menuOpen = false
                            blocking = true
                        },
                    )
                }
            }
        }
        if (loading && lines.isEmpty()) {
            Box(Modifier.weight(1f).fillMaxWidth()) { swFuncLoading("Loading chat") }
        } else LazyColumn(
            modifier = Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            items(lines, key = { it.swVarId }) { line ->
                Box(Modifier.fillMaxWidth(), contentAlignment = if (line.swVarMine) Alignment.CenterEnd else Alignment.CenterStart) {
                    swFuncChatBubble(line)
                }
            }
            if (notice.isNotBlank()) {
                item { SwFitTokens.swFuncText(notice, TextStyle(color = SwFitTokens.swVarPink, fontSize = 13.sp)) }
            }
        }
        val displayTeam = "${com.shallwe.host.SwHostConfig.swVarDisplayName} Team"
        val productTeam = "${com.shallwe.host.SwHostConfig.swVarProductName} Team"
        if (!title.equals(displayTeam, true) && !title.equals(productTeam, true)) {
        var emojiOpen by rememberSaveable { mutableStateOf(false) }
        if (emojiOpen) {
            val emojis = listOf("😊", "😂", "🥰", "😍", "🤗", "😘", "💕", "❤️", "👍", "🙏", "👏", "🎉", "✨", "🌟", "💖", "💝", "😭", "😢", "🥺", "😳", "😅", "🤔", "😴", "😎")
            Column(Modifier.fillMaxWidth().height(200.dp).background(SwFitTokens.swVarCanvas.copy(alpha = 0.95f)).padding(12.dp)) {
                emojis.chunked(8).forEach { row ->
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly) {
                        row.forEach { emoji ->
                            Box(Modifier.clickable { draft += emoji }.padding(4.dp)) {
                                SwFitTokens.swFuncText(emoji, TextStyle(fontSize = 24.sp))
                            }
                        }
                    }
                }
            }
        }
        val focusManager = LocalFocusManager.current
        val keyboard = LocalSoftwareKeyboardController.current
        Column(
            Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp))
                .background(SwFitTokens.swVarSurface)
                .padding(horizontal = 16.dp, vertical = 12.dp),
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.clickable { emojiOpen = !emojiOpen }.padding(8.dp)) {
                    SwFitTokens.swFuncText(if (emojiOpen) "Aa" else "☺", TextStyle(color = SwFitTokens.swVarRose, fontSize = 16.sp))
                }
                swFuncMediaIcon(video = false) { photoPicker.launch("image/*") }
                swFuncMediaIcon(video = true) { videoPicker.launch("video/*") }
            }
            Row(
                Modifier.fillMaxWidth().padding(top = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(Modifier.weight(1f)) { swFuncChatDraft(draft) { draft = it } }
                Box(
                    Modifier
                        .size(52.dp)
                        .clip(CircleShape)
                        .background(SwFitTokens.swVarGradient)
                        .clickable {
                            val body = draft.trim()
                            if (body.isEmpty() || relationId.isBlank()) return@clickable
                            draft = ""
                            emojiOpen = false
                            pending = body
                            focusManager.clearFocus()
                            keyboard?.hide()
                        },
                    contentAlignment = Alignment.Center,
                ) {
                    SwFitTokens.swFuncText("➤", TextStyle(color = SwFitTokens.swVarOnAccent, fontSize = 18.sp))
                }
            }
        }
        }
    }
    if (pending.isNotBlank()) {
        val outgoing = pending
        LaunchedEffect(outgoing) {
            when (val result = chatUseCase.swFuncSend(relationId, userId, title, photo, outgoing)) {
                SwActionResult.SwOk -> {
                    val refreshed = chatUseCase.swFuncOpen(relationId).second
                    lines = if (refreshed.isNotEmpty()) {
                        refreshed
                    } else {
                        lines + SwChatItem(swVarId = outgoing + lines.size, swVarMine = true, swVarBody = outgoing)
                    }
                    pending = ""
                }
                is SwActionResult.SwFailed -> {
                    pending = ""
                    notice = result.swVarMessage
                }
                else -> {
                    pending = ""
                    notice = "Message was not sent"
                }
            }
        }
    }
    if (media.isNotBlank()) {
        val outgoing = media
        LaunchedEffect(outgoing) {
            val video = outgoing.startsWith("Video|")
            val path = outgoing.substringAfter("|")
            val localId = "local-$path"
            if (lines.none { it.swVarId == localId }) {
                lines = lines + SwChatItem(
                    swVarId = localId,
                    swVarMine = true,
                    swVarBody = path,
                    swVarKind = if (video) "Video" else "Pic",
                )
            }
            when (val result = chatUseCase.swFuncSendMedia(relationId, userId, title, photo, path, video)) {
                SwActionResult.SwOk -> {
                    val refreshed = chatUseCase.swFuncOpen(relationId).second
                    if (refreshed.isNotEmpty()) lines = refreshed
                    media = ""
                }
                is SwActionResult.SwFailed -> {
                    media = ""
                    notice = result.swVarMessage
                }
                else -> {
                    media = ""
                    notice = "Message was not sent"
                }
            }
        }
    }

    if (reporting) {
        LaunchedEffect(Unit) { reportReasons = chatUseCase.swFuncReportReasons() }
        swFuncReportSheet(reportReasons, onClose = { reporting = false }) { types, note ->
            reporting = false
            notice = "Report|" + types.joinToString(",") + "|" + note
        }
    }
    if (notice.startsWith("Report|")) {
        val parts = notice.removePrefix("Report|").split("|", limit = 2)
        LaunchedEffect(notice) {
            val result = chatUseCase.swFuncReport(userId, parts[0].split(",").filter { it.isNotBlank() }, parts.getOrElse(1) { "" })
            notice = if (result is SwActionResult.SwFailed) result.swVarMessage else "Report sent"
        }
    }
    if (blocking) {
        LaunchedEffect(Unit) {
            blocking = false
            val result = chatUseCase.swFuncBlock(userId, relationId, title, photo)
            if (result is SwActionResult.SwFailed) notice = result.swVarMessage else jump = SwShellAction.Pop
        }
    }
}

@Composable
private fun swFuncChatDraft(
    value: String,
    onValueChange: (String) -> Unit,
) {
    val interaction = remember { MutableInteractionSource() }
    val focused by interaction.collectIsFocusedAsState()
    val shape = RoundedCornerShape(SwFitTokens.swVarFieldRadius)
    BasicTextField(
        value = value,
        onValueChange = onValueChange,
        interactionSource = interaction,
        singleLine = true,
        textStyle = TextStyle(
            color = SwFitTokens.swVarInk,
            fontFamily = SwFitTokens.swVarFont,
            fontSize = 16.sp,
        ),
        cursorBrush = SolidColor(SwFitTokens.swVarPink),
        modifier = Modifier
            .fillMaxWidth()
            .height(48.dp)
            .clip(shape)
            .background(SwFitTokens.swVarCard)
            .border(if (focused) 2.dp else 0.dp, if (focused) SwFitTokens.swVarPink else Color.Transparent, shape)
            .padding(horizontal = 16.dp),
        decorationBox = { inner ->
            Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.CenterStart) {
                if (value.isEmpty()) {
                    SwFitTokens.swFuncText("Type a message...", TextStyle(color = SwFitTokens.swVarFaint, fontSize = 16.sp))
                }
                inner()
            }
        },
    )
}

private fun swFuncBubbleShape(mine: Boolean) = RoundedCornerShape(
    topStart = 22.dp,
    topEnd = 22.dp,
    bottomStart = if (mine) 22.dp else 6.dp,
    bottomEnd = if (mine) 6.dp else 22.dp,
)

private fun Modifier.swFuncBubbleChrome(mine: Boolean): Modifier {
    val shape = swFuncBubbleShape(mine)
    return this
        .clip(shape)
        .background(if (mine) Brush.linearGradient(listOf(SwFitTokens.swVarRose, SwFitTokens.swVarPinkSoft)) else Brush.linearGradient(listOf(Color.White, Color.White)))
        .border(1.5.dp, if (mine) SwFitTokens.swVarRose else SwFitTokens.swVarPink, shape)
}

@Composable
private fun swFuncChatBubble(line: SwChatItem) {
    val context = LocalContext.current
    val mine = line.swVarMine
    when (line.swVarKind) {
        "Pic" -> {
            AsyncImage(
                model = line.swVarBody.swFuncMediaSource(),
                contentDescription = "Photo",
                contentScale = ContentScale.Crop,
                modifier = Modifier
                    .width(180.dp)
                    .height(180.dp)
                    .swFuncBubbleChrome(mine),
            )
        }
        "Video" -> {
            val cover = line.swVarCover.swFuncMediaSource().ifBlank { line.swVarBody.swFuncMediaSource() }
            Box(
                Modifier
                    .width(180.dp)
                    .height(140.dp)
                    .swFuncBubbleChrome(mine)
                    .clickable {
                        val target = line.swVarBody.swFuncMediaSource()
                        if (target.startsWith("http")) {
                            runCatching {
                                context.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(Uri.parse(target), "video/*").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                            }
                        }
                    },
                contentAlignment = Alignment.Center,
            ) {
                if (cover.startsWith("http") || cover.startsWith("/") || cover.startsWith("file:") || cover.startsWith("content:")) {
                    AsyncImage(
                        model = cover,
                        contentDescription = "Video",
                        contentScale = ContentScale.Crop,
                        modifier = Modifier.fillMaxSize(),
                    )
                }
                SwFitTokens.swFuncText("Video", TextStyle(color = if (mine) SwFitTokens.swVarOnAccent else SwFitTokens.swVarInk, fontSize = 15.sp))
            }
        }
        else -> {
            Box(
                Modifier
                    .swFuncBubbleChrome(mine)
                    .padding(horizontal = 16.dp, vertical = 12.dp),
            ) {
                SwFitTokens.swFuncText(
                    line.swVarBody,
                    TextStyle(color = if (mine) SwFitTokens.swVarOnAccent else SwFitTokens.swVarInk, fontSize = 15.sp),
                )
            }
        }
    }
}

@Composable
private fun swFuncMediaIcon(video: Boolean, onClick: () -> Unit) {
    val ink = SwFitTokens.swVarInk
    Box(
        Modifier
            .swFuncGlass(15.dp)
            .padding(12.dp)
            .semantics { contentDescription = if (video) "Video" else "Photo" }
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Canvas(Modifier.size(22.dp)) {
            val stroke = Stroke(width = 1.6.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round)
            drawRoundRect(color = ink, style = stroke, cornerRadius = CornerRadius(4.dp.toPx(), 4.dp.toPx()))
            if (video) {
                val play = Path().apply {
                    moveTo(size.width * 0.38f, size.height * 0.30f)
                    lineTo(size.width * 0.38f, size.height * 0.70f)
                    lineTo(size.width * 0.70f, size.height * 0.50f)
                    close()
                }
                drawPath(play, ink)
            } else {
                drawCircle(ink, radius = 2.dp.toPx(), center = Offset(size.width * 0.32f, size.height * 0.34f))
                val hill = Path().apply {
                    moveTo(size.width * 0.16f, size.height * 0.78f)
                    lineTo(size.width * 0.40f, size.height * 0.52f)
                    lineTo(size.width * 0.54f, size.height * 0.66f)
                    lineTo(size.width * 0.70f, size.height * 0.48f)
                    lineTo(size.width * 0.84f, size.height * 0.78f)
                    close()
                }
                drawPath(hill, ink)
            }
        }
    }
}

private fun String.swFuncMediaSource(): String {
    if (isBlank()) return ""
    if (startsWith("http") || startsWith("/") || startsWith("content:") || startsWith("file:")) return this
    return swFuncToImageUrl()
}

private fun android.content.Context.swFuncCopyMedia(uri: Uri, video: Boolean): String? {
    val file = File(cacheDir, "sw_${System.currentTimeMillis()}.${if (video) "mp4" else "jpg"}")
    return runCatching {
        contentResolver.openInputStream(uri)?.use { input ->
            file.outputStream().use { input.copyTo(it) }
        } ?: return null
        file.absolutePath
    }.getOrNull()
}
