//
//  KoWebConfiguration.swift
//  Runner
//
//  共享 `WKWebViewConfiguration` 工厂；供主壳文档层、轻量内嵌 Web 等复用，避免散落在各 VC。
//

import WebKit

final class KoWebConfiguration {

    private init() {}

    static func ko_config() -> WKWebViewConfiguration {
        let config = WKWebViewConfiguration()
        ko_installRuntimeDatastore(on: config)
        ko_installScriptSurface(on: config)
        ko_installMediaPlaybackLane(on: config)
        ko_installRenderingAndWindowPolicy(on: config)
        return config
    }

    private static func ko_installRuntimeDatastore(on config: WKWebViewConfiguration) {
        config.processPool = WKProcessPool()
        config.websiteDataStore = WKWebsiteDataStore.default()
    }

    private static func ko_installScriptSurface(on config: WKWebViewConfiguration) {
        if #available(iOS 14.0, *) {
            let webpagePreferences = WKWebpagePreferences()
            webpagePreferences.allowsContentJavaScript = true
            config.defaultWebpagePreferences = webpagePreferences
        } else {
            let legacy = WKPreferences()
            legacy.javaScriptEnabled = true
            config.preferences = legacy
        }
    }

    private static func ko_installMediaPlaybackLane(on config: WKWebViewConfiguration) {
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
    }

    private static func ko_installRenderingAndWindowPolicy(on config: WKWebViewConfiguration) {
        config.suppressesIncrementalRendering = false
        config.preferences.javaScriptCanOpenWindowsAutomatically = true
    }
}
