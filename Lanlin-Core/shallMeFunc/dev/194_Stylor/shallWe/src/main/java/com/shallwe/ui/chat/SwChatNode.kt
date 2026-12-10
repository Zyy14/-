package com.shallwe.ui.chat

import android.content.Intent
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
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
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.CornerRadius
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
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import coil.compose.AsyncImage
import com.shallwe.net.ext.swFuncToImageUrl
import java.io.File
import androidx.compose.runtime.remember
import com.shallwe.di.SwInject
import com.shallwe.domain.social.SwOpenFrom
import com.shallwe.ui.shell.SwNavigator
import com.shallwe.ui.shell.SwScreen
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
    navigator: SwNavigator,
    modifier: Modifier = Modifier,
) {
    val chatUseCase = remember { SwInject.graph.chatUseCase }
    var title by rememberSaveable { mutableStateOf(nickname) }
    var photo by rememberSaveable { mutableStateOf(avatar) }
    var minePhoto by rememberSaveable { mutableStateOf("") }
    var online by rememberSaveable { mutableStateOf(false) }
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
            online = header.swVarCard.swVarOnline
        }
        minePhoto = chatUseCase.swFuncProfile().swVarAvatar
        lines = messages
        chatUseCase.swFuncIncoming().collect { incoming ->
            if (incoming.swVarRelationId != relationId) return@collect
            if (lines.any { it.swVarId == incoming.swVarItem.swVarId }) return@collect
            lines = lines + incoming.swVarItem
        }
    }
    Column(modifier.fillMaxSize().background(SwFitTokens.swVarChatPage)) {
        Row(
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
                .padding(start = 12.dp, top = 8.dp, end = 16.dp, bottom = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            swFuncBackButton { navigator.pop() }
            Spacer(Modifier.width(4.dp))
            SwFitTokens.swFuncAvatar(photo, title, Modifier.size(40.dp).clickable { navigator.goTo(SwScreen.Detail(userId, SwOpenFrom.SwChat)) }, swVarCircle = true)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f).clickable { navigator.goTo(SwScreen.Detail(userId, SwOpenFrom.SwChat)) }) {
                SwFitTokens.swFuncText(
                    title,
                    TextStyle(color = SwFitTokens.swVarChatInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
                )
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(6.dp).clip(CircleShape).background(if (online) SwFitTokens.swVarOnline else SwFitTokens.swVarChatMuted))
                    Spacer(Modifier.width(4.dp))
                    SwFitTokens.swFuncText(
                        if (online) "Online" else "Away",
                        TextStyle(color = if (online) SwFitTokens.swVarOnline else SwFitTokens.swVarChatMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 12.sp),
                    )
                }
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
            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
        ) {
            itemsIndexed(lines, key = { _, line -> line.swVarId }) { index, line ->
                val previous = lines.getOrNull(index - 1)
                val gap = when {
                    previous == null -> 0.dp
                    previous.swVarMine == line.swVarMine -> 8.dp
                    else -> 16.dp
                }
                Row(
                    Modifier.fillMaxWidth().padding(top = gap),
                    horizontalArrangement = if (line.swVarMine) Arrangement.End else Arrangement.Start,
                    verticalAlignment = Alignment.Bottom,
                ) {
                    if (!line.swVarMine) {
                        SwFitTokens.swFuncAvatar(photo, title, Modifier.size(40.dp), swVarCircle = true)
                        Spacer(Modifier.width(8.dp))
                    }
                    swFuncChatBubble(line)
                    if (line.swVarMine) {
                        Spacer(Modifier.width(8.dp))
                        SwFitTokens.swFuncAvatar(minePhoto, "You", Modifier.size(40.dp), swVarCircle = true)
                    }
                }
            }
            if (notice.isNotBlank()) {
                item { SwFitTokens.swFuncText(notice, TextStyle(color = SwFitTokens.swVarPink, fontSize = 13.sp)) }
            }
        }
        val displayTeam = "${com.shallwe.host.SwHostConfig.swVarDisplayName} Team"
        val productTeam = "${com.shallwe.host.SwHostConfig.swVarProductName} Team"
        if (!title.equals(displayTeam, true) && !title.equals(productTeam, true)) {
        val focusManager = LocalFocusManager.current
        val keyboard = LocalSoftwareKeyboardController.current
        val canSend = draft.isNotBlank()
        Row(
            Modifier
                .fillMaxWidth()
                .background(SwFitTokens.swVarChatPage)
                .padding(start = 16.dp, top = 8.dp, end = 16.dp, bottom = 16.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            swFuncMediaIcon(video = false) { photoPicker.launch("image/*") }
            Spacer(Modifier.width(8.dp))
            swFuncMediaIcon(video = true) { videoPicker.launch("video/*") }
            Spacer(Modifier.width(8.dp))
            Box(Modifier.weight(1f)) { swFuncChatDraft(draft) { draft = it } }
            Spacer(Modifier.width(8.dp))
            Box(
                Modifier
                    .size(32.dp)
                    .clip(CircleShape)
                    .background(if (canSend) SwFitTokens.swVarMine else SwFitTokens.swVarInputLine)
                    .clickable(enabled = canSend) {
                        val body = draft.trim()
                        if (body.isEmpty() || relationId.isBlank()) return@clickable
                        draft = ""
                        pending = body
                        focusManager.clearFocus()
                        keyboard?.hide()
                    },
                contentAlignment = Alignment.Center,
            ) {
                Canvas(Modifier.size(16.dp)) {
                    val path = Path().apply {
                        moveTo(size.width * 0.12f, size.height * 0.50f)
                        lineTo(size.width * 0.88f, size.height * 0.16f)
                        lineTo(size.width * 0.62f, size.height * 0.88f)
                        lineTo(size.width * 0.50f, size.height * 0.56f)
                        close()
                    }
                    drawPath(path, SwFitTokens.swVarOnAccent)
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
            if (result is SwActionResult.SwFailed) notice = result.swVarMessage else navigator.pop()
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
        cursorBrush = SolidColor(SwFitTokens.swVarChatInk),
        modifier = Modifier
            .fillMaxWidth()
            .height(48.dp)
            .clip(RoundedCornerShape(24.dp))
            .background(Color.White)
            .border(1.dp, if (focused) SwFitTokens.swVarChatInk else SwFitTokens.swVarInputLine, RoundedCornerShape(24.dp))
            .padding(horizontal = 16.dp),
        decorationBox = { inner ->
            Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.CenterStart) {
                if (value.isEmpty()) {
                    SwFitTokens.swFuncText("Type your message...", TextStyle(color = SwFitTokens.swVarChatMuted, fontSize = 14.sp))
                }
                inner()
            }
        },
    )
}

private fun swFuncBubbleShape(mine: Boolean) = RoundedCornerShape(
    topStart = 16.dp,
    topEnd = 16.dp,
    bottomStart = if (mine) 16.dp else 4.dp,
    bottomEnd = if (mine) 4.dp else 16.dp,
)

private fun Modifier.swFuncBubbleChrome(mine: Boolean): Modifier {
    val shape = swFuncBubbleShape(mine)
    return this
        .clip(shape)
        .background(if (mine) SwFitTokens.swVarMine else SwFitTokens.swVarBubbleOther)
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
                Canvas(Modifier.size(28.dp).semantics { contentDescription = "Video" }) {
                    val ink = if (mine) Color.White else SwFitTokens.swVarInk
                    val play = Path().apply {
                        moveTo(size.width * 0.34f, size.height * 0.22f)
                        lineTo(size.width * 0.34f, size.height * 0.78f)
                        lineTo(size.width * 0.78f, size.height * 0.50f)
                        close()
                    }
                    drawPath(play, ink)
                }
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
                    TextStyle(color = if (mine) SwFitTokens.swVarOnAccent else SwFitTokens.swVarChatInk, fontSize = 14.sp, lineHeight = 20.sp),
                )
            }
        }
    }
}

@Composable
private fun swFuncMediaIcon(video: Boolean, onClick: () -> Unit) {
    val ink = SwFitTokens.swVarChatInk
    Box(
        Modifier
            .size(32.dp)
            .clip(CircleShape)
            .background(Color.White)
            .border(1.dp, SwFitTokens.swVarInputLine, CircleShape)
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
