//
//  KoWebShellMessageOrchestrator.swift
//  Runner
//
//  Web 主壳 H5 消息与 CallNativeAction 编排（原 KoWebViewController 内核心分支逻辑）。
//

import Foundation
import UIKit
import SVProgressHUD

public class KoWebShellMessageOrchestrator {

    private weak var ko_host: KoWebBridgeHostSurfacePort?
    private let ko_webPresentation: KoWebPresentationDrivingPort
    private let ko_webViewModel: KoWebViewModel

    public init(
        host: KoWebBridgeHostSurfacePort,
        webPresentation: KoWebPresentationDrivingPort,
        webViewModel: KoWebViewModel
    ) {
        self.ko_host = host
        self.ko_webPresentation = webPresentation
        self.ko_webViewModel = webViewModel
    }

    public func ko_handleScriptMessage(name: String, body: Any) {
        guard let host = ko_host else { return }
        switch name {
        case "EnableEdgePan":
            guard let dict = body as? [String: Any],
                  let enable = dict["enable"] as? String,
                  let isLeftEdge = dict["left"] as? String else {
                return
            }
            host.ko_updateEdgePanForBridge(enable: enable == "1", leftEdge: isLeftEdge == "1")
            if enable == "1" {
                host.ko_evaluateJavaScriptForBridge("HttpTool.NativeToJs('recharge')", completion: nil)
            }
        case "DidMoveToMainPage":
            host.ko_performDidMoveToMainPageSequenceForBridge()
        case "newTppClose":
            host.ko_evaluateJavaScriptForBridge("newTppClose();", completion: nil)
        case "openVipService":
            host.ko_evaluateJavaScriptForBridge("openVipService();", completion: nil)
        case "recharge":
            host.ko_evaluateJavaScriptForBridge("recharge();", completion: nil)
        case "Logout":
            host.ko_switchToLoginScreenForBridge()
        case "OpenAppBrowser":
            if let urlStr = body as? String, let url = URL(string: urlStr) {
                host.ko_presentSafariForBridge(url: url)
            }
        case "OpenLink":
            if let urlStr = body as? String, let url = URL(string: urlStr) {
                host.ko_openExternalURLForBridge(url: url)
            }
        case "LogPurchase":
            guard let dictionary = body as? [String: Any] else {
                return
            }
            ko_webViewModel.ko_logPurchase(data: dictionary)
        case "OpenAppStoreReview":
            host.ko_presentAppStoreReviewForBridge()
        case "OpenAppSettings":
            host.ko_presentAppSettingsForBridge()
        case "OpenInternalWeb":
            if let dictionary = body as? [String: String] {
                host.ko_navigateInternalWebForBridge(data: dictionary)
            }
        case "UpdateLanguage":
            if let lang = body as? String {
                ko_webPresentation.ko_applyWebLanguageCode(lang)
            }
        case "CallNativeAction":
            guard let jsonString = body as? String,
                  let data = jsonString.data(using: .utf8),
                  let dict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let action = dict["action"] as? String,
                  let param = dict["param"] as? [String: Any]
            else {
                return
            }
            ko_handleWebAction(action: action, param: param)
        case "OpenAppPurchase":
            if let dictionary = body as? [String: Any] {
                ko_openInAppPurchase(data: dictionary)
            }
        default:
            break
        }
    }

    private func ko_handleWebAction(action: String, param: [String: Any]) {
        guard let host = ko_host else { return }
        guard let actionId = param["actionId"] as? String else {
            return
        }
        switch action {
        case "saveImage":
            guard let width = param["width"] as? CGFloat,
                  let qrUrl = param["qrUrl"] as? String,
                  let text = param["text"] as? String
            else { return }
            host.ko_runSaveQrImageBridgeFlow(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
        case "shareToNotes":
            guard let text = param["text"] as? String else {
                return
            }
            host.ko_runShareToNotesBridgeFlow(text: text, actionId: actionId)
        case "sendLocalNotification":
            guard let title = param["title"] as? String,
                  let content = param["content"] as? String,
                  let payload = param["payload"] as? String else {
                host.ko_emitNativeActionJavaScriptForBridge(action: action, code: 0, actionId: actionId, extraData: ["error": "Invalid parameters"])
                return
            }
            host.ko_runLocalNotificationBridgeFlow(title: title, content: content, payload: payload, actionId: actionId)
        case "silenceLogin":
            ko_handleSilenceLogin(action: action, param: param)
        case "toCLogout":
            UserDefaults.standard.set(true, forKey: "toC")
            ko_webPresentation.ko_clearUserSessionForToC()
        case "isTestFlightInstalled":
            var installed = false
            if let url = URL(string: "itms-beta://") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            host.ko_emitNativeActionJavaScriptForBridge(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
        case "onPurchase":
            host.ko_emitNativeActionJavaScriptForBridge(action: action, code: 1, actionId: actionId, extraData: nil)
        case "onCreateOrder":
            ko_webPresentation.ko_trackCreateOrderAnalyticsEvent()
            host.ko_emitNativeActionJavaScriptForBridge(action: action, code: 1, actionId: actionId, extraData: nil)
        case "isWhatsAppInstalled":
            var installed = false
            if let url = URL(string: "whatsapp://send") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            host.ko_emitNativeActionJavaScriptForBridge(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
        case "isTelegramInstalled":
            var installed = false
            if let url = URL(string: "tg://resolve") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            host.ko_emitNativeActionJavaScriptForBridge(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
        default:
            break
        }
    }

    private func ko_openInAppPurchase(data: [String: Any]) {
        guard let host = ko_host else { return }
        guard let goodsCode = data["goodsCode"] as? String else {
            return
        }
        ko_webPresentation.ko_configureIapOrderJsonSink { [weak self] json in
            guard let self = self else { return }
            let jsScript = self.ko_webViewModel.ko_buildIapLogScript(json: json)
            DispatchQueue.main.async {
                host.ko_evaluateJavaScriptForBridge(jsScript, completion: nil)
            }
        }
        var purchaseParam: [String: String] = [:]
        purchaseParam["goodsCode"] = goodsCode
        purchaseParam["payChannel"] = "IAP"
        purchaseParam["entry"] = (data["paySource"] as? String ?? "")
        purchaseParam["source"] = (data["invitationId"] as? String ?? "")
        SVProgressHUD.show()
        ko_webPresentation.ko_startIapPurchase(parameters: purchaseParam) { [weak self] status, payload in
            guard let self = self else { return }
            switch status {
            case "success":
                SVProgressHUD.dismiss()
                if let order = payload as? [String: Any] {
                    host.ko_emitNativeActionJavaScriptForBridge(
                        action: "iapSuccess",
                        code: 1,
                        actionId: "0",
                        extraData: order
                    )
                }
            case "failed":
                if let message = payload as? String {
                    SVProgressHUD.showInfo(withStatus: message)
                } else {
                    SVProgressHUD.showInfo(withStatus: "Purchase failed".ko_localized)
                }
            default:
                SVProgressHUD.dismiss()
            }
        }
    }

    private func ko_handleSilenceLogin(action: String, param: [String: Any]) {
        guard let host = ko_host else { return }
        ko_webPresentation.ko_runSilenceReLogin { [weak self] data in
            guard let self = self else { return }
            self.ko_deliverLoginBridgeResponse(data: data, action: action, param: param, host: host)
        }
    }

    private func ko_deliverLoginBridgeResponse(
        data: [String: Any],
        action: String,
        param: [String: Any],
        host: KoWebBridgeHostSurfacePort
    ) {
        let result = ko_webViewModel.ko_handleLoginResponse(data: data)
        if result.success {
            if let jsScript = result.jsScript {
                host.ko_evaluateJavaScriptForBridge(jsScript, completion: nil)
            }
            UserDefaults.standard.removeObject(forKey: "toC")
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak host] in
                host?.ko_emitNativeActionJavaScriptForBridge(action: action, code: 1, actionId: (param["actionId"] as? String) ?? "", extraData: nil)
            }
        } else {
            ko_webViewModel.ko_isNetworkAvailable { [weak self] available in
                guard let self = self else { return }
                if available {
                    if let msg = result.message, !msg.isEmpty {
                        host.ko_presentSimpleAlertForBridge(message: msg)
                    } else {
                        host.ko_presentSimpleAlertForBridge(message: "No Internet Connection".ko_localized)
                    }
                } else {
                    host.ko_presentNetworkSettingsAlertForBridge()
                }
                DispatchQueue.main.async {
                    host.ko_emitNativeActionJavaScriptForBridge(action: action, code: 0, actionId: (param["actionId"] as? String) ?? "", extraData: nil)
                }
            }
        }
    }
}
