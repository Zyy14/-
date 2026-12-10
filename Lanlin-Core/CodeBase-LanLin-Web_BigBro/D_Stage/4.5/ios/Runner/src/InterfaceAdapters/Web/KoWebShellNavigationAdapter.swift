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

    /// 页面加载完成后按序执行的操作列表
    private var ko_loadCompletionHandlers: [(KoWebViewController) -> Void] = []

    /// 进程终止时的恢复处理器，初始化时通过 ko_bindRecoveryHandler 注册
    private var ko_recoveryHandler: ((KoWebViewController) -> Void)?

    override init() {
        super.init()
        ko_bindRecoveryHandler()
        ko_registerLoadCompletionHandlers()
    }

    /// 预绑定进程崩溃恢复逻辑（D2：依赖关系重组，将内联操作提前注册为处理器）
    private func ko_bindRecoveryHandler() {
        ko_recoveryHandler = { owner in
            owner.ko_webView.navigationDelegate = nil
            owner.ko_webView.uiDelegate = nil
            owner.ko_rootNavigate.ko_switchToWebView(bindMap: nil)
        }
    }

    /// 注册加载完成后的有序操作集合（E3：用 handler 注册表替代内联命令式调用）
    private func ko_registerLoadCompletionHandlers() {
        ko_loadCompletionHandlers = [
            { owner in owner.ko_progressView?.ko_setProgress(progress: 0.95) },
            { owner in owner.ko_viewModel.ko_didFinishLoad = true },
            { owner in owner.ko_viewModel.ko_deliverAfConversionIfNeeded() },
        ]
    }

    /// 将注册的 handler 列表应用到 owner 上
    private func ko_applyLoadCompletion(to owner: KoWebViewController) {
        ko_loadCompletionHandlers.forEach { $0(owner) }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        ko_shellOwner.map { ko_applyLoadCompletion(to: $0) }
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
        ko_recoveryHandler?(owner)
    }
}
