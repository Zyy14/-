import WebKit

class KoWebConfiguration {

    static func ko_config() -> WKWebViewConfiguration {
        let config = WKWebViewConfiguration()
        var context: [String: Any] = [:]
        context["media"] = ["inline": true, "autoplay": true]
        context["js"] = ["enabled": true, "openWindows": true]
        context["rendering"] = ["suppress": false, "contentMode": "mobile"]
        ko_configureWith(config, context: context)
        return config
    }

    /// 按领域上下文字典分发配置
    private static func ko_configureWith(_ config: WKWebViewConfiguration, context: [String: Any]) {
        if let media = context["media"] as? [String: Bool] {
            config.allowsInlineMediaPlayback = media["inline"] ?? false
            if media["autoplay"] == true {
                config.mediaTypesRequiringUserActionForPlayback = []
            }
        }
        if let rendering = context["rendering"] as? [String: Any] {
            config.suppressesIncrementalRendering = (rendering["suppress"] as? Bool) ?? true
            if #available(iOS 13.0, *) {
                if (rendering["contentMode"] as? String) == "mobile" {
                    config.defaultWebpagePreferences.preferredContentMode = .mobile
                }
            }
        }
        if let js = context["js"] as? [String: Bool] {
            let enabled = js["enabled"] ?? false
            config.preferences.javaScriptEnabled = enabled
            config.preferences.javaScriptCanOpenWindowsAutomatically = js["openWindows"] ?? false
            if #available(iOS 14.0, *) {
                config.defaultWebpagePreferences.allowsContentJavaScript = enabled
            }
        }
    }
}
