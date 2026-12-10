package com.whispr.ui.web

import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.viewinterop.AndroidView
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.SubpageHeader

@Composable
fun WebContent(title: String, url: String, onBack: () -> Unit) {
    ScreenBackground {
        Column(Modifier.fillMaxSize()) {
            SubpageHeader(title, onBack)
            AndroidView(
                modifier = Modifier.fillMaxSize(),
                factory = { context ->
                    WebView(context).apply {
                        webViewClient = WebViewClient()
                        if (url.isNotBlank()) loadUrl(url)
                    }
                },
                update = { view -> if (url.isNotBlank() && view.url != url) view.loadUrl(url) },
            )
        }
    }
}
