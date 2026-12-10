package com.shallwe.ui.login

import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import com.bumble.appyx.core.modality.BuildContext
import com.bumble.appyx.core.node.Node
import com.bumble.appyx.core.node.NodeView

class SwLoginNode(
    buildContext: BuildContext,
    private val swVarOnLoggedIn: () -> Unit,
) : Node(
    buildContext = buildContext,
    view = object : NodeView {
        @Composable
        override fun View(modifier: Modifier) {
            swFuncLoginView(onLoggedIn = swVarOnLoggedIn, modifier = modifier)
        }
    },
)
