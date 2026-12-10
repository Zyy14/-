package com.bestie.host

import android.os.Bundle
import androidx.activity.ComponentActivity

class SwHostActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        SwHostEmbed.swFuncApplyBars(this)
        super.onCreate(savedInstanceState)
        SwHostEmbed.Show(this, hostMode = true)
    }
}
