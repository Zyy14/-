//
//  KoBridgeChain.swift
//  Runner
//

import Foundation
import UIKit

class KoBridgeChain {

    private var ko_nodes: [KoBridgeNodeProtocol] = []

    func ko_addNode(_ node: KoBridgeNodeProtocol) {
        ko_nodes.append(node)
    }

    func ko_handleMessage(name: String, body: Any, context: KoBridgeContext) {
        for node in ko_nodes {
            if node.ko_canHandle(name: name) {
                node.ko_handle(name: name, body: body, context: context)
                return
            }
        }
    }
}

// MARK: - KoNavigationBridgeNode

class KoNavigationBridgeNode: KoBridgeNodeProtocol {

    private let ko_handlerNames: Set<String> = [
        "Logout", "OpenAppBrowser", "OpenLink",
        "OpenAppStoreReview", "OpenAppSettings", "OpenInternalWeb"
    ]

    func ko_canHandle(name: String) -> Bool {
        return ko_handlerNames.contains(name)
    }

    func ko_handle(name: String, body: Any, context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        switch name {
        case "Logout":
            host.ko_switchToLoginScreen()
        case "OpenAppBrowser":
            if let urlStr = body as? String, let url = URL(string: urlStr) {
                host.ko_presentSafari(url: url)
            }
        case "OpenLink":
            if let urlStr = body as? String, let url = URL(string: urlStr) {
                host.ko_openExternalURL(url: url)
            }
        case "OpenAppStoreReview":
            host.ko_presentAppStoreReview()
        case "OpenAppSettings":
            host.ko_presentAppSettings()
        case "OpenInternalWeb":
            if let dictionary = body as? [String: String] {
                host.ko_navigateInternalWeb(data: dictionary)
            }
        default:
            break
        }
    }
}

// MARK: - KoWebControlBridgeNode

class KoWebControlBridgeNode: KoBridgeNodeProtocol {

    private let ko_handlerNames: Set<String> = [
        "EnableEdgePan", "DidMoveToMainPage", "newTppClose",
        "openVipService", "recharge", "UpdateCoins"
    ]

    func ko_canHandle(name: String) -> Bool {
        return ko_handlerNames.contains(name)
    }

    func ko_handle(name: String, body: Any, context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        switch name {
        case "EnableEdgePan":
            guard let dict = body as? [String: Any],
                  let enable = dict["enable"] as? String,
                  let isLeftEdge = dict["left"] as? String else {
                return
            }
            host.ko_updateEdgePanGesture(enable: enable == "1", type: isLeftEdge == "1")
            if enable == "1" {
                host.ko_evaluateJavaScript("HttpTool.NativeToJs('recharge')", completion: nil)
            }
        case "DidMoveToMainPage":
            host.ko_didMoveToMainPage()
        case "newTppClose":
            host.ko_evaluateJavaScript("newTppClose();", completion: nil)
        case "openVipService":
            host.ko_evaluateJavaScript("openVipService();", completion: nil)
        case "recharge":
            host.ko_evaluateJavaScript("recharge();", completion: nil)
        case "UpdateCoins":
            break
        default:
            break
        }
    }
}

// MARK: - KoPurchaseBridgeNode

class KoPurchaseBridgeNode: KoBridgeNodeProtocol {

    private let ko_handlerNames: Set<String> = [
        "LogPurchase", "OpenAppPurchase"
    ]

    func ko_canHandle(name: String) -> Bool {
        return ko_handlerNames.contains(name)
    }

    func ko_handle(name: String, body: Any, context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        switch name {
        case "LogPurchase":
            guard let dictionary = body as? [String: Any] else {
                return
            }
            host.ko_logPurchase(data: dictionary)
        case "OpenAppPurchase":
            if let dictionary = body as? [String: Any] {
                ko_openInAppPurchase(data: dictionary, context: context, host: host)
            }
        default:
            break
        }
    }

    private func ko_openInAppPurchase(data: [String: Any], context: KoBridgeContext, host: KoBridgeHostProtocol) {
        guard let goodsCode = data["goodsCode"] as? String else {
            return
        }
        host.ko_configureIapLogSink { [weak host] json in
            guard let host = host,
                  let buildScript = context.ko_buildIapLogScript else { return }
            let jsScript = buildScript(json)
            DispatchQueue.main.async {
                host.ko_evaluateJavaScript(jsScript, completion: nil)
            }
        }
        var purchaseParam: [String: String] = [:]
        purchaseParam["goodsCode"] = goodsCode
        purchaseParam["payChannel"] = "IAP"
        purchaseParam["entry"] = (data["paySource"] as? String ?? "")
        purchaseParam["source"] = (data["invitationId"] as? String ?? "")
        KoHUDAdapter.ko_show()
        host.ko_startIapPurchase(parameters: purchaseParam) { status, payload in
            switch status {
            case "success":
                KoHUDAdapter.ko_dismiss()
                if let order = payload as? [String: Any] {
                    context.ko_emitNativeAction?("iapSuccess", 1, "0", order)
                }
            case "failed":
                if let message = payload as? String {
                    KoHUDAdapter.ko_showInfo(withStatus: message)
                } else {
                    KoHUDAdapter.ko_showInfo(withStatus: "Purchase Failed".ko_localized)
                }
            default:
                KoHUDAdapter.ko_dismiss()
            }
        }
    }
}

// MARK: - KoConfigBridgeNode

class KoConfigBridgeNode: KoBridgeNodeProtocol {

    func ko_canHandle(name: String) -> Bool {
        return name == "UpdateLanguage"
    }

    func ko_handle(name: String, body: Any, context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        if let lang = body as? String {
            host.ko_applyLanguageCode(lang)
        }
    }
}

// MARK: - KoNativeActionBridgeNode

class KoNativeActionBridgeNode: KoBridgeNodeProtocol {

    func ko_canHandle(name: String) -> Bool {
        return name == "CallNativeAction"
    }

    func ko_handle(name: String, body: Any, context: KoBridgeContext) {
        guard let jsonString = body as? String,
              let data = jsonString.data(using: .utf8),
              let dict = KoJSONAdapter.ko_toDictFromData(data),
              let action = dict["action"] as? String,
              let param = dict["param"] as? [String: Any]
        else {
            return
        }
        ko_handleWebAction(action: action, param: param, context: context)
    }

    private func ko_handleWebAction(action: String, param: [String: Any], context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        guard let actionId = param["actionId"] as? String else {
            return
        }
        switch action {
        case "saveImage":
            guard let width = param["width"] as? CGFloat,
                  let qrUrl = param["qrUrl"] as? String,
                  let text = param["text"] as? String
            else { return }
            host.ko_saveQrImage(width: width, qrUrl: qrUrl, text: text) { success, error in
                var extra: [String: Any]?
                if let error = error {
                    extra = ["error": error]
                }
                context.ko_emitNativeAction?("saveImage", success ? 1 : 0, actionId, extra)
            }
        case "shareToNotes":
            guard let text = param["text"] as? String else {
                return
            }
            host.ko_shareToNotes(text: text, actionId: actionId)
        case "sendLocalNotification":
            guard let title = param["title"] as? String,
                  let content = param["content"] as? String,
                  let payload = param["payload"] as? String else {
                context.ko_emitNativeAction?(action, 0, actionId, ["error": "Invalid parameters"])
                return
            }
            host.ko_sendLocalNotification(title: title, content: content, payload: payload) { success, error in
                var extra: [String: Any]?
                if let error = error {
                    extra = ["error": error]
                }
                context.ko_emitNativeAction?("sendLocalNotification", success ? 1 : 0, actionId, extra)
            }
        case "silenceLogin":
            ko_handleSilenceLogin(action: action, param: param, context: context)
        case "toCLogout":
            KoStorageAdapter.ko_shared.ko_saveBool(true, forKey: "toC")
            host.ko_clearUserSessionForToC()
        case "isTestFlightInstalled":
            var installed = false
            if let url = URL(string: "itms-beta://") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            context.ko_emitNativeAction?(action, installed ? 1 : 0, actionId, nil)
        case "onPurchase":
            context.ko_emitNativeAction?(action, 1, actionId, nil)
        case "onCreateOrder":
            host.ko_trackCreateOrder()
            context.ko_emitNativeAction?(action, 1, actionId, nil)
        case "isWhatsAppInstalled":
            var installed = false
            if let url = URL(string: "whatsapp://send") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            context.ko_emitNativeAction?(action, installed ? 1 : 0, actionId, nil)
        case "isTelegramInstalled":
            var installed = false
            if let url = URL(string: "tg://resolve") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            context.ko_emitNativeAction?(action, installed ? 1 : 0, actionId, nil)
        default:
            break
        }
    }

    private func ko_handleSilenceLogin(action: String, param: [String: Any], context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        host.ko_runSilenceReLogin { [weak host] data in
            guard let host = host,
                  let handleLogin = context.ko_handleLoginResponse else { return }
            let result = handleLogin(data)
            if result.success {
                if let jsScript = result.jsScript {
                    host.ko_evaluateJavaScript(jsScript, completion: nil)
                }
                KoStorageAdapter.ko_shared.ko_remove(forKey: "toC")
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak host] in
                    guard host != nil else { return }
                    context.ko_emitNativeAction?(action, 1, (param["actionId"] as? String) ?? "", nil)
                }
            } else {
                context.ko_isNetworkAvailable? { available in
                    if available {
                        if let msg = result.message, !msg.isEmpty {
                            host.ko_presentSimpleAlert(message: msg)
                        } else {
                            host.ko_presentSimpleAlert(message: "No Internet Connection".ko_localized)
                        }
                    } else {
                        host.ko_presentNetworkSettingsAlert()
                    }
                    DispatchQueue.main.async {
                        context.ko_emitNativeAction?(action, 0, (param["actionId"] as? String) ?? "", nil)
                    }
                }
            }
        }
    }
}
