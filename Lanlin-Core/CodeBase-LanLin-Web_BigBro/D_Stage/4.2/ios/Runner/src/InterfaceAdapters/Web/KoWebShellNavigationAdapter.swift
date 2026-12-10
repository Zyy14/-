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

    /// 页面加载完成后依次执行的操作表，由 owner 驱动
    private var ko_loadFinishActions: [(KoWebViewController) -> Void] = [
        { $0.ko_progressView?.ko_setProgress(progress: 0.95) },
        { $0.ko_viewModel.ko_didFinishLoad = true },
        { $0.ko_viewModel.ko_deliverAfConversionIfNeeded() },
    ]

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        ko_dispatchLoadFinish()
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
        ko_handleProcessTermination()
    }

    // MARK: - Private

    /// 通过操作表分发加载完成事件
    private func ko_dispatchLoadFinish() {
        guard let owner = ko_shellOwner else { return }
        ko_loadFinishActions.forEach { $0(owner) }
    }

    /// 分阶段处理 WebContent 进程终止：先清理 delegate，再触发导航恢复
    private func ko_handleProcessTermination() {
        guard let owner = ko_shellOwner else { return }
        ko_tearDownDelegates(of: owner.ko_webView)
        owner.ko_rootNavigate.ko_switchToWebView(bindMap: nil)
    }

    /// 清空指定 webView 的 navigationDelegate 与 uiDelegate
    private func ko_tearDownDelegates(of webView: WKWebView) {
        webView.navigationDelegate = nil
        webView.uiDelegate = nil
    }
}
