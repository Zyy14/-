package com.whispr.host

import android.graphics.Color
import android.os.Bundle
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import com.bumble.appyx.core.integrationpoint.NodeActivity
import com.whispr.ui.shell.ShellHost

class SwHostActivity : NodeActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
        )
        super.onCreate(savedInstanceState)
        setContent {
            ShellHost(appyxV1IntegrationPoint, hostMode = true) {
                SwHostEmbed.swFuncNotifySessionEnded()
                finish()
            }
        }
    }
}
