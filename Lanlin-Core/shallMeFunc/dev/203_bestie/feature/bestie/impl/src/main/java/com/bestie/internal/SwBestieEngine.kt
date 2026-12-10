package com.bestie.internal

import android.app.Activity
import android.app.Application
import android.content.Context
import android.content.Intent
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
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
import com.bestie.host.SwHostConfig
import com.bestie.host.SwHostEngine
import com.bestie.host.SwHostOptions
import com.bestie.ui.shell.SwShellNode
import com.bestie.ui.token.SwTokens
import com.bumble.appyx.core.integration.NodeHost
import com.bumble.appyx.core.integrationpoint.ActivityIntegrationPoint

class SwBestieEngine : SwHostEngine {
    override var onSessionEnded: (() -> Unit)? = null
    private var ready = false

    override fun swFuncIsReady(): Boolean = ready

    override fun swFuncIsAttached(): Boolean = SwHostConfig.swVarAttached

    override fun swFuncInit(application: Application, options: SwHostOptions?) {
        if (ready) return
        SwHostConfig.swFuncApply(options)
        SwRuntime.swFuncInstall(application)
        val im = SwRuntime.swFuncGet().im
        im.swFuncInit()
        if (!SwHostConfig.swVarSyncImWhenHostConnected) im.swFuncConnectLater()
        ready = true
    }

    override fun swFuncStart(
        context: Context,
        token: String,
        imToken: String?,
        userId: Long,
        nickname: String,
        headPic: String,
    ) {
        check(ready) { "Bestie is not initialized" }
        require(token.isNotBlank()) { "token is blank" }
        SwRuntime.swFuncGet().session.swFuncSave(token, imToken.orEmpty(), userId, nickname, headPic)
        val im = SwRuntime.swFuncGet().im
        if (SwHostConfig.swVarSyncImWhenHostConnected) im.swFuncListenFromHost() else im.swFuncConnectLater()
        val intent = Intent(context, com.bestie.host.SwHostActivity::class.java)
        if (context !is Activity) intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
    }

    override fun swFuncShow(activity: ComponentActivity, hostMode: Boolean) {
        val point = ActivityIntegrationPoint(activity, null)
        activity.setContent {
            Box(
                Modifier
                    .fillMaxSize()
                    .background(SwTokens.beige)
                    .windowInsetsPadding(
                        WindowInsets.statusBars
                            .union(WindowInsets.displayCutout)
                            .union(WindowInsets.navigationBars),
                    )
                    .imePadding(),
            ) {
                NodeHost(integrationPoint = point) { buildContext ->
                    SwShellNode(
                        buildContext = buildContext,
                        hostMode = hostMode,
                        onHostEnded = {
                            onSessionEnded?.invoke()
                            activity.finish()
                        },
                    )
                }
            }
        }
    }
}
