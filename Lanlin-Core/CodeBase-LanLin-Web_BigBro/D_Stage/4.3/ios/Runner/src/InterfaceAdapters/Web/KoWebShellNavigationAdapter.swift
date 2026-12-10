//
//  KoWebShellNavigationAdapter.swift
//  Runner
//
//  WebKit 导航/UIDelegate 从 `KoWebViewController` 拆出，减轻 VC 体积。
//

import UIKit
@preconcurrency import WebKit

final class KoWebShellNavigationAdapter: NSObject, WKNavigationDelegate, WKUIDelegate {

    weak var ko_shellOwner: KoWebViewController?

    /// 声明式加载完成步骤描述符，按序驱动各副作用
    private typealias KoLoadStep = (KoWebViewController) -> Void

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        ko_applyLoadFinishedSteps()
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(.allow)
    }

    @available(iOS 15.0, *)
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.grant)
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        guard let owner = ko_shellOwner else { return }
        ko_teardownWebViewDelegates(owner.ko_webView)
        owner.ko_rootNavigate.ko_switchToWebView(bindMap: nil)
    }

    /// 声明式步骤列表驱动加载完成后的多步副作用
    private func ko_applyLoadFinishedSteps() {
        guard let owner = ko_shellOwner else { return }
        let steps: [KoLoadStep] = [
            { $0.ko_progressView?.ko_setProgress(progress: 0.95) },
            { $0.ko_viewModel.ko_didFinishLoad = true },
            { $0.ko_viewModel.ko_deliverAfConversionIfNeeded() }
        ]
        steps.forEach { $0(owner) }
    }

    /// 门面方法：解除 webView 的导航与 UI 代理绑定
    private func ko_teardownWebViewDelegates(_ webView: WKWebView) {
        webView.navigationDelegate = nil
        webView.uiDelegate = nil
    }
}
