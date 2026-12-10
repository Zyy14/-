package com.shallwe

import android.app.Application
import com.bestie.host.SwHostEmbed

class SwBestieApp : Application() {
    override fun onCreate() {
        super.onCreate()
        SwHostEmbed.Init(this)
    }
}
