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
        /* 原实现保留：
        guard let shell = ko_shell else { return }
        shell.ko_progressView?.ko_setProgress(progress: 1)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak shell] in
            guard let shell = shell, let launch = shell.ko_launchView, shell.ko_launchView?.superview != nil else { return }
            UIView.transition(from: launch, to: shell.ko_webView, duration: 0.1, options: [.transitionCrossDissolve, .curveEaseInOut]) { _ in
                shell.ko_launchView?.removeFromSuperview(); shell.ko_progressView?.removeFromSuperview()
                shell.ko_launchView = nil; shell.ko_progressView = nil
            }
        }
        shell.ko_didMoveToMain = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak shell] in
            guard let shell = shell else { return }
            if let js = shell.ko_jsWhenMoveToMain { shell.ko_jsWhenMoveToMain = nil; shell.ko_evaluateJavaScript(js, completion: nil) }
        }
        KoRemotePushService.ko_shared.ko_evaluateJs = { [weak shell] js in shell?.ko_evaluateJavaScript(js, completion: nil) }
        KoRemotePushService.ko_shared.ko_onLocalPush = { [weak shell] userInfo in
            guard let shell = shell else { return }
            shell.ko_shellEmitNativeAction(action: "clickLocalNotification", code: 1, actionId: "0", extraData: userInfo)
        }
        KoRemotePushService.ko_shared.ko_onWebJsReady()
        */
        guard let shell = ko_shell else { return }
        shell.ko_progressView?.ko_setProgress(progress: 1)
        ko_scheduleLaunchTransition(shell: shell)
        shell.ko_didMoveToMain = true
        ko_schedulePendingJsExecution(shell: shell)
        ko_bindPushServiceHooks(shell: shell)
    }

    func ko_presentSafariForBridge(url: URL) {
        ko_shell?.present(SFSafariViewController(url: url), animated: true)
    }

    func ko_openExternalURLForBridge(url: URL) {
        UIApplication.shared.open(url, options: [:], completionHandler: nil)
    }

    func ko_presentAppSettingsForBridge() {
        if let url = URL(string: UIApplication.openSettingsURLString) {
            UIApplication.shared.open(url)
        }
    }

    func ko_presentAppStoreReviewForBridge() {
        /* 原实现保留：
        guard let shell = ko_shell else { return }
        if #available(iOS 14.0, *) {
            if let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene {
                SKStoreReviewController.requestReview(in: scene)
            }
        } else {
            let id = shell.ko_webPresentation.ko_appStoreListingIdentifier()
            if let url = URL(string: String(format: "https://apps.apple.com/app/id%@?action=write-review", id)) {
                UIApplication.shared.open(url, options: [:], completionHandler: nil)
            }
        }
        */
        guard let shell = ko_shell else { return }
        let reviewHandler: (KoWebViewController) -> Void = {
            if #available(iOS 14.0, *) {
                return { vc in
                    guard let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene else { return }
                    SKStoreReviewController.requestReview(in: scene)
                }
            } else {
                return { vc in
                    let id = vc.ko_webPresentation.ko_appStoreListingIdentifier()
                    guard let url = URL(string: String(format: "https://apps.apple.com/app/id%@?action=write-review", id)) else { return }
                    UIApplication.shared.open(url, options: [:], completionHandler: nil)
                }
            }
        }()
        reviewHandler(shell)
    }

    func ko_presentSimpleAlertForBridge(message: String) {
        /* 原实现保留：
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK".ko_localized, style: .default))
        ko_shell?.present(alert, animated: true)
        */
        let actions: [(String, UIAlertAction.Style, ((UIAlertAction) -> Void)?)] = [
            ("OK".ko_localized, .default, nil)
        ]
        ko_presentAlertWithTitle(nil, message: message, actions: actions)
    }

    func ko_presentNetworkSettingsAlertForBridge() {
        /* 原实现保留：
        let alert = UIAlertController(title: "No Network Connection".ko_localized, message: "No network connection. Please check your internet settings.".ko_localized, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "Cancel".ko_localized, style: .cancel))
        alert.addAction(UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            if let settingsURL = URL(string: UIApplication.openSettingsURLString) { UIApplication.shared.open(settingsURL) }
        })
        ko_shell?.present(alert, animated: true)
        */
        let actions: [(String, UIAlertAction.Style, ((UIAlertAction) -> Void)?)] = [
            ("Cancel".ko_localized, .cancel, nil),
            ("Open Settings".ko_localized, .default, { _ in
                guard let settingsURL = URL(string: UIApplication.openSettingsURLString) else { return }
                UIApplication.shared.open(settingsURL)
            })
        ]
        ko_presentAlertWithTitle("No Network Connection".ko_localized, message: "No network connection. Please check your internet settings.".ko_localized, actions: actions)
    }

    func ko_navigateInternalWebForBridge(data: [String: String]) {
        /* 原实现保留：
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate, let rootVC = appDelegate.window?.rootViewController as? UINavigationController else { return }
        let vc = KoSimpleWebViewController()
        vc.ko_url = data["url"] != nil ? URL(string: data["url"]!) : nil
        vc.ko_prefersNavigationBarHidden = data["show"] != "1"
        vc.title = data["title"] ?? ""
        rootVC.pushViewController(vc, animated: true)
        */
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate,
              let rootVC = appDelegate.window?.rootViewController as? UINavigationController else { return }
        rootVC.pushViewController(ko_buildSimpleWebViewController(from: data), animated: true)
    }

    func ko_emitNativeActionJavaScriptForBridge(action: String, code: Int, actionId: String, extraData: [String: Any]?) {
        ko_shell?.ko_shellEmitNativeAction(action: action, code: code, actionId: actionId, extraData: extraData)
    }

    func ko_runLocalNotificationBridgeFlow(title: String, content: String, payload: String, actionId: String) {
        /* 原实现保留：
        guard let shell = ko_shell else { return }
        shell.ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload) { success, error in
            var extra: [String: Any]?
            if let error = error { extra = ["error": error] }
            shell.ko_shellEmitNativeAction(action: "sendLocalNotification", code: success ? 1 : 0, actionId: actionId, extraData: extra)
        }
        */
        guard let shell = ko_shell else { return }
        let emit = ko_makeActionEmitter(shell: shell, action: "sendLocalNotification", actionId: actionId)
        shell.ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload) { success, error in
            emit(success, error)
        }
    }

    func ko_runShareToNotesBridgeFlow(text: String, actionId: String) {
        /* 原实现保留：
        guard let shell = ko_shell else { return }
        DispatchQueue.main.async {
            let activityVC = UIActivityViewController(activityItems: [text], applicationActivities: nil)
            activityVC.completionWithItemsHandler = { activityType, completed, _, error in
                var code = 0
                var extra: [String: Any]?
                if completed && activityType?.rawValue == "com.apple.mobilenotes.SharingExtension" {
                    code = 1
                } else if let error = error {
                    extra = ["error": error.localizedDescription]
                }
                shell.ko_shellEmitNativeAction(action: "shareToNotes", code: code, actionId: actionId, extraData: extra)
            }
            if let topVC = shell.ko_shellKeyWindowRootViewController() { topVC.present(activityVC, animated: true, completion: nil) }
        }
        */
        guard let shell = ko_shell else { return }
        DispatchQueue.main.async {
            let activityVC = UIActivityViewController(activityItems: [text], applicationActivities: nil)
            activityVC.completionWithItemsHandler = { activityType, completed, _, error in
                let isNotesShare = completed && activityType?.rawValue == "com.apple.mobilenotes.SharingExtension"
                let resultCode = isNotesShare ? 1 : 0
                let resultExtra: [String: Any]? = (!isNotesShare && error != nil) ? ["error": error!.localizedDescription] : nil
                shell.ko_shellEmitNativeAction(action: "shareToNotes", code: resultCode, actionId: actionId, extraData: resultExtra)
            }
            shell.ko_shellKeyWindowRootViewController().map { $0.present(activityVC, animated: true, completion: nil) }
        }
    }

    func ko_runSaveQrImageBridgeFlow(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        /* 原实现保留：
        guard let shell = ko_shell else { return }
        shell.ko_viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text) { success, error in
            var extra: [String: Any]?
            if let error = error { extra = ["error": error] }
            shell.ko_shellEmitNativeAction(action: "saveImage", code: success ? 1 : 0, actionId: actionId, extraData: extra)
        }
        */
        guard let shell = ko_shell else { return }
        let emit = ko_makeActionEmitter(shell: shell, action: "saveImage", actionId: actionId)
        shell.ko_viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text) { success, error in
            emit(success, error)
        }
    }

    func ko_switchToLoginScreenForBridge() {
        /* 原实现保留：
        guard let shell = ko_shell else { return }
        shell.ko_webPresentation.ko_clearUserSessionForLogout()
        KoRemotePushService.ko_shared.ko_finish(nil)
        shell.ko_webView.navigationDelegate = nil
        shell.ko_webView.uiDelegate = nil
        if let appdelegate = UIApplication.shared.delegate as? AppDelegate { appdelegate.changeRootViewController() }
        */
        guard let shell = ko_shell else { return }
        let cleanupSteps: [(KoWebViewController) -> Void] = [
            { $0.ko_webPresentation.ko_clearUserSessionForLogout() },
            { _ in KoRemotePushService.ko_shared.ko_finish(nil) },
            { $0.ko_webView.navigationDelegate = nil },
            { $0.ko_webView.uiDelegate = nil }
        ]
        cleanupSteps.forEach { $0(shell) }
        (UIApplication.shared.delegate as? AppDelegate)?.changeRootViewController()
    }

    // MARK: - Private Helpers

    /// 安排启动图到 WebView 的过渡动画
    private func ko_scheduleLaunchTransition(shell: KoWebViewController) {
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
    }

    /// 安排延迟执行进入主页前积压的 JS
    private func ko_schedulePendingJsExecution(shell: KoWebViewController) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak shell] in
            guard let shell = shell, let js = shell.ko_jsWhenMoveToMain else { return }
            shell.ko_jsWhenMoveToMain = nil
            shell.ko_evaluateJavaScript(js, completion: nil)
        }
    }

    /// 向推送服务绑定 JS 执行和本地通知钩子
    private func ko_bindPushServiceHooks(shell: KoWebViewController) {
        KoRemotePushService.ko_shared.ko_evaluateJs = { [weak shell] js in
            shell?.ko_evaluateJavaScript(js, completion: nil)
        }
        KoRemotePushService.ko_shared.ko_onLocalPush = { [weak shell] userInfo in
            guard let shell = shell else { return }
            shell.ko_shellEmitNativeAction(action: "clickLocalNotification", code: 1, actionId: "0", extraData: userInfo)
        }
        KoRemotePushService.ko_shared.ko_onWebJsReady()
    }

    /// 构建 UIAlertController 并呈现，actions 为 (title, style, handler) 元组数组
    private func ko_presentAlertWithTitle(_ title: String?, message: String, actions: [(String, UIAlertAction.Style, ((UIAlertAction) -> Void)?)]) {
        let alert = UIAlertController(title: title, message: message, preferredStyle: .alert)
        actions.forEach { alert.addAction(UIAlertAction(title: $0.0, style: $0.1, handler: $0.2)) }
        ko_shell?.present(alert, animated: true)
    }

    /// 构建内部简单 WebView 控制器
    private func ko_buildSimpleWebViewController(from data: [String: String]) -> KoSimpleWebViewController {
        let vc = KoSimpleWebViewController()
        vc.ko_url = data["url"].flatMap { URL(string: $0) }
        vc.ko_prefersNavigationBarHidden = data["show"] != "1"
        vc.title = data["title"] ?? ""
        return vc
    }

    /// 构建统一的 Native Action 回调闭包，处理 success/error → code/extra 的映射
    private func ko_makeActionEmitter(shell: KoWebViewController, action: String, actionId: String) -> (Bool, String?) -> Void {
        return { success, error in
            let extra: [String: Any]? = error.map { ["error": $0] }
            shell.ko_shellEmitNativeAction(action: action, code: success ? 1 : 0, actionId: actionId, extraData: extra)
        }
    }
}
