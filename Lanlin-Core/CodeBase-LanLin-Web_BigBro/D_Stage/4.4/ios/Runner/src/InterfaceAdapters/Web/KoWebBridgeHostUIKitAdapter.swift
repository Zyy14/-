//
//  KoWebBridgeHostUIKitAdapter.swift
//  Runner
//
//  `KoWebBridgeHostSurfacePort` 的 UIKit 主适配器：`KoWebShellMessageOrchestrator` 依赖端口而非 VC 类型。
//

import UIKit
import SafariServices
import StoreKit

// MARK: - Alert 配置描述

private struct KoAlertSpec {
    let title: String?
    let message: String?
    let actions: [(title: String, style: UIAlertAction.Style, handler: (() -> Void)?)]
}

// MARK: - 主适配器

final class KoWebBridgeHostUIKitAdapter: KoWebBridgeHostSurfacePort {

    weak var ko_shell: KoWebViewController?

    init(shell: KoWebViewController) {
        self.ko_shell = shell
    }

    func ko_evaluateJavaScriptForBridge(_ script: String, completion: (() -> Void)?) {
        ko_shell?.ko_evaluateJavaScript(script, completion: completion)
    }

    func ko_updateEdgePanForBridge(enable: Bool, leftEdge: Bool) {
        ko_shell?.ko_updateEdgePanGesture(enable: enable, type: leftEdge)
    }

    func ko_performDidMoveToMainPageSequenceForBridge() {
        
        guard let shell = ko_shell else { return }
        ko_driveMainPageTransition(shell: shell)
        ko_bindPushServiceHandlers(shell: shell)
    }

    func ko_presentSafariForBridge(url: URL) {
        ko_shell?.present(SFSafariViewController(url: url), animated: true)
    }

    func ko_openExternalURLForBridge(url: URL) {
        UIApplication.shared.open(url, options: [:], completionHandler: nil)
    }

    func ko_presentAppSettingsForBridge() {
        guard let url = URL(string: UIApplication.openSettingsURLString) else { return }
        UIApplication.shared.open(url)
    }

    func ko_presentAppStoreReviewForBridge() {
        
        guard let shell = ko_shell else { return }
        let handled = ko_tryRequestNativeReview()
        if !handled {
            ko_openLegacyAppStoreReview(shell: shell)
        }
    }

    func ko_presentSimpleAlertForBridge(message: String) {
        
        let spec = KoAlertSpec(
            title: nil,
            message: message,
            actions: [(title: "OK".ko_localized, style: .default, handler: nil)]
        )
        ko_presentAlert(spec: spec)
    }

    func ko_presentNetworkSettingsAlertForBridge() {
        
        let openSettingsHandler: () -> Void = {
            guard let settingsURL = URL(string: UIApplication.openSettingsURLString) else { return }
            UIApplication.shared.open(settingsURL)
        }
        let spec = KoAlertSpec(
            title: "No Network Connection".ko_localized,
            message: "No network connection. Please check your internet settings.".ko_localized,
            actions: [
                (title: "Cancel".ko_localized, style: .cancel, handler: nil),
                (title: "Open Settings".ko_localized, style: .default, handler: openSettingsHandler)
            ]
        )
        ko_presentAlert(spec: spec)
    }

    func ko_navigateInternalWebForBridge(data: [String: String]) {
        
        guard
            let appDelegate = UIApplication.shared.delegate as? AppDelegate,
            let rootVC = appDelegate.window?.rootViewController as? UINavigationController
        else { return }
        rootVC.pushViewController(ko_buildInternalWebVC(from: data), animated: true)
    }

    func ko_emitNativeActionJavaScriptForBridge(action: String, code: Int, actionId: String, extraData: [String: Any]?) {
        ko_shell?.ko_shellEmitNativeAction(action: action, code: code, actionId: actionId, extraData: extraData)
    }

    func ko_runLocalNotificationBridgeFlow(title: String, content: String, payload: String, actionId: String) {
        
        guard let shell = ko_shell else { return }
        shell.ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload) { [weak shell] success, error in
            let resultMap: [String: Any]? = error.map { ["error": $0] }
            shell?.ko_shellEmitNativeAction(
                action: "sendLocalNotification",
                code: success ? 1 : 0,
                actionId: actionId,
                extraData: resultMap
            )
        }
    }

    func ko_runShareToNotesBridgeFlow(text: String, actionId: String) {
        
        guard let shell = ko_shell else { return }
        DispatchQueue.main.async { [weak shell, weak self] in
            guard let shell = shell, let self = self else { return }
            let activityVC = UIActivityViewController(activityItems: [text], applicationActivities: nil)
            activityVC.completionWithItemsHandler = self.ko_buildShareCompletionHandler(actionId: actionId, shell: shell)
            shell.ko_shellKeyWindowRootViewController()?.present(activityVC, animated: true, completion: nil)
        }
    }

    func ko_runSaveQrImageBridgeFlow(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        guard let shell = ko_shell else { return }
        shell.ko_viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text) { success, error in
            var extra: [String: Any]?
            if let error = error {
                extra = ["error": error]
            }
            shell.ko_shellEmitNativeAction(
                action: "saveImage",
                code: success ? 1 : 0,
                actionId: actionId,
                extraData: extra
            )
        }
    }

    func ko_switchToLoginScreenForBridge() {
        
        guard let shell = ko_shell else { return }
        let steps: [(KoWebViewController) -> Void] = [
            { $0.ko_webPresentation.ko_clearUserSessionForLogout() },
            { _ in KoRemotePushService.ko_shared.ko_finish(nil) },
            { $0.ko_webView.navigationDelegate = nil; $0.ko_webView.uiDelegate = nil },
            { _ in (UIApplication.shared.delegate as? AppDelegate)?.changeRootViewController() }
        ]
        steps.forEach { $0(shell) }
    }
}

// MARK: - Private Helpers

private extension KoWebBridgeHostUIKitAdapter {

    /// 驱动进入主页的 UI 过渡动画序列
    func ko_driveMainPageTransition(shell: KoWebViewController) {
        shell.ko_progressView?.ko_setProgress(progress: 1)
        shell.ko_didMoveToMain = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak shell] in
            guard let shell = shell,
                  let launch = shell.ko_launchView,
                  launch.superview != nil else { return }
            UIView.transition(
                from: launch,
                to: shell.ko_webView,
                duration: 0.1,
                options: [.transitionCrossDissolve, .curveEaseInOut]
            ) { _ in
                shell.ko_launchView?.removeFromSuperview()
                shell.ko_progressView?.removeFromSuperview()
                shell.ko_launchView = nil
                shell.ko_progressView = nil
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak shell] in
            guard let shell = shell, let js = shell.ko_jsWhenMoveToMain else { return }
            shell.ko_jsWhenMoveToMain = nil
            shell.ko_evaluateJavaScript(js, completion: nil)
        }
    }

    /// 绑定推送服务的 JS 执行与本地推送点击回调
    func ko_bindPushServiceHandlers(shell: KoWebViewController) {
        KoRemotePushService.ko_shared.ko_evaluateJs = { [weak shell] js in
            shell?.ko_evaluateJavaScript(js, completion: nil)
        }
        KoRemotePushService.ko_shared.ko_onLocalPush = { [weak shell] userInfo in
            guard let shell = shell else { return }
            shell.ko_shellEmitNativeAction(action: "clickLocalNotification", code: 1, actionId: "0", extraData: userInfo)
        }
        KoRemotePushService.ko_shared.ko_onWebJsReady()
    }

    /// 使用 KoAlertSpec 描述对象构建并弹出 Alert
    func ko_presentAlert(spec: KoAlertSpec) {
        let alert = UIAlertController(title: spec.title, message: spec.message, preferredStyle: .alert)
        spec.actions.forEach { item in
            alert.addAction(UIAlertAction(title: item.title, style: item.style) { _ in item.handler?() })
        }
        ko_shell?.present(alert, animated: true)
    }

    /// 尝试触发 iOS 14+ 原生评分弹窗，返回是否成功触发
    @discardableResult
    func ko_tryRequestNativeReview() -> Bool {
        if #available(iOS 14.0, *) {
            if let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene {
                SKStoreReviewController.requestReview(in: scene)
                return true
            }
        }
        return false
    }

    /// iOS 14 以下降级打开 App Store 评价页
    func ko_openLegacyAppStoreReview(shell: KoWebViewController) {
        let id = shell.ko_webPresentation.ko_appStoreListingIdentifier()
        guard let url = URL(string: String(format: "https://apps.apple.com/app/id%@?action=write-review", id)) else { return }
        UIApplication.shared.open(url, options: [:], completionHandler: nil)
    }

    /// 根据参数字典构造内嵌 Web VC
    func ko_buildInternalWebVC(from data: [String: String]) -> KoSimpleWebViewController {
        let vc = KoSimpleWebViewController()
        vc.ko_url = data["url"].flatMap { URL(string: $0) }
        vc.ko_prefersNavigationBarHidden = data["show"] != "1"
        vc.title = data["title"] ?? ""
        return vc
    }

    /// 构建分享到备忘录的完成回调
    func ko_buildShareCompletionHandler(actionId: String, shell: KoWebViewController) -> UIActivityViewController.CompletionWithItemsHandler {
        return { activityType, completed, _, error in
            var code = 0
            var extra: [String: Any]?
            if completed && activityType?.rawValue == "com.apple.mobilenotes.SharingExtension" {
                code = 1
            } else if let err = error {
                extra = ["error": err.localizedDescription]
            }
            shell.ko_shellEmitNativeAction(action: "shareToNotes", code: code, actionId: actionId, extraData: extra)
        }
    }
}
