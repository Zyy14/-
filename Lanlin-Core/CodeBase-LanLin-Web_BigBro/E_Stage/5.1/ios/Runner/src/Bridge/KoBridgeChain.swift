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
        var resolved = false
        repeat {
            guard cursor < ko_nodes.count else { break }
            let target = ko_nodes[cursor]
            if target.ko_canHandle(name: name) {
                target.ko_handle(name: name, body: body, context: context)
                resolved = true
            }
            cursor += 1
        } while !resolved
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
        if name == "Logout" {
            host.ko_switchToLoginScreen()
            return
        }
        if name == "OpenAppStoreReview" {
            host.ko_presentAppStoreReview()
            return
        }
        if name == "OpenAppSettings" {
            host.ko_presentAppSettings()
            return
        }
        let urlCandidate = ko_extractURL(body)
        if name == "OpenAppBrowser", let url = urlCandidate {
            host.ko_presentSafari(url: url)
            return
        }
        if name == "OpenLink", let url = urlCandidate {
            host.ko_openExternalURL(url: url)
            return
        }
        if name == "OpenInternalWeb", let dictionary = body as? [String: String] {
            host.ko_navigateInternalWeb(data: dictionary)
        }
    }

    /// URL facade
    private func ko_extractURL(_ payload: Any) -> URL? {
        guard let raw = payload as? String else { return nil }
        return URL(string: raw)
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
        if name == "EnableEdgePan" {
            ko_processEdgePan(body, host: host)
            return
        }
        if name == "DidMoveToMainPage" {
            host.ko_didMoveToMainPage()
            return
        }
        if name == "UpdateCoins" {
            return
        }
        ko_invokeJSFunction(name, host: host)
    }

    /// EdgePan handler
    private func ko_processEdgePan(_ body: Any, host: KoBridgeHostProtocol) {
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

    /// JS bridge call
    private func ko_invokeJSFunction(_ name: String, host: KoBridgeHostProtocol) {
        host.ko_evaluateJavaScript(name + "();", completion: nil)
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
        guard let host = context.ko_host,
              let dictionary = body as? [String: Any] else { return }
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
        ko_attachLogRelay(context, host: host)
        var purchaseParam: [String: String] = [:]
        purchaseParam["goodsCode"] = goodsCode
        purchaseParam["payChannel"] = "IAP"
        purchaseParam["entry"] = (data["paySource"] as? String ?? "")
        purchaseParam["source"] = (data["invitationId"] as? String ?? "")
        let resolveOutcome: (String, Any?) -> Void = { status, payload in
            if status == "success" {
                KoHUDAdapter.ko_dismiss()
                if let order = payload as? [String: Any] {
                    context.ko_emitNativeAction?("iapSuccess", 1, "0", order)
                }
            } else if status == "failed" {
                if let message = payload as? String {
                    KoHUDAdapter.ko_showInfo(withStatus: message)
                } else {
                    KoHUDAdapter.ko_showInfo(withStatus: "Purchase Failed".ko_localized)
                }
            } else {
                KoHUDAdapter.ko_dismiss()
            }
        }
        KoHUDAdapter.ko_show()
        host.ko_startIapPurchase(parameters: purchaseParam) { status, payload in
            resolveOutcome(status, payload)
        }
    }

    /// IAP log relay
    private func ko_attachLogRelay(_ context: KoBridgeContext, host: KoBridgeHostProtocol) {
        host.ko_configureIapLogSink { [weak host] json in
            guard let host = host,
                  let buildScript = context.ko_buildIapLogScript else { return }
            let jsScript = buildScript(json)
            DispatchQueue.main.async {
                host.ko_evaluateJavaScript(jsScript, completion: nil)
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
        let raw = body as? String
        let encoded = raw?.data(using: .utf8)
        var payload: [String: Any]?
        if let encoded = encoded {
            payload = KoJSONAdapter.ko_toDictFromData(encoded)
        }
        let action = payload?["action"] as? String
        let param = payload?["param"] as? [String: Any]
        if let action = action, let param = param {
            ko_handleWebAction(action: action, param: param, context: context)
        }
    }

    private func ko_handleWebAction(action: String, param: [String: Any], context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        guard let actionId = param["actionId"] as? String else {
            return
        }
        if action == "saveImage" {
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
            return
        }
        if action == "shareToNotes" {
            guard let text = param["text"] as? String else {
                return
            }
            host.ko_shareToNotes(text: text, actionId: actionId)
            return
        }
        if action == "sendLocalNotification" {
            ko_dispatchLocalNotification(param, context: context)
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
        if action == "isTestFlightInstalled" || action == "isWhatsAppInstalled" || action == "isTelegramInstalled" {
            let installed = ko_probeAppInstalled(action)
            context.ko_emitNativeAction?(action, installed ? 1 : 0, actionId, nil)
            return
        }
        if action == "onPurchase" {
            context.ko_emitNativeAction?(action, 1, actionId, nil)
            return
        }
        if action == "onCreateOrder" {
            host.ko_trackCreateOrder()
            context.ko_emitNativeAction?(action, 1, actionId, nil)
        }
    }

    /// Local notification dispatch
    private func ko_dispatchLocalNotification(_ param: [String: Any], context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        guard let actionId = param["actionId"] as? String else { return }
        guard let title = param["title"] as? String,
              let content = param["content"] as? String,
              let payload = param["payload"] as? String else {
            context.ko_emitNativeAction?("sendLocalNotification", 0, actionId, ["error": "Invalid parameters"])
            return
        }
        host.ko_sendLocalNotification(title: title, content: content, payload: payload) { success, error in
            var extra: [String: Any]?
            if let error = error {
                extra = ["error": error]
            }
            context.ko_emitNativeAction?("sendLocalNotification", success ? 1 : 0, actionId, extra)
        }
    }

    /// App scheme probe
    private func ko_probeAppInstalled(_ action: String) -> Bool {
        var scheme: String?
        if action == "isTestFlightInstalled" {
            scheme = "itms-beta://"
        } else if action == "isWhatsAppInstalled" {
            scheme = "whatsapp://send"
        } else if action == "isTelegramInstalled" {
            scheme = "tg://resolve"
        }
        guard let scheme = scheme, let url = URL(string: scheme) else { return false }
        return UIApplication.shared.canOpenURL(url)
    }

    private func ko_handleSilenceLogin(action: String, param: [String: Any], context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        let actionId = (param["actionId"] as? String) ?? ""
        host.ko_runSilenceReLogin { [weak host] data in
            guard let host = host,
                  let handleLogin = context.ko_handleLoginResponse else { return }
            let result = handleLogin(data)
            guard result.success else {
                context.ko_isNetworkAvailable? { available in
                    if !available {
                        host.ko_presentNetworkSettingsAlert()
                    } else if let msg = result.message, !msg.isEmpty {
                        host.ko_presentSimpleAlert(message: msg)
                    } else {
                        host.ko_presentSimpleAlert(message: "No Internet Connection".ko_localized)
                    }
                    DispatchQueue.main.async {
                        context.ko_emitNativeAction?(action, 0, actionId, nil)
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
                context.ko_emitNativeAction?(action, 1, actionId, nil)
            }
        }
    }
}
