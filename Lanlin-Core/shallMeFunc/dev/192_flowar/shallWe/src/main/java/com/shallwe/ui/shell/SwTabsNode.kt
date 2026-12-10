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
import com.bumble.appyx.core.modality.BuildContext
import com.bumble.appyx.core.node.Node
import com.bumble.appyx.core.node.NodeView
import com.shallwe.domain.social.SwPersonCard
import com.shallwe.domain.social.SwAppUpdate
import com.shallwe.domain.social.SwProfileUseCase
import com.shallwe.domain.social.SwThreadItem
import com.shallwe.ui.history.swFuncHistoryPane
import com.shallwe.ui.home.swFuncHomePane
import com.shallwe.ui.likes.swFuncLikesPane
import com.shallwe.ui.profile.swFuncProfilePane
import com.shallwe.ui.social.swFuncFindActivity
import com.shallwe.ui.social.swFuncAgreementSheet
import com.shallwe.ui.social.swFuncUpdateSheet
import com.shallwe.ui.token.SwFitTokens
import org.koin.compose.koinInject

class SwTabsNode(
    buildContext: BuildContext,
    private val swVarOnOpenDetail: (SwPersonCard) -> Unit,
    private val swVarOnOpenChat: (SwThreadItem) -> Unit,
    private val swVarOnOpenLikeChat: (userId: String, relationId: String, nickname: String, avatar: String) -> Unit,
    private val swVarOnOpenSelf: (String) -> Unit,
    private val swVarOnOpenVisitors: () -> Unit,
    private val swVarOnOpenSettings: () -> Unit,
    private val swVarOnEdit: () -> Unit,
) : Node(
    buildContext = buildContext,
    view = object : NodeView {
        @Composable
        override fun View(modifier: Modifier) {
            swFuncTabsView(
                swVarOnOpenDetail,
                swVarOnOpenChat,
                swVarOnOpenLikeChat,
                swVarOnOpenSelf,
                swVarOnOpenVisitors,
                swVarOnOpenSettings,
                swVarOnEdit,
                modifier,
            )
        }
    },
)

@Composable
private fun swFuncTabsView(
    onOpenDetail: (SwPersonCard) -> Unit,
    onOpenChat: (SwThreadItem) -> Unit,
    onOpenLikeChat: (String, String, String, String) -> Unit,
    onOpenSelf: (String) -> Unit,
    onOpenVisitors: () -> Unit,
    onOpenSettings: () -> Unit,
    onEdit: () -> Unit,
    modifier: Modifier,
    profileUseCase: SwProfileUseCase = koinInject(),
) {
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var agreed by rememberSaveable { mutableStateOf(profileUseCase.swFuncAgreementAccepted()) }
    var update by remember { mutableStateOf<SwAppUpdate?>(null) }
    var leaveHint by rememberSaveable { mutableStateOf(false) }
    var lastBack by remember { mutableStateOf(0L) }
    val activity = androidx.compose.ui.platform.LocalContext.current.swFuncFindActivity()
    BackHandler {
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
    val labels = listOf("Home", "Likes", "Chat", "Profile")
    Box(modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        Box(Modifier.fillMaxSize().padding(bottom = 88.dp)) {
            when (tab) {
                0 -> swFuncHomePane(onOpenDetail)
                1 -> swFuncLikesPane(onOpenLikeChat, onOpenDetail, onExplore = { tab = 0 })
                2 -> swFuncHistoryPane(onOpenChat, onOpenVisitors, onOpenLikes = { tab = 1 })
                else -> swFuncProfilePane(onOpenSelf = { onOpenSelf(it) }, onOpenVisitors = onOpenVisitors, onOpenSettings = onOpenSettings, onEdit = onEdit)
            }
        }
        Row(
            Modifier
                .align(Alignment.BottomCenter)
                .padding(start = 24.dp, end = 24.dp, bottom = 8.dp)
                .fillMaxWidth()
                .shadow(12.dp, RoundedCornerShape(SwFitTokens.swVarNavRadius), ambientColor = Color.Black.copy(alpha = 0.35f), spotColor = Color.Black.copy(alpha = 0.35f))
                .clip(RoundedCornerShape(SwFitTokens.swVarNavRadius))
                .background(SwFitTokens.swVarNav)
                .padding(horizontal = 20.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.SpaceEvenly,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            labels.forEachIndexed { index, label ->
                val selected = tab == index
                Box(
                    modifier = Modifier
                        .semantics { contentDescription = label }
                        .clickable { tab = index }
                        .padding(horizontal = 24.dp, vertical = 12.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    swFuncTabGlyph(index, if (selected) SwFitTokens.swVarPink else SwFitTokens.swVarMuted, selected)
                }
            }
        }
        if (leaveHint) {
            Box(Modifier.align(Alignment.Center)) {
                SwFitTokens.swFuncText("Press again to leave", TextStyle(color = SwFitTokens.swVarInk, fontSize = 14.sp))
            }
        }
        update?.let { info ->
            swFuncUpdateSheet(info) { update = null }
        }
        if (!agreed) {
            swFuncAgreementSheet {
                profileUseCase.swFuncAcceptAgreement()
                agreed = true
            }
        } else {
            swFuncDeviceGate(profileUseCase, chatVisible = tab == 2)
        }
    }
}

@Composable
private fun swFuncTabGlyph(index: Int, color: Color, filled: Boolean) {
    Canvas(Modifier.size(26.dp)) {
        val stroke = Stroke(width = 1.8.dp.toPx(), cap = StrokeCap.Round, join = androidx.compose.ui.graphics.StrokeJoin.Round)
        when (index) {
            0 -> {
                val roof = Path().apply {
                    moveTo(size.width * 0.16f, size.height * 0.46f)
                    lineTo(size.width * 0.50f, size.height * 0.16f)
                    lineTo(size.width * 0.84f, size.height * 0.46f)
                }
                drawPath(roof, color, style = stroke)
                if (filled) {
                    drawRect(color, topLeft = Offset(size.width * 0.28f, size.height * 0.46f), size = androidx.compose.ui.geometry.Size(size.width * 0.44f, size.height * 0.40f))
                } else {
                    drawRect(color, topLeft = Offset(size.width * 0.28f, size.height * 0.46f), size = androidx.compose.ui.geometry.Size(size.width * 0.44f, size.height * 0.40f), style = stroke)
                }
            }
            1 -> {
                val heart = Path().apply {
                    moveTo(size.width * 0.50f, size.height * 0.82f)
                    cubicTo(size.width * 0.12f, size.height * 0.58f, size.width * 0.10f, size.height * 0.28f, size.width * 0.30f, size.height * 0.22f)
                    cubicTo(size.width * 0.42f, size.height * 0.18f, size.width * 0.50f, size.height * 0.28f, size.width * 0.50f, size.height * 0.36f)
                    cubicTo(size.width * 0.50f, size.height * 0.28f, size.width * 0.58f, size.height * 0.18f, size.width * 0.70f, size.height * 0.22f)
                    cubicTo(size.width * 0.90f, size.height * 0.28f, size.width * 0.88f, size.height * 0.58f, size.width * 0.50f, size.height * 0.82f)
                    close()
                }
                if (filled) drawPath(heart, color) else drawPath(heart, color, style = stroke)
            }
            2 -> {
                val bubble = Path().apply {
                    moveTo(size.width * 0.16f, size.height * 0.22f)
                    lineTo(size.width * 0.84f, size.height * 0.22f)
                    lineTo(size.width * 0.84f, size.height * 0.62f)
                    lineTo(size.width * 0.42f, size.height * 0.62f)
                    lineTo(size.width * 0.22f, size.height * 0.82f)
                    lineTo(size.width * 0.22f, size.height * 0.62f)
                    lineTo(size.width * 0.16f, size.height * 0.62f)
                    close()
                }
                if (filled) drawPath(bubble, color) else drawPath(bubble, color, style = stroke)
            }
            else -> {
                drawCircle(color, radius = size.minDimension * 0.14f, center = Offset(size.width * 0.50f, size.height * 0.30f), style = if (filled) androidx.compose.ui.graphics.drawscope.Fill else stroke)
                val body = Path().apply {
                    moveTo(size.width * 0.22f, size.height * 0.84f)
                    cubicTo(size.width * 0.24f, size.height * 0.58f, size.width * 0.76f, size.height * 0.58f, size.width * 0.78f, size.height * 0.84f)
                }
                drawPath(body, color, style = stroke)
            }
        }
    }
}
