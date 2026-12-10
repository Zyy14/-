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
        var cursor = 0
        while cursor < ko_nodes.count {
            let node = ko_nodes[cursor]
            cursor += 1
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
        if name == "OpenAppBrowser" || name == "OpenLink" {
            guard let urlStr = body as? String, let url = URL(string: urlStr) else { return }
            if name == "OpenAppBrowser" {
                host.ko_presentSafari(url: url)
            } else {
                host.ko_openExternalURL(url: url)
            }
            return
        }
        if name == "OpenInternalWeb" {
            if let dictionary = body as? [String: String] {
                host.ko_navigateInternalWeb(data: dictionary)
            }
            return
        }
        if name == "Logout" {
            host.ko_switchToLoginScreen()
        } else if name == "OpenAppStoreReview" {
            host.ko_presentAppStoreReview()
        } else if name == "OpenAppSettings" {
            host.ko_presentAppSettings()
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
        let passthrough: [String: String] = [
            "newTppClose": "newTppClose();",
            "openVipService": "openVipService();",
            "recharge": "recharge();"
        ]
        if let script = passthrough[name] {
            host.ko_evaluateJavaScript(script, completion: nil)
            return
        }
        if name == "DidMoveToMainPage" {
            host.ko_didMoveToMainPage()
            return
        }
        if name == "EnableEdgePan" {
            guard let dict = body as? [String: Any],
                  let enable = dict["enable"] as? String,
                  let isLeftEdge = dict["left"] as? String else {
                return
            }
            host.ko_updateEdgePanGesture(enable: enable == "1", type: isLeftEdge == "1")
            if enable == "1" {
                host.ko_evaluateJavaScript("HttpTool.NativeToJs('recharge')", completion: nil)
            }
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
        let purchaseParam: [String: String] = [
            "goodsCode": goodsCode,
            "payChannel": "IAP",
            "entry": (data["paySource"] as? String ?? ""),
            "source": (data["invitationId"] as? String ?? "")
        ]
        host.ko_configureIapLogSink { [weak host] json in
            guard let host = host,
                  let buildScript = context.ko_buildIapLogScript else { return }
            let jsScript = buildScript(json)
            DispatchQueue.main.async {
                host.ko_evaluateJavaScript(jsScript, completion: nil)
            }
        }
        KoHUDAdapter.ko_show()
        host.ko_startIapPurchase(parameters: purchaseParam) { status, payload in
            if status == "success" {
                KoHUDAdapter.ko_dismiss()
                if let order = payload as? [String: Any] {
                    context.ko_emitNativeAction?("iapSuccess", 1, "0", order)
                }
                return
            }
            if status == "failed" {
                let message = (payload as? String) ?? "Purchase Failed".ko_localized
                KoHUDAdapter.ko_showInfo(withStatus: message)
                return
            }
            KoHUDAdapter.ko_dismiss()
        }
    }
}

// MARK: - KoConfigBridgeNode

class KoConfigBridgeNode: KoBridgeNodeProtocol {

    func ko_canHandle(name: String) -> Bool {
        return name == "UpdateLanguage"
    }

    func ko_handle(name: String, body: Any, context: KoBridgeContext) {
        guard let host = context.ko_host, let lang = body as? String else { return }
        host.ko_applyLanguageCode(lang)
    }
}

// MARK: - KoNativeActionBridgeNode

class KoNativeActionBridgeNode: KoBridgeNodeProtocol {

    func ko_canHandle(name: String) -> Bool {
        return name == "CallNativeAction"
    }

    func ko_handle(name: String, body: Any, context: KoBridgeContext) {
        guard let decoded = ko_decodeAction(from: body) else { return }
        ko_handleWebAction(action: decoded.action, param: decoded.param, context: context)
    }

    // decode the CallNativeAction JSON envelope into an action name and its parameters
    private func ko_decodeAction(from body: Any) -> (action: String, param: [String: Any])? {
        guard let jsonString = body as? String,
              let data = jsonString.data(using: .utf8),
              let dict = KoJSONAdapter.ko_toDictFromData(data) else {
            return nil
        }
        guard let action = dict["action"] as? String,
              let param = dict["param"] as? [String: Any] else {
            return nil
        }
        return (action, param)
    }

    private func ko_handleWebAction(action: String, param: [String: Any], context: KoBridgeContext) {
        guard let host = context.ko_host, (param["actionId"] as? String) != nil else {
            return
        }
        if action == "silenceLogin" {
            ko_handleSilenceLogin(action: action, param: param, context: context)
            return
        }
        if action == "toCLogout" {
            KoStorageAdapter.ko_shared.ko_saveBool(true, forKey: "toC")
            host.ko_clearUserSessionForToC()
            return
        }
        var envelope = param
        envelope["action"] = action
        if ko_serveDeviceQuery(context, payload: envelope) { return }
        ko_serveContentAction(context, payload: envelope)
    }

    // answer synchronous capability probes and purchase acknowledgements
    private func ko_serveDeviceQuery(_ context: KoBridgeContext, payload: [String: Any]) -> Bool {
        guard let action = payload["action"] as? String,
              let actionId = payload["actionId"] as? String else { return false }
        if action == "isTestFlightInstalled" {
            context.ko_emitNativeAction?(action, ko_canOpenScheme("itms-beta://") ? 1 : 0, actionId, nil)
            return true
        }
        if action == "isWhatsAppInstalled" {
            context.ko_emitNativeAction?(action, ko_canOpenScheme("whatsapp://send") ? 1 : 0, actionId, nil)
            return true
        }
        if action == "isTelegramInstalled" {
            context.ko_emitNativeAction?(action, ko_canOpenScheme("tg://resolve") ? 1 : 0, actionId, nil)
            return true
        }
        if action == "onPurchase" {
            context.ko_emitNativeAction?(action, 1, actionId, nil)
            return true
        }
        if action == "onCreateOrder" {
            context.ko_host?.ko_trackCreateOrder()
            context.ko_emitNativeAction?(action, 1, actionId, nil)
            return true
        }
        return false
    }

    // probe whether the system is able to open the given URL scheme
    private func ko_canOpenScheme(_ scheme: String) -> Bool {
        guard let url = URL(string: scheme) else { return false }
        return UIApplication.shared.canOpenURL(url)
    }

    // carry out content, sharing and notification actions that report back via callbacks
    private func ko_serveContentAction(_ context: KoBridgeContext, payload: [String: Any]) {
        guard let host = context.ko_host,
              let action = payload["action"] as? String,
              let actionId = payload["actionId"] as? String else { return }
        if action == "saveImage" {
            guard let width = payload["width"] as? CGFloat,
                  let qrUrl = payload["qrUrl"] as? String,
                  let text = payload["text"] as? String else { return }
            host.ko_saveQrImage(width: width, qrUrl: qrUrl, text: text) { success, error in
                var extra: [String: Any]?
                if let error = error {
                    extra = ["error": error]
                }
                context.ko_emitNativeAction?("saveImage", success ? 1 : 0, actionId, extra)
            }
            return
        }
        if action == "shareToNotes" {
            if let text = payload["text"] as? String {
                host.ko_shareToNotes(text: text, actionId: actionId)
            }
            return
        }
        if action == "sendLocalNotification" {
            guard let title = payload["title"] as? String,
                  let content = payload["content"] as? String,
                  let notifPayload = payload["payload"] as? String else {
                context.ko_emitNativeAction?(action, 0, actionId, ["error": "Invalid parameters"])
                return
            }
            host.ko_sendLocalNotification(title: title, content: content, payload: notifPayload) { success, error in
                var extra: [String: Any]?
                if let error = error {
                    extra = ["error": error]
                }
                context.ko_emitNativeAction?("sendLocalNotification", success ? 1 : 0, actionId, extra)
            }
        }
    }

    private func ko_handleSilenceLogin(action: String, param: [String: Any], context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        host.ko_runSilenceReLogin { [weak host] data in
            guard let host = host,
                  let handleLogin = context.ko_handleLoginResponse else { return }
            let result = handleLogin(data)
            let ackId = (param["actionId"] as? String) ?? ""
            guard result.success else {
                context.ko_isNetworkAvailable? { available in
                    if available {
                        let fallback = "No Internet Connection".ko_localized
                        let message = (result.message.flatMap { $0.isEmpty ? nil : $0 }) ?? fallback
                        host.ko_presentSimpleAlert(message: message)
                    } else {
                        host.ko_presentNetworkSettingsAlert()
                    }
                    DispatchQueue.main.async {
                        context.ko_emitNativeAction?(action, 0, ackId, nil)
                    }
                }
                return
            }
            if let jsScript = result.jsScript {
                host.ko_evaluateJavaScript(jsScript, completion: nil)
            }
            KoStorageAdapter.ko_shared.ko_remove(forKey: "toC")
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak host] in
                guard host != nil else { return }
                context.ko_emitNativeAction?(action, 1, ackId, nil)
            }
        }
    }
}
