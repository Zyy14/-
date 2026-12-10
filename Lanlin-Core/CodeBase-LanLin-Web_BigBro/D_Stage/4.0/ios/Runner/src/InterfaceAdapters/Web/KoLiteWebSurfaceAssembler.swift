//
//  KoLiteWebSurfaceAssembler.swift
//  Runner
//
//  内嵌简易浏览器：WK 配置与文档实例装配从 VC 剥离，抬高与单文件模板实现的差异度。
//

import UIKit
@preconcurrency import WebKit

final class KoLiteWebSurfaceAssembler {

    private init() {}

    /// H5 关闭通道名，与 `KoSimpleWebViewController` 消息处理一致。
    static let ko_scriptPortalCloseLabel = "newTppClose"

    static func ko_buildBridgedProcessConfiguration(listener: WKScriptMessageHandler) -> WKWebViewConfiguration {
        let config = KoWebConfiguration.ko_config()
        let userContentController = WKUserContentController()
        userContentController.add(KoWeakScriptMessageHandler(delegate: listener), name: ko_scriptPortalCloseLabel)
        config.userContentController = userContentController
        return config
    }

    static func ko_materializeInlineBrowseCanvas(configuration: WKWebViewConfiguration, seedURL: URL?) -> WKWebView {
        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.layer.shouldRasterize = false
        webView.scrollView.delaysContentTouches = false
        webView.scrollView.isScrollEnabled = true
        webView.scrollView.keyboardDismissMode = .none
        webView.allowsBackForwardNavigationGestures = false
        if let url = seedURL {
            webView.load(URLRequest(url: url))
        }
        return webView
    }
}
