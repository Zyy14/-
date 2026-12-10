package com.bestie.host

import android.app.Application
import android.content.Context
import android.graphics.Color
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge

/**
 * Host hook after this library clears its session on log out or account deletion.
 * [HostActivity] finishes itself after this runs. The host should open its own login.
 */
interface SwHostEngine {
    var onSessionEnded: (() -> Unit)?
    fun swFuncInit(application: Application, options: SwHostOptions?)
    fun swFuncStart(
        context: Context,
        token: String,
        imToken: String?,
        userId: Long,
        nickname: String,
        headPic: String,
    )
    fun swFuncShow(activity: ComponentActivity, hostMode: Boolean)
    fun swFuncIsReady(): Boolean
    fun swFuncIsAttached(): Boolean
}

object SwHostEmbed {
    @Volatile
    var onSessionEnded: (() -> Unit)? = null
        set(value) {
            field = value
            engine?.onSessionEnded = value
        }

    private var engine: SwHostEngine? = null

    fun swFuncInstall(engine: SwHostEngine) {
        this.engine = engine
        engine.onSessionEnded = onSessionEnded
    }

    fun swFuncIsReady(): Boolean = engine?.swFuncIsReady() == true

    fun swFuncIsAttached(): Boolean = engine?.swFuncIsAttached() == true

    fun swFuncApplyBars(activity: ComponentActivity) {
        activity.enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(Color.parseColor("#1A1A1A")),
            navigationBarStyle = SystemBarStyle.dark(Color.parseColor("#242424")),
        )
    }

    fun Init(application: Application, options: SwHostOptions? = null) {
        swFuncEngine().swFuncInit(application, options)
    }

    fun Start(
        context: Context,
        token: String,
        imToken: String?,
        userId: Long,
        nickname: String,
        headPic: String = "",
    ) {
        swFuncEngine().swFuncStart(context, token, imToken, userId, nickname, headPic)
    }

    fun Show(activity: ComponentActivity, hostMode: Boolean = false) {
        swFuncEngine().swFuncShow(activity, hostMode)
    }

    private fun swFuncEngine(): SwHostEngine = engine ?: error("Bestie is not installed")
}
