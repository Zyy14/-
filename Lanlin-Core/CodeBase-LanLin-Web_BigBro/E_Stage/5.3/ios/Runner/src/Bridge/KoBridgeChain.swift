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
        var iterator = ko_nodes.makeIterator()
        while let node = iterator.next() {
            guard node.ko_canHandle(name: name) else { continue }
            node.ko_handle(name: name, body: body, context: context)
            return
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
        var command: (() -> Void)?
        if name == "Logout" {
            command = { host.ko_switchToLoginScreen() }
        } else if name == "OpenAppStoreReview" {
            command = { host.ko_presentAppStoreReview() }
        } else if name == "OpenAppSettings" {
            command = { host.ko_presentAppSettings() }
        } else if name == "OpenInternalWeb" {
            if let dictionary = body as? [String: String] {
                command = { host.ko_navigateInternalWeb(data: dictionary) }
            }
        } else if name == "OpenAppBrowser" {
            if let url = (body as? String).flatMap({ URL(string: $0) }) {
                command = { host.ko_presentSafari(url: url) }
            }
        } else if name == "OpenLink" {
            if let url = (body as? String).flatMap({ URL(string: $0) }) {
                command = { host.ko_openExternalURL(url: url) }
            }
        }
        command?()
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
        var pendingScript: String?
        switch name {
        case "EnableEdgePan":
            guard let dict = body as? [String: Any],
                  let enable = dict["enable"] as? String,
                  let isLeftEdge = dict["left"] as? String else {
                return
            }
            let turnedOn = enable == "1"
            host.ko_updateEdgePanGesture(enable: turnedOn, type: isLeftEdge == "1")
            pendingScript = turnedOn ? "HttpTool.NativeToJs('recharge')" : nil
        case "DidMoveToMainPage":
            host.ko_didMoveToMainPage()
        case "newTppClose":
            pendingScript = "newTppClose();"
        case "openVipService":
            pendingScript = "openVipService();"
        case "recharge":
            pendingScript = "recharge();"
        default:
            break
        }
        if let script = pendingScript {
            host.ko_evaluateJavaScript(script, completion: nil)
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
        guard let host = context.ko_host, let dictionary = body as? [String: Any] else {
            return
        }
        if name == "LogPurchase" {
            host.ko_logPurchase(data: dictionary)
        } else if name == "OpenAppPurchase" {
            ko_openInAppPurchase(data: dictionary, context: context, host: host)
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
        let purchaseParam: [String: String] = [
            "goodsCode": goodsCode,
            "payChannel": "IAP",
            "entry": (data["paySource"] as? String ?? ""),
            "source": (data["invitationId"] as? String ?? "")
        ]
        KoHUDAdapter.ko_show()
        host.ko_startIapPurchase(parameters: purchaseParam) { status, payload in
            if status == "failed" {
                KoHUDAdapter.ko_showInfo(withStatus: (payload as? String) ?? "Purchase Failed".ko_localized)
                return
            }
            KoHUDAdapter.ko_dismiss()
            if status == "success", let order = payload as? [String: Any] {
                context.ko_emitNativeAction?("iapSuccess", 1, "0", order)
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
        guard let lang = body as? String else { return }
        context.ko_host?.ko_applyLanguageCode(lang)
    }
}

// MARK: - KoNativeActionBridgeNode

class KoNativeActionBridgeNode: KoBridgeNodeProtocol {

    func ko_canHandle(name: String) -> Bool {
        return name == "CallNativeAction"
    }

    func ko_handle(name: String, body: Any, context: KoBridgeContext) {
        let payload = ko_parseActionPayload(body)
        guard let action = payload?["action"] as? String,
              let param = payload?["param"] as? [String: Any] else {
            return
        }
        ko_handleWebAction(action: action, param: param, context: context)
    }

    // Turns the raw JSON string body into a dictionary, nil when decoding fails.
    private func ko_parseActionPayload(_ body: Any) -> [String: Any]? {
        guard let jsonString = body as? String,
              let data = jsonString.data(using: .utf8) else {
            return nil
        }
        return KoJSONAdapter.ko_toDictFromData(data)
    }

    private func ko_handleWebAction(action: String, param: [String: Any], context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        guard let actionId = param["actionId"] as? String else {
            return
        }
        let probe: (String) -> Int = { scheme in
            guard let url = URL(string: scheme) else { return 0 }
            return UIApplication.shared.canOpenURL(url) ? 1 : 0
        }
        switch action {
        case "saveImage":
            guard let width = param["width"] as? CGFloat,
                  let qrUrl = param["qrUrl"] as? String,
                  let text = param["text"] as? String else {
                return
            }
            host.ko_saveQrImage(width: width, qrUrl: qrUrl, text: text) { success, error in
                context.ko_emitNativeAction?("saveImage", success ? 1 : 0, actionId, error.map { ["error": $0] })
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
                context.ko_emitNativeAction?("sendLocalNotification", success ? 1 : 0, actionId, error.map { ["error": $0] })
            }
        case "silenceLogin":
            ko_handleSilenceLogin(action: action, param: param, context: context)
        case "toCLogout":
            KoStorageAdapter.ko_shared.ko_saveBool(true, forKey: "toC")
            host.ko_clearUserSessionForToC()
        case "onPurchase":
            context.ko_emitNativeAction?(action, 1, actionId, nil)
        case "onCreateOrder":
            host.ko_trackCreateOrder()
            context.ko_emitNativeAction?(action, 1, actionId, nil)
        case "isTestFlightInstalled":
            context.ko_emitNativeAction?(action, probe("itms-beta://"), actionId, nil)
        case "isWhatsAppInstalled":
            context.ko_emitNativeAction?(action, probe("whatsapp://send"), actionId, nil)
        case "isTelegramInstalled":
            context.ko_emitNativeAction?(action, probe("tg://resolve"), actionId, nil)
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
                result.jsScript.map { host.ko_evaluateJavaScript($0, completion: nil) }
                KoStorageAdapter.ko_shared.ko_remove(forKey: "toC")
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak host] in
                    guard host != nil else { return }
                    context.ko_emitNativeAction?(action, 1, (param["actionId"] as? String) ?? "", nil)
                }
            } else {
                context.ko_isNetworkAvailable? { available in
                    if available {
                        let alertText: String
                        if let msg = result.message, !msg.isEmpty {
                            alertText = msg
                        } else {
                            alertText = "No Internet Connection".ko_localized
                        }
                        host.ko_presentSimpleAlert(message: alertText)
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
