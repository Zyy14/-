package com.shallwe.ui.shell

import android.os.Parcelable
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import com.bumble.appyx.core.composable.Children
import com.bumble.appyx.core.modality.BuildContext
import com.bumble.appyx.core.node.Node
import com.bumble.appyx.core.node.ParentNode
import com.bumble.appyx.core.node.ParentNodeView
import com.bumble.appyx.navmodel.backstack.BackStack
import com.bumble.appyx.navmodel.backstack.operation.Pop
import com.bumble.appyx.navmodel.backstack.operation.Push
import com.shallwe.domain.social.SwOpenFrom
import com.shallwe.ui.account.SwEditNode
import com.shallwe.ui.account.SwSettingsNode
import com.shallwe.ui.account.SwVisitorsNode
import com.shallwe.ui.chat.SwChatNode
import com.shallwe.ui.detail.SwDetailNode
import kotlinx.parcelize.Parcelize

class SwMainNode(
    buildContext: BuildContext,
    private val swVarOnLoggedOut: () -> Unit,
) : ParentNode<SwMainNode.SwMainTarget>(
    navModel = BackStack(
        initialElement = SwMainTarget.SwTabs,
        savedStateMap = buildContext.savedStateMap,
    ),
    buildContext = buildContext,
    view = SwMainView,
) {
    private val swVarStack: BackStack<SwMainTarget>
        get() = navModel as BackStack<SwMainTarget>

    @Parcelize
    sealed class SwMainTarget : Parcelable {
        data object SwTabs : SwMainTarget()
        data class SwDetail(val swVarUserId: String, val swVarFrom: SwOpenFrom = SwOpenFrom.SwHome) : SwMainTarget()
        data class SwChat(
            val swVarUserId: String,
            val swVarRelationId: String,
            val swVarNickname: String,
            val swVarAvatar: String,
        ) : SwMainTarget()
        data object SwSettings : SwMainTarget()
        data object SwVisitors : SwMainTarget()
        data object SwEdit : SwMainTarget()
    }

    override fun resolve(navTarget: SwMainTarget, buildContext: BuildContext): Node {
        return when (navTarget) {
            SwMainTarget.SwTabs -> SwTabsNode(
                buildContext = buildContext,
                swVarOnOpenDetail = { card -> swVarStack.accept(Push(SwMainTarget.SwDetail(card.swVarUserId, SwOpenFrom.SwHome))) },
                swVarOnOpenSelf = { userId ->
                    if (userId.isNotBlank()) swVarStack.accept(Push(SwMainTarget.SwDetail(userId, SwOpenFrom.SwSelf)))
                },
                swVarOnOpenVisitors = { swVarStack.accept(Push(SwMainTarget.SwVisitors)) },
                swVarOnOpenSettings = { swVarStack.accept(Push(SwMainTarget.SwSettings)) },
                swVarOnEdit = { swVarStack.accept(Push(SwMainTarget.SwEdit)) },
                swVarOnOpenChat = { thread ->
                    swVarStack.accept(
                        Push(
                            SwMainTarget.SwChat(
                                swVarUserId = thread.swVarUserId,
                                swVarRelationId = thread.swVarRelationId,
                                swVarNickname = thread.swVarNickname,
                                swVarAvatar = thread.swVarAvatar,
                            ),
                        ),
                    )
                },
                swVarOnOpenLikeChat = { userId, relationId, nickname, avatar ->
                    swVarStack.accept(Push(SwMainTarget.SwChat(userId, relationId, nickname, avatar)))
                },
            )
            is SwMainTarget.SwDetail -> SwDetailNode(
                buildContext = buildContext,
                swVarUserId = navTarget.swVarUserId,
                swVarFrom = navTarget.swVarFrom,
                swVarOnBack = { swVarStack.accept(Pop()) },
                swVarOnEdit = { swVarStack.accept(Push(SwMainTarget.SwEdit)) },
                swVarOnChat = { userId, relationId, nickname, avatar ->
                    swVarStack.accept(Push(SwMainTarget.SwChat(userId, relationId, nickname, avatar)))
                },
            )
            is SwMainTarget.SwChat -> SwChatNode(
                buildContext = buildContext,
                swVarUserId = navTarget.swVarUserId,
                swVarRelationId = navTarget.swVarRelationId,
                swVarNickname = navTarget.swVarNickname,
                swVarAvatar = navTarget.swVarAvatar,
                swVarOnBack = { swVarStack.accept(Pop()) },
                swVarOnOpenProfile = { userId ->
                    if (userId.isNotBlank()) swVarStack.accept(Push(SwMainTarget.SwDetail(userId, SwOpenFrom.SwChat)))
                },
            )
            SwMainTarget.SwSettings -> SwSettingsNode(
                buildContext = buildContext,
                swVarOnBack = { swVarStack.accept(Pop()) },
                swVarOnLoggedOut = swVarOnLoggedOut,
            )
            SwMainTarget.SwVisitors -> SwVisitorsNode(
                buildContext = buildContext,
                swVarOnBack = { swVarStack.accept(Pop()) },
                swVarOnOpen = { userId -> swVarStack.accept(Push(SwMainTarget.SwDetail(userId, SwOpenFrom.SwVisitor))) },
                swVarOnExplore = { swVarStack.accept(Pop()) },
                swVarOnEdit = { swVarStack.accept(Push(SwMainTarget.SwEdit)) },
                swVarOnNeedVip = { swVarStack.accept(Pop()) },
            )
            SwMainTarget.SwEdit -> SwEditNode(
                buildContext = buildContext,
                swVarOnBack = { swVarStack.accept(Pop()) },
            )
        }
    }
}

private object SwMainView : ParentNodeView<SwMainNode.SwMainTarget> {
    @Composable
    override fun ParentNode<SwMainNode.SwMainTarget>.NodeView(modifier: Modifier) {
        Children(navModel = navModel, modifier = modifier)
    }
}
