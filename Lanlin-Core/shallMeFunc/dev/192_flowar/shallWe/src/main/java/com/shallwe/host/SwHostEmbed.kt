package com.shallwe.host

import android.app.Activity
import android.app.Application
import android.content.Context
import android.content.Intent
import com.shallwe.data.db.SwSessionStore
import com.shallwe.data.im.SwImClient
import com.shallwe.di.swVarAppModule
import org.koin.android.ext.koin.androidContext
import org.koin.core.context.GlobalContext
import org.koin.core.context.loadKoinModules
import org.koin.core.context.startKoin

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
        if (GlobalContext.getOrNull() == null) {
            startKoin {
                androidContext(app)
                modules(swVarAppModule)
            }
        } else {
            loadKoinModules(swVarAppModule)
        }
        val im = GlobalContext.get().get<SwImClient>()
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
        val session = GlobalContext.get().get<SwSessionStore>()
        session.swFuncSave(token, imToken.orEmpty(), userId, nickname, headPic)
        val im = GlobalContext.get().get<SwImClient>()
        if (SwHostConfig.swVarSyncImWhenHostConnected) im.swFuncListenFromHost() else im.swFuncConnectLater()
        val intent = Intent(context, SwHostActivity::class.java)
        if (context !is Activity) intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
    }

    fun swFuncNotifySessionEnded() {
        swVarOnSessionEnded?.invoke()
    }
}
