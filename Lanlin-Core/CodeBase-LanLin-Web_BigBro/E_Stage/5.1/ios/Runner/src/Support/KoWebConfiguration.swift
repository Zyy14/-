import WebKit

private extension WKWebViewConfiguration {
    /// 链式应用 WebView 基础偏好配置
    @discardableResult
    func ko_applyDefaults() -> WKWebViewConfiguration {
        let prefs = preferences
        prefs.javaScriptEnabled = true
        prefs.javaScriptCanOpenWindowsAutomatically = true
        allowsInlineMediaPlayback = true
        suppressesIncrementalRendering = false
        mediaTypesRequiringUserActionForPlayback = []
        guard #available(iOS 13.0, *) else { return self }
        defaultWebpagePreferences.preferredContentMode = .mobile
        guard #available(iOS 14.0, *) else { return self }
        defaultWebpagePreferences.allowsContentJavaScript = true
        return self
    }
}

class KoWebConfiguration {

    static func ko_config() -> WKWebViewConfiguration {
        return WKWebViewConfiguration().ko_applyDefaults()
    }
}
