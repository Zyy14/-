package com.shallwe.host

import android.graphics.Color
import android.os.Bundle
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color as ComposeColor
import com.bumble.appyx.core.integration.NodeHost
import com.bumble.appyx.core.integrationpoint.NodeActivity
import com.shallwe.ui.shell.SwMainNode

class SwHostActivity : NodeActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(Color.parseColor("#07101C")),
            navigationBarStyle = SystemBarStyle.dark(Color.parseColor("#121C2A")),
        )
        super.onCreate(savedInstanceState)
        setContent {
            Box(
                Modifier
                    .fillMaxSize()
                    .background(ComposeColor(0xFF07101C))
                    .windowInsetsPadding(
                        WindowInsets.statusBars
                            .union(WindowInsets.displayCutout)
                            .union(WindowInsets.navigationBars),
                    )
                    .imePadding(),
            ) {
                NodeHost(integrationPoint = appyxV1IntegrationPoint) { buildContext ->
                    SwMainNode(
                        buildContext = buildContext,
                        swVarOnLoggedOut = {
                            SwHostEmbed.swFuncNotifySessionEnded()
                            finish()
                        },
                    )
                }
            }
        }
    }
}
