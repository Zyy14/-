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

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard let owner = ko_shellOwner else { return }
        owner.ko_progressView?.ko_setProgress(progress: 0.95)
        owner.ko_viewModel.ko_didFinishLoad = true
        owner.ko_viewModel.ko_deliverAfConversionIfNeeded()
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
        owner.ko_webView.navigationDelegate = nil
        owner.ko_webView.uiDelegate = nil
        owner.ko_rootNavigate.ko_switchToWebView(bindMap: nil)
    }
}
