package com.shallwe.host

import android.app.Activity
import android.app.Application
import android.content.Context
import android.content.Intent
import com.shallwe.di.SwInject

object SwHostEmbed {
    /**
     * Host hook after ShallWe clears its session on log out or account deletion.
     * [SwHostActivity] finishes itself after this runs. The host should open its own login.
     */
    @Volatile
    var swVarOnSessionEnded: (() -> Unit)? = null

    @Volatile
    private var swVarReady: Boolean = false

    fun swFuncIsReady(): Boolean = swVarReady

    fun swFuncIsAttached(): Boolean = SwHostConfig.swVarAttached

    @Synchronized
    fun swFuncInit(app: Application, options: SwHostOptions? = null) {
        if (swVarReady) return
        SwHostConfig.swFuncApply(options)
        SwInject.install(app)
        val im = SwInject.graph.imClient
        im.swFuncInit()
        if (!SwHostConfig.swVarSyncImWhenHostConnected) im.swFuncConnectLater()
        swVarReady = true
    }

    /**
     * Saves the host session and opens ShallWe. [token] is the business session id.
     * Call [swFuncInit] first.
     */
    fun swFuncStart(
        context: Context,
        token: String,
        imToken: String?,
        userId: Long,
        nickname: String,
        headPic: String = "",
    ) {
        check(swVarReady) { "SwHostEmbed is not initialized" }
        require(token.isNotBlank()) { "token is blank" }
        val session = SwInject.graph.sessionStore
        session.swFuncSave(token, imToken.orEmpty(), userId, nickname, headPic)
        val im = SwInject.graph.imClient
        if (SwHostConfig.swVarSyncImWhenHostConnected) im.swFuncListenFromHost() else im.swFuncConnectLater()
        val intent = Intent(context, SwHostActivity::class.java)
        if (context !is Activity) intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
    }

    fun swFuncNotifySessionEnded() {
        swVarOnSessionEnded?.invoke()
    }
}
