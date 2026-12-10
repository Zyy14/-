package com.shallwe.ui.root

import android.os.Parcelable
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import com.bumble.appyx.core.composable.Children
import com.bumble.appyx.core.modality.BuildContext
import com.bumble.appyx.core.node.Node
import com.bumble.appyx.core.node.ParentNode
import com.bumble.appyx.core.node.ParentNodeView
import com.bumble.appyx.navmodel.backstack.BackStack
import com.bumble.appyx.navmodel.backstack.operation.Replace
import com.shallwe.data.db.SwSessionStore
import com.shallwe.ui.login.SwLoginNode
import com.shallwe.ui.shell.SwMainNode
import kotlinx.parcelize.Parcelize
import org.koin.core.context.GlobalContext

class SwRootNode(
    buildContext: BuildContext,
) : ParentNode<SwRootNode.SwNavTarget>(
    navModel = BackStack(
        initialElement = if (GlobalContext.get().get<SwSessionStore>().swFuncIsSignedIn()) {
            SwNavTarget.SwMain
        } else {
            SwNavTarget.SwLogin
        },
        savedStateMap = buildContext.savedStateMap,
    ),
    buildContext = buildContext,
    view = SwRootView,
) {
    private val swVarStack: BackStack<SwNavTarget>
        get() = navModel as BackStack<SwNavTarget>

    @Parcelize
    sealed class SwNavTarget : Parcelable {
        data object SwLogin : SwNavTarget()
        data object SwMain : SwNavTarget()
    }

    override fun resolve(navTarget: SwNavTarget, buildContext: BuildContext): Node {
        return when (navTarget) {
            SwNavTarget.SwLogin -> SwLoginNode(
                buildContext = buildContext,
                swVarOnLoggedIn = { swVarStack.accept(Replace(SwNavTarget.SwMain)) },
            )
            SwNavTarget.SwMain -> SwMainNode(
                buildContext = buildContext,
                swVarOnLoggedOut = { swVarStack.accept(Replace(SwNavTarget.SwLogin)) },
            )
        }
    }
}

private object SwRootView : ParentNodeView<SwRootNode.SwNavTarget> {
    @Composable
    override fun ParentNode<SwRootNode.SwNavTarget>.NodeView(modifier: Modifier) {
        Children(
            navModel = navModel,
            modifier = modifier,
        )
    }
}
