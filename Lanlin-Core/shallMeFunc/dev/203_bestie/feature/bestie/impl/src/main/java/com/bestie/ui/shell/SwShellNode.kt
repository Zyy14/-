package com.bestie.ui.shell

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.FavoriteBorder
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.Person
import androidx.compose.material.icons.outlined.Shield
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
import com.bestie.domain.social.SwOpenFrom
import com.bestie.domain.social.SwPersonCard
import com.bestie.domain.social.SwProfileSnapshot
import com.bestie.host.SwHostConfig
import com.bestie.internal.SwRuntime
import com.bestie.nav.SwContentRoute
import com.bestie.ui.chat.swFuncChatListContent
import com.bestie.ui.chat.SwChatListPresenter
import com.bestie.ui.chat.swFuncThreadContent
import com.bestie.ui.chat.SwThreadPresenter
import com.bestie.ui.chat.swFuncVoiceContent
import com.bestie.ui.chat.SwVoicePresenter
import com.bestie.ui.flash.swFuncConnectContent
import com.bestie.ui.flash.swFuncFlashContent
import com.bestie.ui.flash.SwFlashPresenter
import com.bestie.ui.chrome.swFuncGlyph
import com.bestie.ui.chrome.swFuncLoadingBody
import com.bestie.ui.chrome.swFuncLabel
import com.bestie.ui.chrome.swFuncPrimaryButton
import com.bestie.ui.chrome.swFuncTabBar
import com.bestie.ui.home.swFuncHomeContent
import com.bestie.ui.home.SwHomePresenter
import com.bestie.ui.likes.swFuncLikesContent
import com.bestie.ui.likes.SwLikesPresenter
import com.bestie.ui.login.swFuncLoginContent
import com.bestie.ui.login.SwLoginPresenter
import com.bestie.ui.model.SwUiModel
import com.bestie.ui.pay.swFuncPayContent
import com.bestie.ui.pay.SwPayPresenter
import com.bestie.ui.person.swFuncPersonContent
import com.bestie.ui.person.SwPersonPresenter
import com.bestie.ui.profile.swFuncEditContent
import com.bestie.ui.profile.SwEditPresenter
import com.bestie.ui.profile.swFuncFeedbackContent
import com.bestie.ui.profile.SwFeedbackPresenter
import com.bestie.ui.profile.swFuncHelpContent
import com.bestie.ui.profile.swFuncProfileContent
import com.bestie.ui.profile.SwProfilePresenter
import com.bestie.ui.profile.swFuncVisitorsContent
import com.bestie.ui.profile.SwVisitorsPresenter
import com.bestie.ui.profile.swFuncWebContent
import com.bestie.ui.token.SwTokens
import com.bumble.appyx.core.composable.Children
import com.bumble.appyx.core.modality.BuildContext
import com.bumble.appyx.core.node.Node
import com.bumble.appyx.core.node.ParentNode
import com.bumble.appyx.navmodel.backstack.BackStack
import com.bumble.appyx.navmodel.backstack.operation.newRoot
import com.bumble.appyx.navmodel.backstack.operation.pop
import com.bumble.appyx.navmodel.backstack.operation.push

private class SwPageHolder(private val pages: BackStack<SwContentRoute>) {
    fun swFuncOpen(route: SwContentRoute) { pages.push(route) }
    fun swFuncPop() { pages.pop() }
    fun swFuncReplace(route: SwContentRoute) {
        pages.pop()
        pages.push(route)
    }
    fun swFuncReset() { pages.newRoot(SwContentRoute.SwHub) }
}

class SwShellNode(
    buildContext: BuildContext,
    private val hostMode: Boolean,
    private val onHostEnded: () -> Unit,
    private val pages: BackStack<SwContentRoute> = BackStack(
        initialElement = SwContentRoute.SwHub,
        savedStateMap = buildContext.savedStateMap,
    ),
) : ParentNode<SwContentRoute>(navModel = pages, buildContext = buildContext) {
    private val holder = SwPageHolder(pages)

    override fun resolve(navTarget: SwContentRoute, buildContext: BuildContext): Node = when (navTarget) {
        SwContentRoute.SwHub -> Node(buildContext)
        is SwContentRoute.SwPerson -> SwPersonNode(buildContext, navTarget, holder)
        is SwContentRoute.SwThread -> SwThreadNode(buildContext, navTarget, holder)
        is SwContentRoute.SwVoice -> SwVoiceNode(buildContext, navTarget, holder)
        SwContentRoute.SwEdit -> SwEditNode(buildContext, holder)
        SwContentRoute.SwFeedback -> SwFeedbackNode(buildContext, holder)
        SwContentRoute.SwHelp -> SwHelpNode(buildContext, holder)
        SwContentRoute.SwVisitors -> SwVisitorsNode(buildContext, holder)
        is SwContentRoute.SwWeb -> SwWebNode(buildContext, navTarget, holder)
        is SwContentRoute.SwPay -> SwPayNode(buildContext, navTarget, holder)
        is SwContentRoute.SwConnect -> SwConnectNode(buildContext, navTarget, holder)
        is SwContentRoute.SwFlash -> SwFlashNode(buildContext, navTarget, holder)
    }

    @Composable
    override fun View(modifier: Modifier) {
        val runtime = SwRuntime.swFuncGet()
        var swVarBooting by remember { mutableStateOf(true) }
        var swVarSignedIn by remember { mutableStateOf(false) }
        var swVarAgreed by remember { mutableStateOf(false) }
        LaunchedEffect(Unit) {
            runtime.session.swFuncAwaitReady()
            runtime.local.swFuncAwaitReady()
            swVarSignedIn = hostMode || runtime.session.swFuncIsSignedIn()
            swVarAgreed = runtime.profileUseCase.swFuncAgreementAccepted()
            swVarBooting = false
        }
        if (swVarBooting) {
            swFuncLoadingBody()
            return
        }
        var swVarPrivacy by remember { mutableStateOf(false) }
        var swVarTerms by remember { mutableStateOf(false) }
        val endSession = {
            holder.swFuncReset()
            swVarSignedIn = false
            if (hostMode) onHostEnded()
        }
        if (!swVarSignedIn) {
            Box(modifier) {
                swFuncLoginContent(
                    SwLoginPresenter(
                        login = runtime.loginUseCase,
                        onSignedIn = { swVarSignedIn = true },
                        onWeb = { title, url -> holder.swFuncOpen(SwContentRoute.SwWeb(title, url)) },
                    ).swFuncPresent(),
                )
                Children(navModel = pages, modifier = Modifier.fillMaxSize())
            }
            return
        }
        if (!swVarAgreed) {
            Box(modifier) {
                swFuncAgreement(
                    privacy = swVarPrivacy,
                    terms = swVarTerms,
                    onPrivacy = { swVarPrivacy = !swVarPrivacy },
                    onTerms = { swVarTerms = !swVarTerms },
                    onOpenPrivacy = { holder.swFuncOpen(SwContentRoute.SwWeb("Privacy Policy", SwHostConfig.swVarPrivacyUrl)) },
                    onOpenTerms = { holder.swFuncOpen(SwContentRoute.SwWeb("Terms of Service", SwHostConfig.swVarTermsUrl)) },
                    onAgree = {
                        runtime.profileUseCase.swFuncAcceptAgreement()
                        swVarAgreed = true
                    },
                    enabled = swVarPrivacy && swVarTerms,
                )
                Children(navModel = pages, modifier = Modifier.fillMaxSize())
            }
            return
        }
        var swVarSelected by rememberSaveable { mutableIntStateOf(0) }
        if (swVarSelected > 3) swVarSelected = 3
        Box(modifier) {
            Column(Modifier.fillMaxSize()) {
                Box(Modifier.weight(1f)) {
                    when (swVarSelected) {
                        0 -> swFuncHomeContent(remember { SwHomePresenter(runtime.homeUseCase) { swFuncOpenPerson(it) } }.swFuncPresent())
                        1 -> swFuncChatListContent(remember { SwChatListPresenter(runtime.chatUseCase) { swFuncOpenThread(it) } }.swFuncPresent())
                        2 -> swFuncLikesContent(
                            remember {
                                SwLikesPresenter(
                                    runtime.likesUseCase,
                                    runtime.chatUseCase,
                                    { swFuncOpenLike(it) },
                                    { kind, scenario -> holder.swFuncOpen(SwContentRoute.SwPay(kind, scenario)) },
                                    { userId, relationId, nickname, avatar ->
                                        holder.swFuncOpen(SwContentRoute.SwThread(userId, relationId, nickname, avatar))
                                    },
                                )
                            }.swFuncPresent(),
                        )
                        else -> swFuncProfileContent(
                            remember {
                                SwProfilePresenter(
                                    profile = runtime.profileUseCase,
                                    onEdit = { holder.swFuncOpen(SwContentRoute.SwEdit) },
                                    onPay = { holder.swFuncOpen(SwContentRoute.SwPay(it, "MyInfo")) },
                                    onVisitors = { holder.swFuncOpen(SwContentRoute.SwVisitors) },
                                    onWeb = { title, url -> holder.swFuncOpen(SwContentRoute.SwWeb(title, url)) },
                                    onFeedback = { holder.swFuncOpen(SwContentRoute.SwFeedback) },
                                    onHelp = { holder.swFuncOpen(SwContentRoute.SwHelp) },
                                    onSignedOut = endSession,
                                )
                            }.swFuncPresent(),
                        )
                    }
                }
                swFuncTabBar(
                    listOf(
                        Icons.Outlined.Home to "Home",
                        Icons.Outlined.ChatBubbleOutline to "Chat",
                        Icons.Outlined.FavoriteBorder to "Likes",
                        Icons.Outlined.Person to "Me",
                    ),
                    swVarSelected,
                ) { swVarSelected = it }
            }
            Children(navModel = pages, modifier = Modifier.fillMaxSize())
            SwReportLocation(runtime.profileUseCase)
        }
    }

    private fun swFuncOpenPerson(card: SwPersonCard) = holder.swFuncOpen(SwContentRoute.SwPerson(card.swVarUserId, SwOpenFrom.Home.name))
    private fun swFuncOpenLike(card: SwPersonCard) = holder.swFuncOpen(SwContentRoute.SwPerson(card.swVarUserId, SwOpenFrom.Likes.name))
    private fun swFuncOpenThread(thread: com.bestie.domain.social.SwThreadItem) =
        holder.swFuncOpen(SwContentRoute.SwThread(thread.swVarUserId, thread.swVarRelationId, thread.swVarNickname, thread.swVarAvatar))
}

@Composable
private fun swFuncAgreement(
    privacy: Boolean,
    terms: Boolean,
    onPrivacy: () -> Unit,
    onTerms: () -> Unit,
    onOpenPrivacy: () -> Unit,
    onOpenTerms: () -> Unit,
    onAgree: () -> Unit,
    enabled: Boolean,
) {
    Box(Modifier.fillMaxSize().background(SwTokens.scrim), contentAlignment = Alignment.Center) {
        Column(
            Modifier.padding(SwTokens.spaceL).fillMaxWidth().clip(RoundedCornerShape(SwTokens.radiusL)).background(SwTokens.cream).padding(SwTokens.spaceXl),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Box(Modifier.size(SwTokens.spaceXxl).clip(CircleShape).background(SwTokens.glow), contentAlignment = Alignment.Center) {
                swFuncGlyph(Icons.Outlined.Shield, SwTokens.white, null)
            }
            swFuncLabel("Welcome to ${SwHostConfig.swVarDisplayName}", SwTokens.titleLarge)
            swFuncLabel("Please read and agree to our agreements to continue", SwTokens.bodyMedium)
            swFuncCheckRow(privacy, "I have read and agree to the ", "Privacy Policy", onPrivacy, onOpenPrivacy)
            swFuncCheckRow(terms, "I have read and agree to the ", "Terms of Service", onTerms, onOpenTerms)
            swFuncPrimaryButton("Agree and Continue", onAgree, enabled)
        }
    }
}

@Composable
private fun swFuncCheckRow(checked: Boolean, text: String, link: String, onCheck: () -> Unit, onLink: () -> Unit) {
    Row(
        Modifier
            .padding(top = SwTokens.spaceM)
            .fillMaxWidth()
            .clip(RoundedCornerShape(SwTokens.radiusChip))
            .background(SwTokens.grayWarm)
            .padding(SwTokens.spaceM),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(SwTokens.icon).clip(RoundedCornerShape(SwTokens.spaceXs)).background(if (checked) SwTokens.pinkGlow else SwTokens.grayMilk).clickable(onClick = onCheck))
        swFuncLabel(text, SwTokens.bodyMedium)
        Box(Modifier.clickable(onClick = onLink)) { swFuncLabel(link, SwTokens.bodyMedium.copy(color = SwTokens.pinkGlow)) }
    }
}

private class SwPersonNode(
    buildContext: BuildContext,
    private val route: SwContentRoute.SwPerson,
    private val holder: SwPageHolder,
) : Node(buildContext) {
    @Composable
    override fun View(modifier: Modifier) {
        val runtime = SwRuntime.swFuncGet()
        swFuncPersonContent(
            remember {
                SwPersonPresenter(
                    runtime.chatUseCase,
                    runtime.profileUseCase,
                    route.swVarUserId,
                    route.swVarFrom,
                    holder::swFuncPop,
                    { userId, relationId, nickname, avatar ->
                        holder.swFuncOpen(SwContentRoute.SwThread(userId, relationId, nickname, avatar))
                    },
                    { kind, scenario -> holder.swFuncOpen(SwContentRoute.SwPay(kind, scenario)) },
                    { card, me, source -> holder.swFuncOpen(swFuncConnectRoute(card, me, source)) },
                    { card, me, source -> holder.swFuncOpen(swFuncFlashRoute(card, me, source)) },
                )
            }.swFuncPresent(),
            onBack = holder::swFuncPop,
            modifier = modifier,
        )
    }
}

private class SwThreadNode(
    buildContext: BuildContext,
    private val route: SwContentRoute.SwThread,
    private val holder: SwPageHolder,
) : Node(buildContext) {
    @Composable
    override fun View(modifier: Modifier) {
        val runtime = SwRuntime.swFuncGet()
        swFuncThreadContent(
            remember {
                SwThreadPresenter(
                    runtime.chatUseCase,
                    route.swVarUserId,
                    route.swVarRelationId,
                    route.swVarNickname,
                    route.swVarAvatar,
                    holder::swFuncPop,
                )
            }.swFuncPresent(),
            title = route.swVarNickname,
            avatar = route.swVarAvatar,
            onBack = holder::swFuncPop,
            modifier = modifier,
        )
    }
}

private class SwVoiceNode(
    buildContext: BuildContext,
    private val route: SwContentRoute.SwVoice,
    private val holder: SwPageHolder,
) : Node(buildContext) {
    @Composable
    override fun View(modifier: Modifier) {
        swFuncVoiceContent(remember { SwVoicePresenter(route.swVarName, route.swVarAvatar, holder::swFuncPop) }.swFuncPresent(), modifier)
    }
}

private class SwEditNode(buildContext: BuildContext, private val holder: SwPageHolder) : Node(buildContext) {
    @Composable
    override fun View(modifier: Modifier) {
        val runtime = SwRuntime.swFuncGet()
        swFuncEditContent(remember { SwEditPresenter(runtime.profileUseCase, holder::swFuncPop) }.swFuncPresent(), modifier)
    }
}

private class SwFeedbackNode(buildContext: BuildContext, private val holder: SwPageHolder) : Node(buildContext) {
    @Composable
    override fun View(modifier: Modifier) {
        val runtime = SwRuntime.swFuncGet()
        swFuncFeedbackContent(remember { SwFeedbackPresenter(runtime.profileUseCase, holder::swFuncPop) }.swFuncPresent(), modifier)
    }
}

private class SwHelpNode(buildContext: BuildContext, private val holder: SwPageHolder) : Node(buildContext) {
    @Composable
    override fun View(modifier: Modifier) { swFuncHelpContent(holder::swFuncPop, modifier) }
}

private class SwVisitorsNode(buildContext: BuildContext, private val holder: SwPageHolder) : Node(buildContext) {
    @Composable
    override fun View(modifier: Modifier) {
        val runtime = SwRuntime.swFuncGet()
        swFuncVisitorsContent(
            remember {
                SwVisitorsPresenter(runtime.profileUseCase, { row ->
                    holder.swFuncOpen(SwContentRoute.SwPerson(row.swVarUserId, SwOpenFrom.Visitor.name))
                }, holder::swFuncPop)
            }.swFuncPresent(),
            onBack = holder::swFuncPop,
            modifier = modifier,
        )
    }
}

private class SwWebNode(
    buildContext: BuildContext,
    private val route: SwContentRoute.SwWeb,
    private val holder: SwPageHolder,
) : Node(buildContext) {
    @Composable
    override fun View(modifier: Modifier) { swFuncWebContent(route.swVarTitle, route.swVarUrl, holder::swFuncPop, modifier) }
}

private fun SwPersonCard.swFuncLargePhoto(): String =
    swVarCovers.firstOrNull { it.isNotBlank() } ?: swVarCover.ifBlank { swVarAvatar }

private fun swFuncConnectRoute(card: SwPersonCard, me: SwProfileSnapshot, source: String) = SwContentRoute.SwConnect(
    swVarMineAvatar = me.swVarCovers.firstOrNull { it.isNotBlank() } ?: me.swVarAvatar,
    swVarMineName = me.swVarNickname.ifBlank { "You" },
    swVarTargetAvatar = card.swFuncLargePhoto(),
    swVarTargetName = card.swVarNickname.ifBlank { "Them" },
    swVarTargetMeta = listOfNotNull(
        card.swVarAge.takeIf { it > 0 }?.toString(),
        card.swVarDistance.takeIf { it.isNotBlank() && !it.equals("Nearby", true) },
        if (card.swVarOnline) "Online" else null,
    ).joinToString(" · "),
    swVarUserId = card.swVarUserId,
    swVarNickname = card.swVarNickname,
    swVarCover = card.swFuncLargePhoto(),
    swVarAge = card.swVarAge,
    swVarOnline = card.swVarOnline,
    swVarDistance = card.swVarDistance,
    swVarSource = source,
)

private fun swFuncFlashRoute(card: SwPersonCard, me: SwProfileSnapshot, source: String) = SwContentRoute.SwFlash(
    swVarUserId = card.swVarUserId,
    swVarNickname = card.swVarNickname,
    swVarCover = card.swFuncLargePhoto(),
    swVarAge = card.swVarAge,
    swVarOnline = card.swVarOnline,
    swVarDistance = card.swVarDistance,
    swVarMineAvatar = me.swVarCovers.firstOrNull { it.isNotBlank() } ?: me.swVarAvatar,
    swVarSource = source,
)

private class SwConnectNode(
    buildContext: BuildContext,
    private val route: SwContentRoute.SwConnect,
    private val holder: SwPageHolder,
) : Node(buildContext) {
    @Composable
    override fun View(modifier: Modifier) {
        swFuncConnectContent(
            mineAvatar = route.swVarMineAvatar,
            mineName = route.swVarMineName,
            targetAvatar = route.swVarTargetAvatar,
            targetName = route.swVarTargetName,
            targetMeta = route.swVarTargetMeta,
            onClose = holder::swFuncPop,
            onStart = {
                holder.swFuncReplace(
                    SwContentRoute.SwFlash(
                        swVarUserId = route.swVarUserId,
                        swVarNickname = route.swVarNickname,
                        swVarCover = route.swVarCover,
                        swVarAge = route.swVarAge,
                        swVarOnline = route.swVarOnline,
                        swVarDistance = route.swVarDistance,
                        swVarMineAvatar = route.swVarMineAvatar,
                        swVarSource = route.swVarSource,
                    ),
                )
            },
            modifier = modifier,
        )
    }
}

private class SwFlashNode(
    buildContext: BuildContext,
    private val swVarRoute: SwContentRoute.SwFlash,
    private val swVarHolder: SwPageHolder,
) : Node(buildContext) {
    @Composable
    override fun View(modifier: Modifier) {
        val runtime = SwRuntime.swFuncGet()
        swFuncFlashContent(
            nickname = swVarRoute.swVarNickname,
            cover = swVarRoute.swVarCover,
            age = swVarRoute.swVarAge,
            online = swVarRoute.swVarOnline,
            distance = swVarRoute.swVarDistance,
            mineAvatar = swVarRoute.swVarMineAvatar,
            model = remember {
                SwFlashPresenter(
                    runtime.chatUseCase,
                    runtime.profileUseCase,
                    swVarRoute.swVarUserId,
                    swVarRoute.swVarNickname,
                    swVarRoute.swVarCover,
                    swVarRoute.swVarSource,
                    { userId, relationId, name, avatar ->
                        swVarHolder.swFuncReplace(SwContentRoute.SwThread(userId, relationId, name, avatar))
                    },
                    { kind, scenario -> swVarHolder.swFuncOpen(SwContentRoute.SwPay(kind, scenario)) },
                )
            }.swFuncPresent(),
            onClose = swVarHolder::swFuncPop,
            modifier = modifier,
        )
    }
}

private class SwPayNode(
    buildContext: BuildContext,
    private val swVarRoute: SwContentRoute.SwPay,
    private val swVarHolder: SwPageHolder,
) : Node(buildContext) {
    @Composable
    override fun View(modifier: Modifier) {
        val runtime = SwRuntime.swFuncGet()
        val title = if (swVarRoute.swVarKind == "FlashChat") "Flash Chat" else "${SwHostConfig.swVarDisplayName} Premium"
        swFuncPayContent(
            remember { SwPayPresenter(runtime.payUseCase, swVarRoute.swVarKind, swVarRoute.swVarScenario, swVarHolder::swFuncPop) }.swFuncPresent(),
            title = title,
            onBack = swVarHolder::swFuncPop,
            modifier = modifier,
        )
    }
}
