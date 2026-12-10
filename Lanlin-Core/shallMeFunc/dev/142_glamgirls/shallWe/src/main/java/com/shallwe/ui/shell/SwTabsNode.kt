package com.shallwe.ui.shell

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shallwe.di.SwInject
import com.shallwe.domain.social.SwAppUpdate
import com.shallwe.domain.social.SwProfileUseCase
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import com.shallwe.ui.history.SwHistoryContent
import com.shallwe.ui.home.SwHomeContent
import com.shallwe.ui.likes.SwLikesContent
import com.shallwe.ui.profile.SwProfileContent
import com.shallwe.ui.social.swFuncFindActivity
import com.shallwe.ui.social.swFuncUpdateSheet
import com.shallwe.ui.token.SwFitTokens

private sealed interface SwTabsAction {
    data class Select(val index: Int) : SwTabsAction
}

@Composable
fun SwTabsContent(trySendAction: (SwShellAction) -> Unit, backEnabled: Boolean = true) {
    val profileUseCase = remember { SwInject.graph.profileUseCase }
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var update by remember { mutableStateOf<SwAppUpdate?>(null) }
    var leaveHint by rememberSaveable { mutableStateOf(false) }
    var lastBack by remember { mutableStateOf(0L) }
    val activity = androidx.compose.ui.platform.LocalContext.current.swFuncFindActivity()
    BackHandler(enabled = backEnabled) {
        val now = android.os.SystemClock.elapsedRealtime()
        if (now - lastBack < 1600L) activity?.finish() else {
            lastBack = now
            leaveHint = true
        }
    }
    LaunchedEffect(Unit) { update = profileUseCase.swFuncUpdate() }
    LaunchedEffect(leaveHint) {
        if (leaveHint) {
            kotlinx.coroutines.delay(1500)
            leaveHint = false
        }
    }
    val labels = listOf("Gallery", "Likes", "Chat History", "Profile")
    fun trySendTabs(action: SwTabsAction) {
        when (action) {
            is SwTabsAction.Select -> tab = action.index
        }
    }
    Box(Modifier.fillMaxSize().background(SwFitTokens.swVarBackdrop)) {
        Box(Modifier.fillMaxSize()) {
            when (tab) {
                0 -> SwHomeContent(trySendAction)
                1 -> SwLikesContent(
                    trySendAction = trySendAction,
                    onExplore = { trySendTabs(SwTabsAction.Select(0)) },
                    modifier = Modifier.fillMaxSize().padding(bottom = 96.dp),
                )
                2 -> SwHistoryContent(trySendAction)
                else -> SwProfileContent(trySendAction)
            }
        }
        Row(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .shadow(
                    20.dp,
                    RoundedCornerShape(topStart = SwFitTokens.swVarNavRadius, topEnd = SwFitTokens.swVarNavRadius),
                    ambientColor = SwFitTokens.swVarPink.copy(alpha = 0.12f),
                    spotColor = SwFitTokens.swVarPink.copy(alpha = 0.12f),
                )
                .clip(RoundedCornerShape(topStart = SwFitTokens.swVarNavRadius, topEnd = SwFitTokens.swVarNavRadius))
                .background(SwFitTokens.swVarSurface)
                .navigationBarsPadding()
                .height(64.dp),
            horizontalArrangement = Arrangement.SpaceEvenly,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            labels.forEachIndexed { index, label ->
                val selected = tab == index
                Box(
                    modifier = Modifier
                        .semantics { contentDescription = label }
                        .size(64.dp)
                        .clickable { trySendTabs(SwTabsAction.Select(index)) },
                    contentAlignment = Alignment.Center,
                ) {
                    swFuncTabGlyph(index, if (selected) SwFitTokens.swVarRose else SwFitTokens.swVarMuted.copy(alpha = 0.7f), selected)
                }
            }
        }
        if (leaveHint) {
            Box(Modifier.align(Alignment.Center).clip(RoundedCornerShape(16.dp)).background(SwFitTokens.swVarPanel).padding(horizontal = 18.dp, vertical = 12.dp)) {
                SwFitTokens.swFuncText("Press again to leave", TextStyle(color = SwFitTokens.swVarInk, fontSize = 14.sp))
            }
        }
        update?.let { info ->
            swFuncUpdateSheet(info) { update = null }
        }
        swFuncDeviceGate(profileUseCase, chatVisible = tab == 2)
    }
}

@Composable
private fun swFuncTabGlyph(index: Int, color: Color, filled: Boolean) {
    Canvas(Modifier.size(28.dp)) {
        val stroke = Stroke(width = 1.8.dp.toPx(), cap = StrokeCap.Round, join = androidx.compose.ui.graphics.StrokeJoin.Round)
        val paint = if (filled) androidx.compose.ui.graphics.drawscope.Fill else stroke
        when (index) {
            0 -> {
                val bloom = Path().apply {
                    moveTo(size.width * 0.50f, size.height * 0.08f)
                    cubicTo(size.width * 0.78f, size.height * 0.08f, size.width * 0.86f, size.height * 0.36f, size.width * 0.50f, size.height * 0.62f)
                    cubicTo(size.width * 0.14f, size.height * 0.36f, size.width * 0.22f, size.height * 0.08f, size.width * 0.50f, size.height * 0.08f)
                    close()
                }
                drawPath(bloom, color, style = paint)
                drawLine(color, Offset(size.width * 0.50f, size.height * 0.58f), Offset(size.width * 0.50f, size.height * 0.92f), strokeWidth = stroke.width, cap = StrokeCap.Round)
                drawLine(color, Offset(size.width * 0.50f, size.height * 0.74f), Offset(size.width * 0.32f, size.height * 0.62f), strokeWidth = stroke.width, cap = StrokeCap.Round)
                drawLine(color, Offset(size.width * 0.50f, size.height * 0.80f), Offset(size.width * 0.70f, size.height * 0.68f), strokeWidth = stroke.width, cap = StrokeCap.Round)
            }
            1 -> {
                val heart = Path().apply {
                    moveTo(size.width * 0.50f, size.height * 0.86f)
                    cubicTo(size.width * 0.08f, size.height * 0.58f, size.width * 0.12f, size.height * 0.18f, size.width * 0.50f, size.height * 0.38f)
                    cubicTo(size.width * 0.88f, size.height * 0.18f, size.width * 0.92f, size.height * 0.58f, size.width * 0.50f, size.height * 0.86f)
                    close()
                }
                drawPath(heart, color, style = paint)
            }
            2 -> {
                val bubble = Path().apply {
                    moveTo(size.width * 0.16f, size.height * 0.18f)
                    lineTo(size.width * 0.84f, size.height * 0.18f)
                    lineTo(size.width * 0.84f, size.height * 0.62f)
                    lineTo(size.width * 0.42f, size.height * 0.62f)
                    lineTo(size.width * 0.22f, size.height * 0.84f)
                    lineTo(size.width * 0.22f, size.height * 0.62f)
                    lineTo(size.width * 0.16f, size.height * 0.62f)
                    close()
                }
                drawPath(bubble, color, style = paint)
            }
            else -> {
                drawCircle(
                    color,
                    radius = size.minDimension * 0.16f,
                    center = Offset(size.width * 0.50f, size.height * 0.28f),
                    style = paint,
                )
                val body = Path().apply {
                    moveTo(size.width * 0.18f, size.height * 0.88f)
                    cubicTo(size.width * 0.22f, size.height * 0.56f, size.width * 0.78f, size.height * 0.56f, size.width * 0.82f, size.height * 0.88f)
                    close()
                }
                drawPath(body, color, style = paint)
            }
        }
    }
}
