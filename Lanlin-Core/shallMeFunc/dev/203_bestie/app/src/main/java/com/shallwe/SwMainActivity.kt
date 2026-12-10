package com.shallwe

import android.os.Bundle
import androidx.activity.ComponentActivity
import com.bestie.host.SwHostEmbed

class SwMainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        SwHostEmbed.swFuncApplyBars(this)
        super.onCreate(savedInstanceState)
        SwHostEmbed.Show(this, hostMode = false)
    }
}
