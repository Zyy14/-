package com.whispr.host

import android.app.Activity
import android.app.Application
import android.content.Context
import android.content.Intent
import com.whispr.api.SwHostBridge
import com.whispr.api.SwHostOptions
import com.whispr.data.runtime.SwAppRuntime

object SwHostEmbed : SwHostBridge {
    @Volatile
    var swVarOnSessionEnded: (() -> Unit)? = null

    @Volatile
    private var swVarReady: Boolean = false

    fun swFuncIsReady(): Boolean = swVarReady

    override fun Init(application: Application, options: SwHostOptions?) {
        if (swVarReady) return
        SwHostConfig.swFuncApply(options)
        SwAppRuntime.install(application)
        swVarReady = true
    }

    override fun Start(
        context: Context,
        token: String,
        imToken: String?,
        userId: Long,
        nickname: String,
        headPic: String,
    ) {
        check(swVarReady) { "Host is not initialized" }
        require(token.isNotBlank()) { "token is blank" }
        SwAppRuntime.session.swFuncSave(token, imToken.orEmpty(), userId, nickname, headPic)
        if (SwHostConfig.swVarSyncImWhenHostConnected) {
            SwAppRuntime.im.swFuncListenFromHost()
        } else {
            SwAppRuntime.im.swFuncConnectLater()
        }
        val intent = Intent(context, SwHostActivity::class.java)
        if (context !is Activity) intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
    }

    fun swFuncNotifySessionEnded() {
        swVarOnSessionEnded?.invoke()
    }
}
