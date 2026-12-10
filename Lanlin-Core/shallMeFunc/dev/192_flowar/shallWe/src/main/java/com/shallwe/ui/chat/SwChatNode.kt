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
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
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
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.shallwe.net.ext.swFuncToImageUrl
import java.io.File
import com.bumble.appyx.core.modality.BuildContext
import com.bumble.appyx.core.node.Node
import com.bumble.appyx.core.node.NodeView
import com.shallwe.domain.social.SwActionResult
import com.shallwe.domain.social.SwChatItem
import com.shallwe.domain.social.SwChatUseCase
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.swFuncBackButton
import com.shallwe.ui.token.swFuncLoading
import org.koin.compose.koinInject

class SwChatNode(
    buildContext: BuildContext,
    private val swVarUserId: String,
    private val swVarRelationId: String,
    private val swVarNickname: String,
    private val swVarAvatar: String,
    private val swVarOnBack: () -> Unit,
    private val swVarOnOpenProfile: (String) -> Unit = {},
) : Node(
    buildContext = buildContext,
    view = object : NodeView {
        @Composable
        override fun View(modifier: Modifier) {
            swFuncChatView(swVarUserId, swVarRelationId, swVarNickname, swVarAvatar, swVarOnBack, swVarOnOpenProfile, modifier)
        }
    },
)

@Composable
private fun swFuncChatView(
    userId: String,
    relationId: String,
    nickname: String,
    avatar: String,
    onBack: () -> Unit,
    onOpenProfile: (String) -> Unit,
    modifier: Modifier,
    chatUseCase: SwChatUseCase = koinInject(),
) {
    var title by rememberSaveable { mutableStateOf(nickname) }
    var photo by rememberSaveable { mutableStateOf(avatar) }
    var lines by rememberSaveable { mutableStateOf<List<SwChatItem>>(emptyList()) }
    var draft by rememberSaveable { mutableStateOf("") }
    var pending by rememberSaveable { mutableStateOf("") }
    var media by rememberSaveable { mutableStateOf("") }
    var notice by rememberSaveable { mutableStateOf("") }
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
    Column(modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        Row(
            Modifier.fillMaxWidth().padding(16.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            swFuncBackButton(onBack)
            Box(Modifier.clickable { onOpenProfile(userId) }) {
                SwFitTokens.swFuncAvatar(photo, title, Modifier.size(40.dp), swVarCircle = true)
            }
            SwFitTokens.swFuncText(title, TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 16.sp))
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
        Row(Modifier.padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf("😊", "😉", "❤️", "🔥").forEach { emoji ->
                Box(Modifier.clickable { draft += emoji }) {
                    SwFitTokens.swFuncText(emoji, TextStyle(fontSize = 20.sp))
                }
            }
        }
        Row(
            Modifier.fillMaxWidth().padding(16.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            swFuncMediaIcon(video = false) { photoPicker.launch("image/*") }
            swFuncMediaIcon(video = true) { videoPicker.launch("video/*") }
            Box(Modifier.weight(1f)) {
                SwFitTokens.swFuncField(draft, "Message") { draft = it }
            }
            SwFitTokens.swFuncCompactButton("Send") {
                val body = draft.trim()
                if (body.isEmpty() || relationId.isBlank()) return@swFuncCompactButton
                draft = ""
                pending = body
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
}

@Composable
private fun swFuncChatBubble(line: SwChatItem) {
    val context = LocalContext.current
    val mine = line.swVarMine
    val shape = RoundedCornerShape(16.dp)
    when (line.swVarKind) {
        "Pic" -> {
            AsyncImage(
                model = line.swVarBody.swFuncMediaSource(),
                contentDescription = "Photo",
                contentScale = ContentScale.Crop,
                modifier = Modifier
                    .width(180.dp)
                    .height(180.dp)
                    .clip(shape),
            )
        }
        "Video" -> {
            val cover = line.swVarCover.swFuncMediaSource().ifBlank { line.swVarBody.swFuncMediaSource() }
            Box(
                Modifier
                    .width(180.dp)
                    .height(140.dp)
                    .clip(shape)
                    .background(if (mine) SwFitTokens.swVarMine else SwFitTokens.swVarCard)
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
                SwFitTokens.swFuncText("Video", TextStyle(color = SwFitTokens.swVarInk, fontSize = 15.sp))
            }
        }
        else -> {
            Box(
                Modifier
                    .clip(shape)
                    .background(if (mine) SwFitTokens.swVarMine else SwFitTokens.swVarCard)
                    .padding(12.dp),
            ) {
                SwFitTokens.swFuncText(line.swVarBody, TextStyle(color = SwFitTokens.swVarInk, fontSize = 15.sp))
            }
        }
    }
}

@Composable
private fun swFuncMediaIcon(video: Boolean, onClick: () -> Unit) {
    val ink = SwFitTokens.swVarInk
    Box(
        Modifier
            .size(40.dp)
            .clip(CircleShape)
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
