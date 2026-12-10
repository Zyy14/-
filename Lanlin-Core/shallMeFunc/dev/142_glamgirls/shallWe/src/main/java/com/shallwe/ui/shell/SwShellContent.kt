package com.shallwe.ui.shell

import android.os.Parcelable
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import com.shallwe.di.SwInject
import com.shallwe.domain.social.SwOpenFrom
import com.shallwe.ui.account.SwEditContent
import com.shallwe.ui.account.SwSettingsContent
import com.shallwe.ui.account.SwVisitorsContent
import com.shallwe.ui.chat.SwChatContent
import com.shallwe.ui.detail.SwDetailContent
import com.shallwe.ui.login.SwLoginContent
import com.shallwe.ui.social.SwPayContent
import com.shallwe.ui.token.SwFitTokens
import kotlinx.parcelize.Parcelize

sealed interface SwShellAction {
    data object EnterMain : SwShellAction
    data object ShowLogin : SwShellAction
    data object LoggedOut : SwShellAction
    data class OpenDetail(val userId: String, val from: SwOpenFrom) : SwShellAction
    data class OpenChat(
        val userId: String,
        val relationId: String,
        val nickname: String,
        val avatar: String,
    ) : SwShellAction
    data object OpenSettings : SwShellAction
    data object OpenVisitors : SwShellAction
    data object OpenEdit : SwShellAction
    data class OpenPay(val kind: String, val scenario: String, val entry: String) : SwShellAction
    data object Pop : SwShellAction
}

@Parcelize
sealed interface SwLeaf : Parcelable {
    data object Login : SwLeaf
    data object Tabs : SwLeaf
    data class Detail(val userId: String, val from: SwOpenFrom) : SwLeaf
    data class Chat(
        val userId: String,
        val relationId: String,
        val nickname: String,
        val avatar: String,
    ) : SwLeaf
    data object Settings : SwLeaf
    data object Visitors : SwLeaf
    data object Edit : SwLeaf
    data class Pay(val kind: String, val scenario: String, val entry: String) : SwLeaf
}

@Parcelize
private data class SwStack(val leaves: List<SwLeaf>) : Parcelable

private class SwShellHold(
    val leaves: List<SwLeaf>,
    val pending: SwShellAction?,
    val trySendAction: (SwShellAction) -> Unit,
    val commit: (SwShellAction) -> Unit,
)

@Composable
private fun SwShellPresenter(hostMode: Boolean): SwShellHold {
    val session = androidx.compose.runtime.remember { SwInject.graph.sessionStore }
    val initial = if (hostMode || session.swFuncIsSignedIn()) SwLeaf.Tabs else SwLeaf.Login
    var stack by rememberSaveable { mutableStateOf(SwStack(listOf(initial))) }
    var pending by androidx.compose.runtime.remember { mutableStateOf<SwShellAction?>(null) }
    val trySendAction: (SwShellAction) -> Unit = { action -> pending = action }
    val commit: (SwShellAction) -> Unit = { action ->
        stack = SwStack(swFuncReduce(stack.leaves, action))
        pending = null
    }
    return SwShellHold(stack.leaves, pending, trySendAction, commit)
}

private fun swFuncReduce(leaves: List<SwLeaf>, action: SwShellAction): List<SwLeaf> {
    return when (action) {
        SwShellAction.EnterMain -> listOf(SwLeaf.Tabs)
        SwShellAction.ShowLogin -> listOf(SwLeaf.Login)
        SwShellAction.LoggedOut -> listOf(SwLeaf.Login)
        is SwShellAction.OpenDetail -> leaves + SwLeaf.Detail(action.userId, action.from)
        is SwShellAction.OpenChat -> leaves + SwLeaf.Chat(action.userId, action.relationId, action.nickname, action.avatar)
        SwShellAction.OpenSettings -> leaves + SwLeaf.Settings
        SwShellAction.OpenVisitors -> leaves + SwLeaf.Visitors
        SwShellAction.OpenEdit -> leaves + SwLeaf.Edit
        is SwShellAction.OpenPay -> leaves + SwLeaf.Pay(action.kind, action.scenario, action.entry)
        SwShellAction.Pop -> if (leaves.size > 1) leaves.dropLast(1) else leaves
    }
}

@Composable
fun SwShellContent(hostMode: Boolean, onHostEnded: () -> Unit = {}) {
    val shell = SwShellPresenter(hostMode)
    MaterialTheme(
        colorScheme = lightColorScheme(
            primary = SwFitTokens.swVarRose,
            onPrimary = Color.White,
            background = Color(0xFFE99BA7),
            surface = Color.White,
            onSurface = SwFitTokens.swVarInk,
        ),
    ) {
        LaunchedEffect(shell.pending) {
            val action = shell.pending ?: return@LaunchedEffect
            if (action == SwShellAction.LoggedOut && hostMode) {
                onHostEnded()
            } else {
                shell.commit(action)
            }
        }
        BackHandler(enabled = shell.leaves.size > 1) {
            shell.trySendAction(SwShellAction.Pop)
        }
        val top = shell.leaves.last()
        val keepTabs = top != SwLeaf.Login && shell.leaves.any { it == SwLeaf.Tabs }
        Box(Modifier.fillMaxSize()) {
            if (keepTabs) {
                SwTabsContent(
                    trySendAction = shell.trySendAction,
                    backEnabled = top == SwLeaf.Tabs,
                )
            }
            if (top != SwLeaf.Tabs) {
                Box(
                    Modifier
                        .fillMaxSize()
                        .clickable(
                            indication = null,
                            interactionSource = remember { MutableInteractionSource() },
                            onClick = {},
                        ),
                ) {
                    when (top) {
                        SwLeaf.Login -> SwLoginContent(trySendAction = shell.trySendAction)
                        SwLeaf.Tabs -> Unit
                        is SwLeaf.Detail -> SwDetailContent(
                            userId = top.userId,
                            from = top.from,
                            trySendAction = shell.trySendAction,
                        )
                        is SwLeaf.Chat -> SwChatContent(
                            userId = top.userId,
                            relationId = top.relationId,
                            nickname = top.nickname,
                            avatar = top.avatar,
                            trySendAction = shell.trySendAction,
                        )
                        SwLeaf.Settings -> SwSettingsContent(trySendAction = shell.trySendAction)
                        SwLeaf.Visitors -> SwVisitorsContent(trySendAction = shell.trySendAction)
                        SwLeaf.Edit -> SwEditContent(trySendAction = shell.trySendAction)
                        is SwLeaf.Pay -> SwPayContent(
                            kind = top.kind,
                            scenario = top.scenario,
                            entry = top.entry,
                            trySendAction = shell.trySendAction,
                        )
                    }
                }
            }
        }
    }
}
