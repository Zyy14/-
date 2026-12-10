package com.shallwe.ui.shell

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import com.shallwe.di.SwInject
import com.shallwe.ui.account.SwEditContent
import com.shallwe.ui.account.SwSettingsContent
import com.shallwe.ui.account.SwVisitorsContent
import com.shallwe.ui.chat.SwChatContent
import com.shallwe.ui.detail.SwDetailContent
import com.shallwe.ui.login.SwLoginContent
import com.shallwe.ui.social.SwPayContent
import com.shallwe.ui.token.SwFitTokens

@Composable
fun SwShellContent(hostMode: Boolean, onHostEnded: () -> Unit = {}) {
    val session = remember { SwInject.graph.sessionStore }
    val navigator = rememberSwNavigator(hostMode, session.swFuncIsSignedIn(), onHostEnded)
    val screen = navigator.peek() ?: SwScreen.Login
    val tabsAlive = navigator.peekBackStack().any { it == SwScreen.Tabs }
    MaterialTheme(
        colorScheme = lightColorScheme(
            primary = SwFitTokens.swVarPink,
            onPrimary = SwFitTokens.swVarOnAccent,
            background = SwFitTokens.swVarCanvas,
            surface = SwFitTokens.swVarSurface,
            onSurface = SwFitTokens.swVarInk,
        ),
    ) {
        BackHandler(enabled = navigator.peekBackStack().size > 1) {
            navigator.pop()
        }
        Box(Modifier.fillMaxSize()) {
            if (tabsAlive) {
                Box(
                    Modifier
                        .fillMaxSize()
                        .graphicsLayer { alpha = if (screen == SwScreen.Tabs) 1f else 0f },
                ) {
                    SwTabsContent(navigator)
                }
            }
            when (val leaf = screen) {
                SwScreen.Login -> SwLoginContent(navigator)
                SwScreen.Tabs -> Unit
                is SwScreen.Detail -> SwDetailContent(leaf.userId, leaf.from, navigator)
                is SwScreen.Chat -> SwChatContent(
                    userId = leaf.userId,
                    relationId = leaf.relationId,
                    nickname = leaf.nickname,
                    avatar = leaf.avatar,
                    navigator = navigator,
                )
                SwScreen.Settings -> SwSettingsContent(navigator)
                SwScreen.Visitors -> SwVisitorsContent(navigator)
                SwScreen.Edit -> SwEditContent(navigator)
                is SwScreen.Pay -> SwPayContent(leaf.kind, leaf.scenario, leaf.entry, navigator)
            }
        }
    }
}
