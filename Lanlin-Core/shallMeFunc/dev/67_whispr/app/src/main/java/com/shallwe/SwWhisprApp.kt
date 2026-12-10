package com.shallwe

import android.app.Application
import com.whispr.api.SwHost

class SwWhisprApp : Application() {
    override fun onCreate() {
        super.onCreate()
        SwHost.Init(this)
    }
}
