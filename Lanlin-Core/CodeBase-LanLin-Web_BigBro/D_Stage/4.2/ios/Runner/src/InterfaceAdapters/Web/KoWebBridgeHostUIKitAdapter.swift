//
//  KoWebBridgeHostUIKitAdapter.swift
//  Runner
//
//  `KoWebBridgeHostSurfacePort` 的 UIKit 主适配器：`KoWebShellMessageOrchestrator` 依赖端口而非 VC 类型。
//

import UIKit
import SafariServices
import StoreKit

// MARK: - 内部上下文结构

/// 内部 Web 导航上下文
private struct KoInternalWebContext {
    let url: URL?
    let title: String
    let prefersNavBarHidden: Bool

    init(data: [String: String]) {
        url = data["url"].flatMap { URL(string: $0) }
        title = data["title"] ?? ""
        prefersNavBarHidden = data["show"] != "1"
    }

    func ko_apply(to vc: KoSimpleWebViewController) {
        vc.ko_url = url
        vc.ko_prefersNavigationBarHidden = prefersNavBarHidden
        vc.title = title
    }
}

/// 原生回调结果包装
private struct KoBridgeCallbackResult {
    let action: String
    let actionId: String
    let success: Bool
    let errorPayload: [String: Any]?

    var code: Int { success ? 1 : 0 }
    var extraData: [String: Any]? { errorPayload }

    static func ko_make(action: String, actionId: String, success: Bool, error: String?) -> KoBridgeCallbackResult {
        let payload: [String: Any]? = error.map { ["error": $0] }
        return KoBridgeCallbackResult(action: action, actionId: actionId, success: success, errorPayload: payload)
    }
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
        ko_triggerLaunchTransition(shell: shell)
        ko_bindPushServiceHandlers(shell: shell)
    }

    func ko_presentSafariForBridge(url: URL) {
        ko_shell?.present(SFSafariViewController(url: url), animated: true)
    }

    func ko_openExternalURLForBridge(url: URL) {
        UIApplication.shared.open(url, options: [:], completionHandler: nil)
    }

    func ko_presentAppSettingsForBridge() {
        URL(string: UIApplication.openSettingsURLString).map {
            UIApplication.shared.open($0)
        }
    }

    func ko_presentAppStoreReviewForBridge() {
        guard let shell = ko_shell else { return }
        ko_dispatchAppStoreReview(shell: shell)
    }

    func ko_presentSimpleAlertForBridge(message: String) {
        let alert = ko_buildAlertController(title: nil, message: message)
        alert.addAction(UIAlertAction(title: "OK".ko_localized, style: .default))
        ko_shell?.present(alert, animated: true)
    }

    func ko_presentNetworkSettingsAlertForBridge() {
        let alert = ko_buildAlertController(
            title: "No Network Connection".ko_localized,
            message: "No network connection. Please check your internet settings.".ko_localized
        )
        let cancelAction = UIAlertAction(title: "Cancel".ko_localized, style: .cancel)
        let settingsAction = ko_buildOpenSettingsAction()
        [cancelAction, settingsAction].forEach { alert.addAction($0) }
        ko_shell?.present(alert, animated: true)
    }

    func ko_navigateInternalWebForBridge(data: [String: String]) {
        guard
            let appDelegate = UIApplication.shared.delegate as? AppDelegate,
            let rootVC = appDelegate.window?.rootViewController as? UINavigationController
        else { return }
        let ctx = KoInternalWebContext(data: data)
        let vc = KoSimpleWebViewController()
        ctx.ko_apply(to: vc)
        rootVC.pushViewController(vc, animated: true)
    }

    func ko_emitNativeActionJavaScriptForBridge(action: String, code: Int, actionId: String, extraData: [String: Any]?) {
        ko_shell?.ko_shellEmitNativeAction(action: action, code: code, actionId: actionId, extraData: extraData)
    }

    func ko_runLocalNotificationBridgeFlow(title: String, content: String, payload: String, actionId: String) {
        guard let shell = ko_shell else { return }
        shell.ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload) { [weak shell] success, error in
            guard let shell = shell else { return }
            let result = KoBridgeCallbackResult.ko_make(
                action: "sendLocalNotification",
                actionId: actionId,
                success: success,
                error: error
            )
            shell.ko_shellEmitNativeAction(
                action: result.action,
                code: result.code,
                actionId: result.actionId,
                extraData: result.extraData
            )
        }
    }

    func ko_runShareToNotesBridgeFlow(text: String, actionId: String) {
        guard let shell = ko_shell else { return }
        DispatchQueue.main.async {
            let activityVC = UIActivityViewController(activityItems: [text], applicationActivities: nil)
            activityVC.completionWithItemsHandler = { [weak shell] activityType, completed, _, error in
                guard let shell = shell else { return }
                let isNotes = completed && activityType?.rawValue == "com.apple.mobilenotes.SharingExtension"
                let errorPayload: [String: Any]? = isNotes ? nil : error.map { ["error": $0.localizedDescription] }
                let result = KoBridgeCallbackResult(
                    action: "shareToNotes",
                    actionId: actionId,
                    success: isNotes,
                    errorPayload: errorPayload
                )
                shell.ko_shellEmitNativeAction(
                    action: result.action,
                    code: result.code,
                    actionId: result.actionId,
                    extraData: result.extraData
                )
            }
            if let topVC = shell.ko_shellKeyWindowRootViewController() {
                topVC.present(activityVC, animated: true, completion: nil)
            }
        }
    }

    func ko_runSaveQrImageBridgeFlow(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        guard let shell = ko_shell else { return }
        shell.ko_viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text) { [weak shell] success, error in
            guard let shell = shell else { return }
            let result = KoBridgeCallbackResult.ko_make(
                action: "saveImage",
                actionId: actionId,
                success: success,
                error: error
            )
            shell.ko_shellEmitNativeAction(
                action: result.action,
                code: result.code,
                actionId: result.actionId,
                extraData: result.extraData
            )
        }
    }

    func ko_switchToLoginScreenForBridge() {
        guard let shell = ko_shell else { return }
        ko_teardownShellBeforeLogout(shell: shell)
        (UIApplication.shared.delegate as? AppDelegate)?.changeRootViewController()
    }
}

// MARK: - 私有辅助方法

private extension KoWebBridgeHostUIKitAdapter {

    /// 启动页过渡 + 缓存 JS 执行
    func ko_triggerLaunchTransition(shell: KoWebViewController) {
        shell.ko_progressView?.ko_setProgress(progress: 1)
        shell.ko_didMoveToMain = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak shell] in
            guard let shell = shell, let launch = shell.ko_launchView, shell.ko_launchView?.superview != nil else { return }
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

    /// 向推送服务注册 JS 评估和本地推送回调，并通知就绪
    func ko_bindPushServiceHandlers(shell: KoWebViewController) {
        let pushService = KoRemotePushService.ko_shared
        pushService.ko_evaluateJs = { [weak shell] js in
            shell?.ko_evaluateJavaScript(js, completion: nil)
        }
        pushService.ko_onLocalPush = { [weak shell] userInfo in
            guard let shell = shell else { return }
            shell.ko_shellEmitNativeAction(action: "clickLocalNotification", code: 1, actionId: "0", extraData: userInfo)
        }
        pushService.ko_onWebJsReady()
    }

    /// 根据 iOS 版本分发 App Store 评价请求
    func ko_dispatchAppStoreReview(shell: KoWebViewController) {
        if #available(iOS 14.0, *) {
            guard let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene else { return }
            SKStoreReviewController.requestReview(in: scene)
        } else {
            let id = shell.ko_webPresentation.ko_appStoreListingIdentifier()
            if let url = URL(string: String(format: "https://apps.apple.com/app/id%@?action=write-review", id)) {
                UIApplication.shared.open(url, options: [:], completionHandler: nil)
            }
        }
    }

    /// 构建基础 UIAlertController
    func ko_buildAlertController(title: String?, message: String) -> UIAlertController {
        return UIAlertController(title: title, message: message, preferredStyle: .alert)
    }

    /// 构建"打开设置"Action
    func ko_buildOpenSettingsAction() -> UIAlertAction {
        return UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            URL(string: UIApplication.openSettingsURLString).map { UIApplication.shared.open($0) }
        }
    }

    /// 登出前解绑 WebView 代理、清除 session 并终止推送
    func ko_teardownShellBeforeLogout(shell: KoWebViewController) {
        shell.ko_webPresentation.ko_clearUserSessionForLogout()
        KoRemotePushService.ko_shared.ko_finish(nil)
        shell.ko_webView.navigationDelegate = nil
        shell.ko_webView.uiDelegate = nil
    }
}
