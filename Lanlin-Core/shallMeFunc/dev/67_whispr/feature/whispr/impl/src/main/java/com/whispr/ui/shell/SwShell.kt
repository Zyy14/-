package com.whispr.ui.shell

import android.graphics.Color
import android.os.Bundle
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ChatBubble
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.FavoriteBorder
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.Person
import com.bumble.appyx.core.composable.Children
import com.bumble.appyx.core.integration.NodeHost
import com.bumble.appyx.core.integrationpoint.IntegrationPoint
import com.bumble.appyx.core.integrationpoint.NodeActivity
import com.bumble.appyx.core.modality.BuildContext
import com.bumble.appyx.core.node.Node
import com.bumble.appyx.core.node.ParentNode
import com.bumble.appyx.navmodel.backstack.BackStack
import com.bumble.appyx.navmodel.backstack.operation.pop
import com.bumble.appyx.navmodel.backstack.operation.push
import com.bumble.appyx.navmodel.backstack.operation.replace
import com.whispr.api.SwDestination
import com.whispr.data.runtime.SwAppRuntime
import com.whispr.domain.auth.SwLoginUseCase
import com.whispr.domain.social.SwChatUseCase
import com.whispr.domain.social.SwHomeUseCase
import com.whispr.domain.social.SwLikesUseCase
import com.whispr.domain.social.SwOpenFrom
import com.whispr.domain.social.SwPayUseCase
import com.whispr.domain.social.SwPersonCard
import com.whispr.domain.social.SwProfileUseCase
import com.whispr.host.SwHostEmbed
import com.whispr.ui.chat.ChatContent
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.TokenText
import com.whispr.ui.chrome.TrackLoading
import com.whispr.ui.detail.DetailContent
import com.whispr.ui.edit.EditContent
import com.whispr.ui.feedback.FeedbackContent
import com.whispr.ui.flash.ConnectContent
import com.whispr.ui.flash.FlashContent
import com.whispr.ui.flash.SwFlashPresenter
import com.whispr.ui.flash.connectDestination
import com.whispr.ui.flash.flashDestination
import com.whispr.ui.flash.toFlash
import com.whispr.ui.home.HomeContent
import com.whispr.ui.likes.LikesContent
import com.whispr.ui.login.LoginContent
import com.whispr.ui.pay.PayContent
import com.whispr.ui.profile.ProfileContent
import com.whispr.ui.threads.ThreadsContent
import com.whispr.ui.token.LocalTokens
import com.whispr.ui.token.SwTokens
import com.whispr.ui.visitors.VisitorsContent
import com.whispr.ui.web.WebContent
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

class SwNavHolder(
    private val backStack: BackStack<SwDestination>,
    private val hostMode: Boolean,
    private val onHostEnded: () -> Unit,
) {
    fun push(destination: SwDestination) { backStack.push(destination) }
    fun pop() { backStack.pop() }
    fun replace(destination: SwDestination) { backStack.replace(destination) }
    fun sessionEnded() {
        if (hostMode) onHostEnded() else replace(SwDestination.SwLogin)
    }
    fun openDetail(userId: String, from: SwOpenFrom) {
        push(SwDestination.SwDetail(userId, from.name))
    }
    fun openChat(card: SwPersonCard, relationId: String) {
        push(SwDestination.SwChat(card.swVarUserId, relationId, card.swVarNickname, card.swVarCover.ifBlank { card.swVarAvatar }))
    }
}

class SwRootNode(
    buildContext: BuildContext,
    private val hostMode: Boolean,
    onHostEnded: () -> Unit,
    private val backStack: BackStack<SwDestination> = BackStack(
        initialElement = SwDestination.SwBoot,
        savedStateMap = buildContext.savedStateMap,
    ),
) : ParentNode<SwDestination>(navModel = backStack, buildContext = buildContext) {
    private val nav = SwNavHolder(backStack, hostMode, onHostEnded)

    override fun resolve(navTarget: SwDestination, buildContext: BuildContext): Node = when (navTarget) {
        SwDestination.SwBoot -> SwBootNode(buildContext, hostMode, nav)
        SwDestination.SwLogin -> SwLoginNode(buildContext, nav)
        SwDestination.SwTabs -> SwTabsNode(buildContext, nav)
        is SwDestination.SwDetail -> SwDetailNode(buildContext, nav, navTarget)
        is SwDestination.SwChat -> SwChatNode(buildContext, nav, navTarget)
        SwDestination.SwEdit -> SwEditNode(buildContext, nav)
        SwDestination.SwVisitors -> SwVisitorsNode(buildContext, nav)
        SwDestination.SwFeedback -> SwFeedbackNode(buildContext, nav)
        is SwDestination.SwWeb -> SwWebNode(buildContext, nav, navTarget)
        is SwDestination.SwPay -> SwPayNode(buildContext, nav, navTarget)
        is SwDestination.SwConnect -> SwConnectNode(buildContext, nav, navTarget)
        is SwDestination.SwFlash -> SwFlashNode(buildContext, nav, navTarget)
    }

    @androidx.compose.runtime.Composable
    override fun View(modifier: Modifier) {
        Children(navModel = backStack, modifier = modifier)
    }
}

private class SwBootNode(
    buildContext: BuildContext,
    private val hostMode: Boolean,
    private val nav: SwNavHolder,
) : Node(buildContext) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    override fun onBuilt() {
        super.onBuilt()
        scope.launch {
            SwAppRuntime.awaitReady()
            val signedIn = SwAppRuntime.session.swFuncIsSignedIn()
            nav.replace(if (hostMode || signedIn) SwDestination.SwTabs else SwDestination.SwLogin)
        }
    }

    @androidx.compose.runtime.Composable
    override fun View(modifier: Modifier) {
        ScreenBackground {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { TrackLoading() }
        }
    }
}

private class SwLoginNode(buildContext: BuildContext, private val nav: SwNavHolder) : Node(buildContext) {
    private val presenter = com.whispr.ui.login.SwLoginPresenter(SwLoginUseCase(SwAppRuntime.loginRepository())) {
        nav.replace(SwDestination.SwTabs)
    }

    @androidx.compose.runtime.Composable
    override fun View(modifier: Modifier) {
        LoginContent(presenter.uiModel) { presenter.intent(it) }
    }
}

private var swipeHomePerson: (SwPersonCard, Boolean) -> Unit = { _, _ -> }
internal var refreshThreadList: () -> Unit = {}

class SwTabsNode(buildContext: BuildContext, private val nav: SwNavHolder) : Node(buildContext) {
    private var tab by mutableIntStateOf(0)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val social = SwAppRuntime.socialRepository()
    private val home = com.whispr.ui.home.SwHomePresenter(
        SwHomeUseCase(social),
        onOpen = { card -> nav.openDetail(card.swVarUserId, SwOpenFrom.Home) },
        onPay = { kind, scenario -> nav.push(SwDestination.SwPay(kind, scenario)) },
    )
    private val threads = com.whispr.ui.threads.SwThreadsPresenter(SwChatUseCase(social)) { item ->
        nav.push(SwDestination.SwChat(item.swVarUserId, item.swVarRelationId, item.swVarNickname, item.swVarAvatar))
    }
    private val likes = com.whispr.ui.likes.SwLikesPresenter(
        SwLikesUseCase(social),
        onOpen = { card -> nav.openDetail(card.swVarUserId, SwOpenFrom.Likes) },
        onPay = { kind, scenario -> nav.push(SwDestination.SwPay(kind, scenario)) },
        onConnect = { card, me -> nav.push(connectDestination(card, me, "ILike")) },
        onFlashPage = { card, me -> nav.push(flashDestination(card, me, "ILike")) },
    )
    private val profile = com.whispr.ui.profile.SwProfilePresenter(
        SwProfileUseCase(social),
        onEdit = { nav.push(SwDestination.SwEdit) },
        onVisitors = { nav.push(SwDestination.SwVisitors) },
        onFeedback = { nav.push(SwDestination.SwFeedback) },
        onWeb = { title, url -> nav.push(SwDestination.SwWeb(title, url)) },
        onPay = { kind, scenario -> nav.push(SwDestination.SwPay(kind, scenario)) },
        onSessionEnded = { nav.sessionEnded() },
        onDetail = { nav.openDetail(it, SwOpenFrom.Self) },
    )
    override fun onBuilt() {
        super.onBuilt()
        swipeHomePerson = { card, like -> home.swipeFromProfile(card, like) }
        refreshThreadList = { threads.intent { onRefresh() } }
        home.start()
        threads.start()
        likes.start()
        profile.start()
    }

    @androidx.compose.runtime.Composable
    override fun View(modifier: Modifier) {
        val tokens = LocalTokens.current
        Box(modifier.fillMaxSize()) {
            when (tab) {
                0 -> HomeContent(home.uiModel) { home.intent(it) }
                1 -> ThreadsContent(threads.uiModel, { threads.intent(it) }) { enabled ->
                    scope.launch { SwProfileUseCase(social).swFuncReportNotify(enabled) }
                }
                2 -> LikesContent(likes.uiModel) { likes.intent(it) }
                else -> ProfileContent(profile.uiModel) { profile.intent(it) }
            }
            Box(Modifier.align(Alignment.BottomCenter)) {
                BottomBar(tab, tokens) { tab = it }
            }
        }
    }
}

@Composable
private fun BottomBar(tab: Int, tokens: SwTokens, onSelect: (Int) -> Unit) {
    val items = listOf(
        Triple("Home", Icons.Outlined.Home, Icons.Filled.Home),
        Triple("Chats", Icons.Outlined.ChatBubbleOutline, Icons.Filled.ChatBubble),
        Triple("Likes", Icons.Outlined.FavoriteBorder, Icons.Filled.Favorite),
        Triple("Profile", Icons.Outlined.Person, Icons.Filled.Person),
    )
    Row(
        Modifier
            .fillMaxWidth()
            .background(tokens.backgroundEnd)
            .navigationBarsPadding()
            .padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall),
        horizontalArrangement = Arrangement.SpaceAround,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        items.forEachIndexed { index, item ->
            val active = tab == index
            Row(
                Modifier
                    .clip(RoundedCornerShape(tokens.radiusCircle))
                    .background(if (active) tokens.textAccent.copy(alpha = 0.1f) else androidx.compose.ui.graphics.Color.Transparent)
                    .clickable { onSelect(index) }
                    .padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Image(
                    imageVector = if (active) item.third else item.second,
                    contentDescription = item.first,
                    modifier = Modifier.size(24.dp),
                    colorFilter = ColorFilter.tint(if (active) tokens.textAccent else tokens.textMuted),
                )
                if (active) {
                    Box(Modifier.size(tokens.spaceSmall))
                    TokenText(item.first, tokens.moodTag.copy(color = tokens.textAccent, fontWeight = androidx.compose.ui.text.font.FontWeight.SemiBold))
                }
            }
        }
    }
}

private class SwDetailNode(buildContext: BuildContext, nav: SwNavHolder, destination: SwDestination.SwDetail) : Node(buildContext) {
    private val social = SwAppRuntime.socialRepository()
    private val presenter = com.whispr.ui.detail.SwDetailPresenter(
        userId = destination.userId,
        from = destination.from.toOpenFrom(),
        chat = SwChatUseCase(social),
        profile = SwProfileUseCase(social),
        onConnect = { card, me, source -> nav.push(connectDestination(card, me, source)) },
        onFlashPage = { card, me, source -> nav.push(flashDestination(card, me, source)) },
        onHomeSwipe = { card, like -> swipeHomePerson(card, like) },
        onBack = { nav.pop() },
    )
    override fun onBuilt() {
        super.onBuilt()
        presenter.start()
    }
    @androidx.compose.runtime.Composable
    override fun View(modifier: Modifier) { DetailContent(presenter.uiModel) { presenter.intent(it) } }
}

private class SwConnectNode(buildContext: BuildContext, private val nav: SwNavHolder, private val destination: SwDestination.SwConnect) : Node(buildContext) {
    @androidx.compose.runtime.Composable
    override fun View(modifier: Modifier) {
        ConnectContent(
            mineAvatar = destination.mineAvatar,
            mineName = destination.mineName,
            targetAvatar = destination.targetAvatar,
            targetName = destination.targetName,
            targetMeta = destination.targetMeta,
            onClose = { nav.pop() },
            onStart = { nav.replace(destination.toFlash()) },
        )
    }
}

private class SwFlashNode(buildContext: BuildContext, private val nav: SwNavHolder, private val destination: SwDestination.SwFlash) : Node(buildContext) {
    private val social = SwAppRuntime.socialRepository()
    private val presenter = SwFlashPresenter(
        chat = SwChatUseCase(social),
        profile = SwProfileUseCase(social),
        userId = destination.userId,
        nickname = destination.nickname,
        cover = destination.cover,
        age = destination.age,
        online = destination.online,
        distance = destination.distance,
        source = destination.source,
        onOpenThread = { userId, relationId, nickname, avatar ->
            nav.replace(SwDestination.SwChat(userId, relationId, nickname, avatar))
        },
        onPay = { kind, scenario -> nav.push(SwDestination.SwPay(kind, scenario)) },
    )

    @androidx.compose.runtime.Composable
    override fun View(modifier: Modifier) {
        FlashContent(
            nickname = destination.nickname,
            cover = destination.cover,
            age = destination.age,
            online = destination.online,
            distance = destination.distance,
            mineAvatar = destination.mineAvatar,
            model = presenter.uiModel,
            intent = { presenter.intent(it) },
            onClose = { nav.pop() },
        )
    }
}

private class SwChatNode(buildContext: BuildContext, nav: SwNavHolder, destination: SwDestination.SwChat) : Node(buildContext) {
    private val presenter = com.whispr.ui.chat.SwChatPresenter(
        SwChatUseCase(SwAppRuntime.socialRepository()),
        destination,
        onBack = { nav.pop() },
        onOpenProfile = { nav.openDetail(destination.userId, SwOpenFrom.SwChat) },
    )
    override fun onBuilt() { super.onBuilt(); presenter.start() }
    @androidx.compose.runtime.Composable
    override fun View(modifier: Modifier) { ChatContent(presenter.uiModel) { presenter.intent(it) } }
}

private class SwEditNode(buildContext: BuildContext, nav: SwNavHolder) : Node(buildContext) {
    private val presenter = com.whispr.ui.edit.SwEditPresenter(SwProfileUseCase(SwAppRuntime.socialRepository())) { nav.pop() }
    override fun onBuilt() { super.onBuilt(); presenter.start() }
    @androidx.compose.runtime.Composable
    override fun View(modifier: Modifier) { EditContent(presenter.uiModel) { presenter.intent(it) } }
}

private class SwVisitorsNode(buildContext: BuildContext, nav: SwNavHolder) : Node(buildContext) {
    private val presenter = com.whispr.ui.visitors.SwVisitorsPresenter(SwProfileUseCase(SwAppRuntime.socialRepository()), { nav.pop() }) {
        nav.openDetail(it, SwOpenFrom.Visitor)
    }
    override fun onBuilt() { super.onBuilt(); presenter.start() }
    @androidx.compose.runtime.Composable
    override fun View(modifier: Modifier) { VisitorsContent(presenter.uiModel) { presenter.intent(it) } }
}

private class SwFeedbackNode(buildContext: BuildContext, nav: SwNavHolder) : Node(buildContext) {
    private val presenter = com.whispr.ui.feedback.SwFeedbackPresenter(SwProfileUseCase(SwAppRuntime.socialRepository())) { nav.pop() }
    @androidx.compose.runtime.Composable
    override fun View(modifier: Modifier) { FeedbackContent(presenter.uiModel) { presenter.intent(it) } }
}

private class SwWebNode(buildContext: BuildContext, private val nav: SwNavHolder, private val destination: SwDestination.SwWeb) : Node(buildContext) {
    @androidx.compose.runtime.Composable
    override fun View(modifier: Modifier) { WebContent(destination.title, destination.url) { nav.pop() } }
}

private class SwPayNode(buildContext: BuildContext, nav: SwNavHolder, destination: SwDestination.SwPay) : Node(buildContext) {
    private val presenter = com.whispr.ui.pay.SwPayPresenter(
        SwPayUseCase(SwAppRuntime.socialRepository(), SwAppRuntime.billing(), SwAppRuntime.session),
        destination.kind,
        destination.scenario,
    ) { nav.pop() }
    override fun onBuilt() { super.onBuilt(); presenter.start() }
    @androidx.compose.runtime.Composable
    override fun View(modifier: Modifier) { PayContent(presenter.uiModel) { presenter.intent(it) } }
}

private fun String.toOpenFrom(): SwOpenFrom = runCatching { SwOpenFrom.valueOf(this) }.getOrDefault(SwOpenFrom.Home)

class SwMainActivity : NodeActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
        )
        super.onCreate(savedInstanceState)
        setContent { ShellHost(appyxV1IntegrationPoint, hostMode = false) {} }
    }
}

@Composable
fun ShellHost(integrationPoint: IntegrationPoint, hostMode: Boolean, onHostEnded: () -> Unit) {
    CompositionLocalProvider(LocalTokens provides SwTokens.whispr()) {
        val tokens = LocalTokens.current
        Box(
            Modifier
                .fillMaxSize()
                .background(tokens.backgroundStart)
                .windowInsetsPadding(WindowInsets.statusBars.union(WindowInsets.displayCutout).union(WindowInsets.navigationBars))
                .imePadding(),
        ) {
            NodeHost(integrationPoint = integrationPoint) { SwRootNode(it, hostMode, onHostEnded) }
        }
    }
}
