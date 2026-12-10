import WebKit

class KoWebConfiguration {

    static func ko_config() -> WKWebViewConfiguration {
        let config = WKWebViewConfiguration()
        ko_applyBaseSettings(config)
        ko_applyVersionedSettings(config)
        return config
    }

    /// 应用基础媒体与渲染配置
    private static func ko_applyBaseSettings(_ config: WKWebViewConfiguration) {
        let steps: [(WKWebViewConfiguration) -> Void] = [
            { $0.allowsInlineMediaPlayback = true },
            { $0.mediaTypesRequiringUserActionForPlayback = [] },
            { $0.suppressesIncrementalRendering = false },
            { $0.preferences.javaScriptEnabled = true },
            { $0.preferences.javaScriptCanOpenWindowsAutomatically = true },
        ]
        steps.forEach { $0(config) }
    }

    /// 按 iOS 版本应用差异化的网页偏好配置
    private static func ko_applyVersionedSettings(_ config: WKWebViewConfiguration) {
        if #available(iOS 13.0, *) {
            config.defaultWebpagePreferences.preferredContentMode = .mobile
        }
        if #available(iOS 14.0, *) {
            config.defaultWebpagePreferences.allowsContentJavaScript = true
        }
    }
}
