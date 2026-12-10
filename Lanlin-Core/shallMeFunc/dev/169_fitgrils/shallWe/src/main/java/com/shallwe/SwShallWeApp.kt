package com.shallwe

import android.app.Application
import com.shallwe.host.SwHostEmbed

class SwShallWeApp : Application() {
    override fun onCreate() {
        super.onCreate()
        SwHostEmbed.swFuncInit(this)
    }
}
