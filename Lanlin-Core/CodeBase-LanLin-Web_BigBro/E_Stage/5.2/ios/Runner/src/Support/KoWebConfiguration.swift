import WebKit

class KoWebConfiguration {

    static func ko_config() -> WKWebViewConfiguration {
        let config = WKWebViewConfiguration()
        config.mediaTypesRequiringUserActionForPlayback = []
        config.suppressesIncrementalRendering = false
        config.allowsInlineMediaPlayback = true
        config.preferences.javaScriptCanOpenWindowsAutomatically = true
        config.preferences.javaScriptEnabled = true
        guard #available(iOS 13.0, *) else { return config }
        config.defaultWebpagePreferences.preferredContentMode = .mobile
        guard #available(iOS 14.0, *) else { return config }
        config.defaultWebpagePreferences.allowsContentJavaScript = true
        return config
    }
}
