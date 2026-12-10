package com.shallwe.ui.shell

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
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
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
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
        Column(Modifier.fillMaxSize()) {
            Box(Modifier.weight(1f).fillMaxWidth()) {
                when (tab) {
                    0 -> swFuncHomePane(onOpenDetail)
                    1 -> swFuncLikesPane(onOpenLikeChat, onOpenDetail, onExplore = { tab = 0 })
                    2 -> swFuncHistoryPane(onOpenChat, onOpenVisitors, onOpenLikes = { tab = 1 })
                    else -> swFuncProfilePane(onOpenSelf = { onOpenSelf(it) }, onOpenVisitors = onOpenVisitors, onOpenSettings = onOpenSettings, onEdit = onEdit)
                }
            }
            Row(
                Modifier
                    .fillMaxWidth()
                    .background(SwFitTokens.swVarNav)
                    .navigationBarsPadding()
                    .height(70.dp)
                    .padding(horizontal = 12.dp),
                horizontalArrangement = Arrangement.SpaceEvenly,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                labels.forEachIndexed { index, label ->
                    val selected = tab == index
                    Column(
                        modifier = Modifier
                            .weight(1f)
                            .clip(RoundedCornerShape(16.dp))
                            .background(if (selected) SwFitTokens.swVarPurple.copy(alpha = 0.15f) else SwFitTokens.swVarNav)
                            .clickable { tab = index }
                            .padding(vertical = 8.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        SwFitTokens.swFuncText(
                            label,
                            TextStyle(
                                color = if (selected) SwFitTokens.swVarPurple else SwFitTokens.swVarFaint,
                                fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
                                fontSize = 12.sp,
                            ),
                        )
                    }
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
