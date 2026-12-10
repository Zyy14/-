//
//  KoWebShellNavigationAdapter.swift
//  Runner
//
//  WebKit 导航/UIDelegate 从 `KoWebViewController` 拆出，减轻 VC 体积。
//

import UIKit
@preconcurrency import WebKit

/// 页面加载完成后的状态上下文，聚合需要批量处理的 owner 操作
private struct KoLoadFinishContext {
    let progressView: KoProgressView?
    let viewModel: KoWebViewModel

    func ko_applyFinishState() {
        progressView?.ko_setProgress(progress: 0.95)
        viewModel.ko_didFinishLoad = true
        viewModel.ko_deliverAfConversionIfNeeded()
    }
}

final class KoWebShellNavigationAdapter: NSObject, WKNavigationDelegate, WKUIDelegate {

    weak var ko_shellOwner: KoWebViewController?

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        /* 原实现保留：
        guard let owner = ko_shellOwner else { return }
        owner.ko_progressView?.ko_setProgress(progress: 0.95)
        owner.ko_viewModel.ko_didFinishLoad = true
        owner.ko_viewModel.ko_deliverAfConversionIfNeeded()
        */
        ko_shellOwner.map { KoLoadFinishContext(progressView: $0.ko_progressView, viewModel: $0.ko_viewModel) }?.ko_applyFinishState()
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
        /* 原实现保留：
        guard let owner = ko_shellOwner else { return }
        owner.ko_webView.navigationDelegate = nil
        owner.ko_webView.uiDelegate = nil
        owner.ko_rootNavigate.ko_switchToWebView(bindMap: nil)
        */
        guard let owner = ko_shellOwner else { return }
        ko_detachDelegates(from: owner)
        owner.ko_rootNavigate.ko_switchToWebView(bindMap: nil)
    }

    /// 清除 webView 的代理引用，防止进程崩溃后出现野指针
    private func ko_detachDelegates(from owner: KoWebViewController) {
        [owner.ko_webView].forEach {
            $0.navigationDelegate = nil
            $0.uiDelegate = nil
        }
    }
}
