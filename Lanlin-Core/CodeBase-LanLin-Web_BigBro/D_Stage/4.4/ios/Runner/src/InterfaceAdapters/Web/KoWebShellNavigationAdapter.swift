//
//  KoWebShellNavigationAdapter.swift
//  Runner
//
//  WebKit 导航/UIDelegate 从 `KoWebViewController` 拆出，减轻 VC 体积。
//

import UIKit
@preconcurrency import WebKit

// MARK: - 加载完成事件协议（C2-桥接协议抽象 / D2-依赖关系重组）
private protocol KoLoadCompletionBridge {
    func ko_applyLoadFinished(to owner: KoWebViewController)
}

private struct KoProgressStage: KoLoadCompletionBridge {
    let progress: Double
    func ko_applyLoadFinished(to owner: KoWebViewController) {
        owner.ko_progressView?.ko_setProgress(progress: progress)
    }
}

private struct KoViewModelStage: KoLoadCompletionBridge {
    func ko_applyLoadFinished(to owner: KoWebViewController) {
        owner.ko_viewModel.ko_didFinishLoad = true
        owner.ko_viewModel.ko_deliverAfConversionIfNeeded()
    }
}

final class KoWebShellNavigationAdapter: NSObject, WKNavigationDelegate, WKUIDelegate {

    weak var ko_shellOwner: KoWebViewController?

    /// 加载完成阶段责任链（C2-桥接模式，A3-树形职责分层替代线性执行）
    private lazy var ko_loadStages: [KoLoadCompletionBridge] = [
        KoProgressStage(progress: 0.95),
        KoViewModelStage()
    ]

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        
        ko_shellOwner.map { owner in
            ko_loadStages.forEach { $0.ko_applyLoadFinished(to: owner) }
        }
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
        
        // D2-事件驱动：将崩溃恢复拆为解绑与重建两个独立职责，通过 owner 传递上下文
        guard let owner = ko_shellOwner else { return }
        ko_detachDelegates(from: owner)
        owner.ko_rootNavigate.ko_switchToWebView(bindMap: nil)
    }

    /// D3-层次解耦：解绑 delegate 作为独立职责层
    private func ko_detachDelegates(from owner: KoWebViewController) {
        [owner.ko_webView].forEach {
            $0.navigationDelegate = nil
            $0.uiDelegate = nil
        }
    }
}
