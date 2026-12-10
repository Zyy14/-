package com.shallwe.ui.shell

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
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
import androidx.compose.ui.zIndex
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Fill
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shallwe.di.SwInject
import com.shallwe.domain.social.SwAppUpdate
import com.shallwe.ui.history.SwHistoryContent
import com.shallwe.ui.home.SwHomeContent
import com.shallwe.ui.likes.SwLikesContent
import com.shallwe.ui.profile.SwProfileContent
import com.shallwe.ui.social.swFuncAgreementSheet
import com.shallwe.ui.social.swFuncFindActivity
import com.shallwe.ui.social.swFuncUpdateSheet
import com.shallwe.ui.token.SwFitTokens

@Composable
fun SwTabsContent(navigator: SwNavigator) {
    val profileUseCase = remember { SwInject.graph.profileUseCase }
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var agreed by rememberSaveable { mutableStateOf(profileUseCase.swFuncAgreementAccepted()) }
    var update by remember { mutableStateOf<SwAppUpdate?>(null) }
    var leaveHint by rememberSaveable { mutableStateOf(false) }
    var lastBack by remember { mutableStateOf(0L) }
    val activity = androidx.compose.ui.platform.LocalContext.current.swFuncFindActivity()
    BackHandler(enabled = navigator.peek() == SwScreen.Tabs) {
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
    val labels = listOf("Home", "Message List", "Likes", "Profile")
    fun onSelect(index: Int) {
        tab = index
    }
    Box(Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        Box(Modifier.fillMaxSize()) {
            when (tab) {
                0 -> SwHomeContent(navigator)
                1 -> SwHistoryContent(navigator)
                2 -> SwLikesContent(navigator, onExplore = { onSelect(0) })
                else -> SwProfileContent(navigator)
            }
        }
        Row(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .height(72.dp)
                .background(SwFitTokens.swVarNav)
                .navigationBarsPadding()
                .padding(horizontal = 12.dp),
            horizontalArrangement = Arrangement.SpaceAround,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            labels.forEachIndexed { index, label ->
                val selected = tab == index
                Box(
                    Modifier
                        .semantics { contentDescription = label }
                        .size(48.dp)
                        .offset(y = if (selected) (-10).dp else 0.dp)
                        .shadow(if (selected) 6.dp else 0.dp, CircleShape, ambientColor = Color.Black.copy(alpha = 0.12f), spotColor = Color.Black.copy(alpha = 0.12f))
                        .clip(CircleShape)
                        .background(if (selected) SwFitTokens.swVarPink else Color.Transparent)
                        .clickable { onSelect(index) },
                    contentAlignment = Alignment.Center,
                ) {
                    swFuncTabGlyph(index, if (selected) SwFitTokens.swVarOnAccent else SwFitTokens.swVarInk)
                }
            }
        }
        if (leaveHint) {
            Box(
                Modifier
                    .align(Alignment.Center)
                    .clip(RoundedCornerShape(16.dp))
                    .background(SwFitTokens.swVarSurface)
                    .padding(horizontal = 18.dp, vertical = 12.dp),
            ) {
                SwFitTokens.swFuncText("Press again to leave", TextStyle(color = SwFitTokens.swVarInk, fontSize = 14.sp))
            }
        }
        update?.let { info ->
            swFuncUpdateSheet(info) { update = null }
        }
        Box(Modifier.fillMaxSize().zIndex(8f)) {
            if (!agreed) {
                swFuncAgreementSheet {
                    profileUseCase.swFuncAcceptAgreement()
                    agreed = true
                }
            } else {
                swFuncDeviceGate(profileUseCase, chatVisible = tab == 1)
            }
        }
    }
}

@Composable
private fun swFuncTabGlyph(index: Int, color: Color) {
    Canvas(Modifier.size(28.dp)) {
        val stroke = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round)
        when (index) {
            0 -> {
                val house = Path().apply {
                    moveTo(size.width * 0.50f, size.height * 0.16f)
                    lineTo(size.width * 0.16f, size.height * 0.46f)
                    lineTo(size.width * 0.16f, size.height * 0.84f)
                    lineTo(size.width * 0.40f, size.height * 0.84f)
                    lineTo(size.width * 0.40f, size.height * 0.60f)
                    lineTo(size.width * 0.60f, size.height * 0.60f)
                    lineTo(size.width * 0.60f, size.height * 0.84f)
                    lineTo(size.width * 0.84f, size.height * 0.84f)
                    lineTo(size.width * 0.84f, size.height * 0.46f)
                    close()
                }
                drawPath(house, color, style = Fill)
            }
            1 -> {
                drawCircle(color, radius = size.minDimension * 0.32f, style = stroke)
                drawLine(color, Offset(size.width * 0.50f, size.height * 0.32f), Offset(size.width * 0.50f, size.height * 0.52f), stroke.width, StrokeCap.Round)
                drawLine(color, Offset(size.width * 0.50f, size.height * 0.52f), Offset(size.width * 0.66f, size.height * 0.62f), stroke.width, StrokeCap.Round)
            }
            2 -> {
                val heart = Path().apply {
                    moveTo(size.width * 0.50f, size.height * 0.84f)
                    cubicTo(size.width * 0.06f, size.height * 0.52f, size.width * 0.16f, size.height * 0.16f, size.width * 0.50f, size.height * 0.36f)
                    cubicTo(size.width * 0.84f, size.height * 0.16f, size.width * 0.94f, size.height * 0.52f, size.width * 0.50f, size.height * 0.84f)
                    close()
                }
                drawPath(heart, color, style = Fill)
            }
            else -> {
                drawCircle(color, radius = size.minDimension * 0.16f, center = Offset(size.width * 0.50f, size.height * 0.30f))
                val body = Path().apply {
                    moveTo(size.width * 0.18f, size.height * 0.88f)
                    cubicTo(size.width * 0.22f, size.height * 0.58f, size.width * 0.78f, size.height * 0.58f, size.width * 0.82f, size.height * 0.88f)
                    close()
                }
                drawPath(body, color)
            }
        }
    }
}
