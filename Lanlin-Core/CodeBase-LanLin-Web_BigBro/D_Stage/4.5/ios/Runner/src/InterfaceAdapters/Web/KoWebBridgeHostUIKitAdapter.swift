//
//  KoWebBridgeHostUIKitAdapter.swift
//  Runner
//
//  `KoWebBridgeHostSurfacePort` 的 UIKit 主适配器：`KoWebShellMessageOrchestrator` 依赖端口而非 VC 类型。
//

import UIKit
import SafariServices
import StoreKit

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
        ko_withShell { shell in
            shell.ko_progressView?.ko_setProgress(progress: 1)
            self.ko_scheduleLaunchTransition(shell: shell)
            shell.ko_didMoveToMain = true
            self.ko_schedulePendingJsExecution(shell: shell)
            self.ko_bindPushServiceHandlers(shell: shell)
        }
    }

    func ko_presentSafariForBridge(url: URL) {
        ko_shell?.present(SFSafariViewController(url: url), animated: true)
    }

    func ko_openExternalURLForBridge(url: URL) {
        UIApplication.shared.open(url, options: [:], completionHandler: nil)
    }

    func ko_presentAppSettingsForBridge() {
        [UIApplication.openSettingsURLString]
            .compactMap { URL(string: $0) }
            .first
            .map { UIApplication.shared.open($0) }
    }

    func ko_presentAppStoreReviewForBridge() {
        ko_withShell { shell in
            if #available(iOS 14.0, *) {
                (UIApplication.shared.connectedScenes.first as? UIWindowScene).map {
                    SKStoreReviewController.requestReview(in: $0)
                }
            } else {
                let id = shell.ko_webPresentation.ko_appStoreListingIdentifier()
                URL(string: String(format: "https://apps.apple.com/app/id%@?action=write-review", id))
                    .map { UIApplication.shared.open($0, options: [:], completionHandler: nil) }
            }
        }
    }

    func ko_presentSimpleAlertForBridge(message: String) {
        let actions: [(String, UIAlertAction.Style, ((UIAlertAction) -> Void)?)] = [
            ("OK".ko_localized, .default, nil)
        ]
        ko_presentAlertWithSpec(title: nil, message: message, actions: actions)
    }

    func ko_presentNetworkSettingsAlertForBridge() {
        let actions: [(String, UIAlertAction.Style, ((UIAlertAction) -> Void)?)] = [
            ("Cancel".ko_localized, .cancel, nil),
            ("Open Settings".ko_localized, .default, { _ in
                URL(string: UIApplication.openSettingsURLString).map { UIApplication.shared.open($0) }
            })
        ]
        ko_presentAlertWithSpec(
            title: "No Network Connection".ko_localized,
            message: "No network connection. Please check your internet settings.".ko_localized,
            actions: actions
        )
    }

    func ko_navigateInternalWebForBridge(data: [String: String]) {
        guard let nav = ko_resolveRootNavigation() else { return }
        let vc = ko_buildInternalWebVC(from: data)
        nav.pushViewController(vc, animated: true)
    }

    func ko_emitNativeActionJavaScriptForBridge(action: String, code: Int, actionId: String, extraData: [String: Any]?) {
        ko_shell?.ko_shellEmitNativeAction(action: action, code: code, actionId: actionId, extraData: extraData)
    }

    func ko_runLocalNotificationBridgeFlow(title: String, content: String, payload: String, actionId: String) {
        ko_withShell { shell in
            shell.ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload) { success, error in
                shell.ko_shellEmitNativeAction(
                    action: "sendLocalNotification",
                    code: success ? 1 : 0,
                    actionId: actionId,
                    extraData: self.ko_wrapError(error)
                )
            }
        }
    }

    func ko_runShareToNotesBridgeFlow(text: String, actionId: String) {
        ko_withShell { shell in
            DispatchQueue.main.async {
                let activityVC = UIActivityViewController(activityItems: [text], applicationActivities: nil)
                activityVC.completionWithItemsHandler = { activityType, completed, _, error in
                    let result = self.ko_resolveShareResult(type: activityType, completed: completed, error: error)
                    shell.ko_shellEmitNativeAction(
                        action: "shareToNotes",
                        code: result["code"] as? Int ?? 0,
                        actionId: actionId,
                        extraData: result["extra"] as? [String: Any]
                    )
                }
                shell.ko_shellKeyWindowRootViewController().map {
                    $0.present(activityVC, animated: true, completion: nil)
                }
            }
        }
    }

    func ko_runSaveQrImageBridgeFlow(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        ko_withShell { shell in
            shell.ko_viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text) { success, error in
                shell.ko_shellEmitNativeAction(
                    action: "saveImage",
                    code: success ? 1 : 0,
                    actionId: actionId,
                    extraData: self.ko_wrapError(error)
                )
            }
        }
    }

    func ko_switchToLoginScreenForBridge() {
        ko_withShell { shell in
            shell.ko_webPresentation.ko_clearUserSessionForLogout()
            KoRemotePushService.ko_shared.ko_finish(nil)
            [shell.ko_webView].forEach { webView in
                webView.navigationDelegate = nil
                webView.uiDelegate = nil
            }
            (UIApplication.shared.delegate as? AppDelegate)?.changeRootViewController()
        }
    }
}

// MARK: - Private Helpers

private extension KoWebBridgeHostUIKitAdapter {

    /// 统一的 shell 安全调用入口，避免重复 guard
    func ko_withShell(_ block: (KoWebViewController) -> Void) {
        guard let shell = ko_shell else { return }
        block(shell)
    }

    /// 将可选 error 包装为 extraData 字典
    func ko_wrapError(_ error: String?) -> [String: Any]? {
        guard let error = error else { return nil }
        return ["error": error]
    }

    /// 用 actions 规格表构建并弹出 Alert
    func ko_presentAlertWithSpec(title: String?, message: String, actions: [(String, UIAlertAction.Style, ((UIAlertAction) -> Void)?)]) {
        let alert = UIAlertController(title: title, message: message, preferredStyle: .alert)
        actions.forEach { label, style, handler in alert.addAction(UIAlertAction(title: label, style: style, handler: handler)) }
        ko_shell?.present(alert, animated: true)
    }

    /// 延迟执行启动屏到 WebView 的转场动画
    func ko_scheduleLaunchTransition(shell: KoWebViewController) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak shell] in
            guard let shell = shell, let launch = shell.ko_launchView, shell.ko_launchView?.superview != nil else { return }
            UIView.transition(from: launch, to: shell.ko_webView, duration: 0.1, options: [.transitionCrossDissolve, .curveEaseInOut]) { _ in
                shell.ko_launchView?.removeFromSuperview()
                shell.ko_progressView?.removeFromSuperview()
                shell.ko_launchView = nil
                shell.ko_progressView = nil
            }
        }
    }

    /// 延迟执行进入主页前积压的待执行 JS
    func ko_schedulePendingJsExecution(shell: KoWebViewController) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak shell] in
            guard let shell = shell, let js = shell.ko_jsWhenMoveToMain else { return }
            shell.ko_jsWhenMoveToMain = nil
            shell.ko_evaluateJavaScript(js, completion: nil)
        }
    }

    /// 向推送服务注册 JS 执行和本地通知回调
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

    /// 从 AppDelegate 中解析根导航控制器
    func ko_resolveRootNavigation() -> UINavigationController? {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return nil }
        return appDelegate.window?.rootViewController as? UINavigationController
    }

    /// 根据 data 字典构建内部网页 VC
    func ko_buildInternalWebVC(from data: [String: String]) -> KoSimpleWebViewController {
        let vc = KoSimpleWebViewController()
        vc.ko_url = data["url"].flatMap { URL(string: $0) }
        vc.ko_prefersNavigationBarHidden = data["show"] != "1"
        vc.title = data["title"] ?? ""
        return vc
    }

    /// 将分享结果映射为 code + extra 字典
    func ko_resolveShareResult(type: UIActivity.ActivityType?, completed: Bool, error: Error?) -> [String: Any] {
        var result: [String: Any] = ["code": 0]
        if completed && type?.rawValue == "com.apple.mobilenotes.SharingExtension" {
            result["code"] = 1
        } else if let error = error {
            result["extra"] = ["error": error.localizedDescription]
        }
        return result
    }
}
