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
        ko_shell?.ko_updateEdgePanGesture(enable: enable, leftEdge: leftEdge)
    }

    func ko_performDidMoveToMainPageSequenceForBridge() {
        guard let shell = ko_shell else { return }
        shell.ko_progressView?.ko_setProgress(progress: 1)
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
        shell.ko_didMoveToMain = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak shell] in
            guard let shell = shell else { return }
            if let js = shell.ko_jsWhenMoveToMain {
                shell.ko_jsWhenMoveToMain = nil
                shell.ko_evaluateJavaScript(js, completion: nil)
            }
        }
        KoRemotePushService.ko_shared.ko_evaluateJs = { [weak shell] js in
            shell?.ko_evaluateJavaScript(js, completion: nil)
        }
        KoRemotePushService.ko_shared.ko_onLocalPush = { [weak shell] userInfo in
            guard let shell = shell else { return }
            shell.ko_shellEmitNativeAction(action: "clickLocalNotification", code: 1, actionId: "0", extraData: userInfo)
        }
        KoRemotePushService.ko_shared.ko_onWebJsReady()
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
    }

    func ko_presentSimpleAlertForBridge(message: String) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK".ko_translate(), style: .default))
        ko_shell?.present(alert, animated: true)
    }

    func ko_presentNetworkSettingsAlertForBridge() {
        let alert = UIAlertController(
            title: "No Network Connection".ko_translate(),
            message: "No network connection. Please check your internet settings.".ko_translate(),
            preferredStyle: .alert
        )
        alert.addAction(UIAlertAction(title: "Cancel".ko_translate(), style: .cancel))
        alert.addAction(UIAlertAction(title: "Open Settings".ko_translate(), style: .default) { _ in
            if let settingsURL = URL(string: UIApplication.openSettingsURLString) {
                UIApplication.shared.open(settingsURL)
            }
        })
        ko_shell?.present(alert, animated: true)
    }

    func ko_navigateInternalWebForBridge(data: [String: String]) {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate, let rootVC = appDelegate.window?.rootViewController as? UINavigationController else {
            return
        }
        let vc = KoSimpleWebViewController()
        vc.ko_url = data["url"] != nil ? URL(string: data["url"]!) : nil
        vc.ko_prefersNavigationBarHidden = data["show"] != "1"
        vc.title = data["title"] ?? ""
        rootVC.pushViewController(vc, animated: true)
    }

    func ko_emitNativeActionJavaScriptForBridge(action: String, code: Int, actionId: String, extraData: [String: Any]?) {
        ko_shell?.ko_shellEmitNativeAction(action: action, code: code, actionId: actionId, extraData: extraData)
    }

    func ko_runLocalNotificationBridgeFlow(title: String, content: String, payload: String, actionId: String) {
        guard let shell = ko_shell else { return }
        shell.ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload) { success, error in
            var extra: [String: Any]?
            if let error = error {
                extra = ["error": error]
            }
            shell.ko_shellEmitNativeAction(
                action: "sendLocalNotification",
                code: success ? 1 : 0,
                actionId: actionId,
                extraData: extra
            )
        }
    }

    func ko_runShareToNotesBridgeFlow(text: String, actionId: String) {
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
            if let topVC = shell.ko_shellKeyWindowRootViewController() {
                topVC.present(activityVC, animated: true, completion: nil)
            }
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
        shell.ko_webPresentation.ko_clearUserSessionForLogout()
        KoRemotePushService.ko_shared.ko_finish(nil)
        shell.ko_webView.navigationDelegate = nil
        shell.ko_webView.uiDelegate = nil
        if let appdelegate = UIApplication.shared.delegate as? AppDelegate {
            appdelegate.changeRootViewController()
        }
    }
}
