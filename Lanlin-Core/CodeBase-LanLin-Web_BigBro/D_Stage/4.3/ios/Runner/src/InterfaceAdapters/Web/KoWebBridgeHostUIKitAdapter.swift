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
        guard let shell = ko_shell else { return }
        shell.ko_progressView?.ko_setProgress(progress: 1)
        shell.ko_didMoveToMain = true
        ko_scheduleLaunchTransition(shell: shell)
        ko_schedulePendingJsExecution(shell: shell)
        ko_bindPushServiceCallbacks(shell: shell)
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
        guard let shell = ko_shell else { return }
        ko_dispatchAppStoreReview(shell: shell)
    }

    func ko_presentSimpleAlertForBridge(message: String) {
        let actions: [(String, UIAlertAction.Style, ((UIAlertAction) -> Void)?)] = [
            ("OK".ko_localized, .default, nil)
        ]
        let alert = ko_buildAlert(title: nil, message: message, actions: actions)
        ko_shell?.present(alert, animated: true)
    }

    func ko_presentNetworkSettingsAlertForBridge() {
        let openSettingsHandler: (UIAlertAction) -> Void = { _ in
            [UIApplication.openSettingsURLString]
                .compactMap { URL(string: $0) }
                .first
                .map { UIApplication.shared.open($0) }
        }
        let actions: [(String, UIAlertAction.Style, ((UIAlertAction) -> Void)?)] = [
            ("Cancel".ko_localized, .cancel, nil),
            ("Open Settings".ko_localized, .default, openSettingsHandler)
        ]
        let alert = ko_buildAlert(
            title: "No Network Connection".ko_localized,
            message: "No network connection. Please check your internet settings.".ko_localized,
            actions: actions
        )
        ko_shell?.present(alert, animated: true)
    }

    func ko_navigateInternalWebForBridge(data: [String: String]) {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate,
              let rootVC = appDelegate.window?.rootViewController as? UINavigationController else {
            return
        }
        rootVC.pushViewController(ko_buildSimpleWebVC(from: data), animated: true)
    }

    func ko_emitNativeActionJavaScriptForBridge(action: String, code: Int, actionId: String, extraData: [String: Any]?) {
        ko_shell?.ko_shellEmitNativeAction(action: action, code: code, actionId: actionId, extraData: extraData)
    }

    func ko_runLocalNotificationBridgeFlow(title: String, content: String, payload: String, actionId: String) {
        guard let shell = ko_shell else { return }
        shell.ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload) { success, error in
            let emitArgs = ko_resolveActionResult(success: success, error: error)
            shell.ko_shellEmitNativeAction(
                action: "sendLocalNotification",
                code: emitArgs["code"] as? Int ?? 0,
                actionId: actionId,
                extraData: emitArgs["extra"] as? [String: Any]
            )
        }
    }

    func ko_runShareToNotesBridgeFlow(text: String, actionId: String) {
        guard let shell = ko_shell else { return }
        DispatchQueue.main.async {
            let activityVC = UIActivityViewController(activityItems: [text], applicationActivities: nil)
            activityVC.completionWithItemsHandler = { activityType, completed, _, error in
                let isNotes = completed && activityType?.rawValue == "com.apple.mobilenotes.SharingExtension"
                let code = isNotes ? 1 : 0
                let extra: [String: Any]? = (!isNotes && error != nil) ? ["error": error!.localizedDescription] : nil
                shell.ko_shellEmitNativeAction(action: "shareToNotes", code: code, actionId: actionId, extraData: extra)
            }
            if let topVC = shell.ko_shellKeyWindowRootViewController() {
                topVC.present(activityVC, animated: true, completion: nil)
            }
        }
    }

    func ko_runSaveQrImageBridgeFlow(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        guard let shell = ko_shell else { return }
        shell.ko_viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text) { success, error in
            let emitArgs = ko_resolveActionResult(success: success, error: error)
            shell.ko_shellEmitNativeAction(
                action: "saveImage",
                code: emitArgs["code"] as? Int ?? 0,
                actionId: actionId,
                extraData: emitArgs["extra"] as? [String: Any]
            )
        }
    }

    func ko_switchToLoginScreenForBridge() {
        guard let shell = ko_shell else { return }
        let steps: [() -> Void] = [
            { shell.ko_webPresentation.ko_clearUserSessionForLogout() },
            { KoRemotePushService.ko_shared.ko_finish(nil) },
            { shell.ko_webView.navigationDelegate = nil; shell.ko_webView.uiDelegate = nil },
            {
                guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
                appDelegate.changeRootViewController()
            }
        ]
        steps.forEach { $0() }
    }
}

/// 将 success/error 映射为 action 回调所需的结构
private func ko_resolveActionResult(success: Bool, error: String?) -> [String: Any] {
    var result: [String: Any] = ["code": success ? 1 : 0]
    if let error = error {
        result["extra"] = ["error": error]
    }
    return result
}

// MARK: - Private Helpers

private extension KoWebBridgeHostUIKitAdapter {

    /// 构建带有指定 actions 的 UIAlertController
    func ko_buildAlert(title: String?, message: String?, actions: [(String, UIAlertAction.Style, ((UIAlertAction) -> Void)?)]) -> UIAlertController {
        let alert = UIAlertController(title: title, message: message, preferredStyle: .alert)
        actions.forEach { title, style, handler in
            alert.addAction(UIAlertAction(title: title, style: style, handler: handler))
        }
        return alert
    }

    /// 按配置构建内嵌 Web VC
    func ko_buildSimpleWebVC(from data: [String: String]) -> KoSimpleWebViewController {
        let vc = KoSimpleWebViewController()
        vc.ko_url = data["url"].flatMap { URL(string: $0) }
        vc.ko_prefersNavigationBarHidden = data["show"] != "1"
        vc.title = data["title"] ?? ""
        return vc
    }


    /// 分发 AppStore 评分请求，按系统版本选择路径
    func ko_dispatchAppStoreReview(shell: KoWebViewController) {
        if #available(iOS 14.0, *) {
            (UIApplication.shared.connectedScenes.first as? UIWindowScene).map {
                SKStoreReviewController.requestReview(in: $0)
            }
        } else {
            let id = shell.ko_webPresentation.ko_appStoreListingIdentifier()
            [String(format: "https://apps.apple.com/app/id%@?action=write-review", id)]
                .compactMap { URL(string: $0) }
                .first
                .map { UIApplication.shared.open($0, options: [:], completionHandler: nil) }
        }
    }

    /// 延迟执行启动图到 WebView 的过渡动画
    func ko_scheduleLaunchTransition(shell: KoWebViewController) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak shell] in
            guard let shell = shell, let launch = shell.ko_launchView, shell.ko_launchView?.superview != nil else {
                return
            }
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
    }

    /// 延迟执行进入主页前积压的 JS
    func ko_schedulePendingJsExecution(shell: KoWebViewController) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak shell] in
            guard let shell = shell, let js = shell.ko_jsWhenMoveToMain else { return }
            shell.ko_jsWhenMoveToMain = nil
            shell.ko_evaluateJavaScript(js, completion: nil)
        }
    }

    /// 向 Push 服务注册 JS 执行和本地推送回调
    func ko_bindPushServiceCallbacks(shell: KoWebViewController) {
        KoRemotePushService.ko_shared.ko_evaluateJs = { [weak shell] js in
            shell?.ko_evaluateJavaScript(js, completion: nil)
        }
        KoRemotePushService.ko_shared.ko_onLocalPush = { [weak shell] userInfo in
            guard let shell = shell else { return }
            shell.ko_shellEmitNativeAction(action: "clickLocalNotification", code: 1, actionId: "0", extraData: userInfo)
        }
        KoRemotePushService.ko_shared.ko_onWebJsReady()
    }
}
