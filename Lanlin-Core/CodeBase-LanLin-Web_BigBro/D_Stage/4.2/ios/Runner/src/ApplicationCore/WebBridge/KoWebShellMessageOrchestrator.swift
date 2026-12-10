//
//  KoWebShellMessageOrchestrator.swift
//  Runner
//
//  Web 主壳 H5 消息与 CallNativeAction 编排（原 KoWebViewController 内核心分支逻辑）。
//

import Foundation
import UIKit
import SVProgressHUD

/// IAP 购买参数构建器
private struct KoIapParamBuilder {
    private var ko_params: [String: String] = [:]

    mutating func ko_setGoodsCode(_ code: String) {
        ko_params["goodsCode"] = code
        ko_params["payChannel"] = "IAP"
    }

    mutating func ko_setEntry(_ entry: String) {
        ko_params["entry"] = entry
    }

    mutating func ko_setSource(_ source: String) {
        ko_params["source"] = source
    }

    func ko_build() -> [String: String] {
        return ko_params
    }
}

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

        let jsEvalHandlers: [String: String] = [
            "newTppClose": "newTppClose();",
            "openVipService": "openVipService();",
            "recharge": "recharge();"
        ]

        if let jsCode = jsEvalHandlers[name] {
            host.ko_evaluateJavaScriptForBridge(jsCode, completion: nil)
            return
        }

        ko_dispatchSimpleMessage(name: name, body: body, host: host)
    }

    /// 分发非 JS 直评类消息
    private func ko_dispatchSimpleMessage(name: String, body: Any, host: KoWebBridgeHostSurfacePort) {
        switch name {
        case "EnableEdgePan":
            ko_applyEdgePan(body: body, host: host)
        case "DidMoveToMainPage":
            host.ko_performDidMoveToMainPageSequenceForBridge()
        case "Logout":
            host.ko_switchToLoginScreenForBridge()
        case "OpenAppBrowser":
            (body as? String).flatMap { URL(string: $0) }.map { host.ko_presentSafariForBridge(url: $0) }
        case "OpenLink":
            (body as? String).flatMap { URL(string: $0) }.map { host.ko_openExternalURLForBridge(url: $0) }
        case "LogPurchase":
            if let dict = body as? [String: Any] {
                ko_webViewModel.ko_logPurchase(data: dict)
            }
        case "OpenAppStoreReview":
            host.ko_presentAppStoreReviewForBridge()
        case "OpenAppSettings":
            host.ko_presentAppSettingsForBridge()
        case "OpenInternalWeb":
            if let dict = body as? [String: String] {
                host.ko_navigateInternalWebForBridge(data: dict)
            }
        case "UpdateLanguage":
            if let lang = body as? String {
                ko_webPresentation.ko_applyWebLanguageCode(lang)
            }
        case "CallNativeAction":
            ko_parseAndRouteNativeAction(body: body)
        case "OpenAppPurchase":
            if let dict = body as? [String: Any] {
                ko_openInAppPurchase(data: dict)
            }
        default:
            break
        }
    }

    /// EnableEdgePan 消息处理
    private func ko_applyEdgePan(body: Any, host: KoWebBridgeHostSurfacePort) {
        guard let dict = body as? [String: Any],
              let enable = dict["enable"] as? String,
              let isLeftEdge = dict["left"] as? String else { return }
        host.ko_updateEdgePanForBridge(enable: enable == "1", leftEdge: isLeftEdge == "1")
        if enable == "1" {
            host.ko_evaluateJavaScriptForBridge("HttpTool.NativeToJs('recharge')", completion: nil)
        }
    }

    /// 解析 CallNativeAction JSON 并路由
    private func ko_parseAndRouteNativeAction(body: Any) {
        guard let jsonString = body as? String,
              let data = jsonString.data(using: .utf8),
              let dict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let action = dict["action"] as? String,
              let param = dict["param"] as? [String: Any]
        else { return }
        ko_handleWebAction(action: action, param: param)
    }
    private func ko_handleWebAction(action: String, param: [String: Any]) {
        guard let host = ko_host else { return }
        guard let actionId = param["actionId"] as? String else { return }

        let appCheckSchemes: [String: String] = [
            "isTestFlightInstalled": "itms-beta://",
            "isWhatsAppInstalled": "whatsapp://send",
            "isTelegramInstalled": "tg://resolve"
        ]

        if let scheme = appCheckSchemes[action] {
            let installed = URL(string: scheme).map { UIApplication.shared.canOpenURL($0) } ?? false
            host.ko_emitNativeActionJavaScriptForBridge(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
            return
        }

        ko_dispatchComplexNativeAction(action: action, param: param, actionId: actionId, host: host)
    }

    /// 处理需要复杂逻辑的 native action
    private func ko_dispatchComplexNativeAction(action: String, param: [String: Any], actionId: String, host: KoWebBridgeHostSurfacePort) {
        switch action {
        case "saveImage":
            guard let width = param["width"] as? CGFloat,
                  let qrUrl = param["qrUrl"] as? String,
                  let text = param["text"] as? String else { return }
            host.ko_runSaveQrImageBridgeFlow(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
        case "shareToNotes":
            guard let text = param["text"] as? String else { return }
            host.ko_runShareToNotesBridgeFlow(text: text, actionId: actionId)
        case "sendLocalNotification":
            ko_routeLocalNotification(action: action, param: param, actionId: actionId, host: host)
        case "silenceLogin":
            ko_handleSilenceLogin(action: action, param: param)
        case "toCLogout":
            UserDefaults.standard.set(true, forKey: "toC")
            ko_webPresentation.ko_clearUserSessionForToC()
        case "onPurchase":
            host.ko_emitNativeActionJavaScriptForBridge(action: action, code: 1, actionId: actionId, extraData: nil)
        case "onCreateOrder":
            ko_webPresentation.ko_trackCreateOrderAnalyticsEvent()
            host.ko_emitNativeActionJavaScriptForBridge(action: action, code: 1, actionId: actionId, extraData: nil)
        default:
            break
        }
    }

    /// sendLocalNotification 参数校验与分发
    private func ko_routeLocalNotification(action: String, param: [String: Any], actionId: String, host: KoWebBridgeHostSurfacePort) {
        let title = param["title"] as? String
        let content = param["content"] as? String
        let payload = param["payload"] as? String
        let allValid = [title, content, payload].allSatisfy { $0 != nil }
        guard allValid else {
            host.ko_emitNativeActionJavaScriptForBridge(action: action, code: 0, actionId: actionId, extraData: ["error": "Invalid parameters"])
            return
        }
        host.ko_runLocalNotificationBridgeFlow(title: title!, content: content!, payload: payload!, actionId: actionId)
    }
    private func ko_openInAppPurchase(data: [String: Any]) {
        guard let host = ko_host else { return }
        guard let goodsCode = data["goodsCode"] as? String else { return }

        ko_webPresentation.ko_configureIapOrderJsonSink { [weak self] json in
            guard let self = self else { return }
            let jsScript = self.ko_webViewModel.ko_buildIapLogScript(json: json)
            DispatchQueue.main.async {
                host.ko_evaluateJavaScriptForBridge(jsScript, completion: nil)
            }
        }

        var builder = KoIapParamBuilder()
        builder.ko_setGoodsCode(goodsCode)
        builder.ko_setEntry(data["paySource"] as? String ?? "")
        builder.ko_setSource(data["invitationId"] as? String ?? "")
        let purchaseParam = builder.ko_build()

        SVProgressHUD.show()
        ko_webPresentation.ko_startIapPurchase(parameters: purchaseParam) { [weak self] status, payload in
            guard let self = self else { return }
            self.ko_applyIapPurchaseResult(status: status, payload: payload, host: host)
        }
    }

    /// IAP 购买结果状态应用
    private func ko_applyIapPurchaseResult(status: String, payload: Any?, host: KoWebBridgeHostSurfacePort) {
        let handlers: [String: () -> Void] = [
            "success": {
                SVProgressHUD.dismiss()
                if let order = payload as? [String: Any] {
                    host.ko_emitNativeActionJavaScriptForBridge(
                        action: "iapSuccess",
                        code: 1,
                        actionId: "0",
                        extraData: order
                    )
                }
            },
            "failed": {
                let msg = (payload as? String) ?? "Purchase failed".ko_localized
                SVProgressHUD.showInfo(withStatus: msg)
            }
        ]

        if let handler = handlers[status] {
            handler()
        } else {
            SVProgressHUD.dismiss()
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
        let actionId = (param["actionId"] as? String) ?? ""

        guard result.success else {
            ko_resolveLoginFailure(result: result, action: action, actionId: actionId, host: host)
            return
        }

        result.jsScript.map { host.ko_evaluateJavaScriptForBridge($0, completion: nil) }
        UserDefaults.standard.removeObject(forKey: "toC")
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak host] in
            host?.ko_emitNativeActionJavaScriptForBridge(action: action, code: 1, actionId: actionId, extraData: nil)
        }
    }

    /// 登录失败后的网络判断与提示分发
    private func ko_resolveLoginFailure(result: (success: Bool, message: String?, jsScript: String?), action: String, actionId: String, host: KoWebBridgeHostSurfacePort) {
        ko_webViewModel.ko_isNetworkAvailable { [weak self] available in
            guard self != nil else { return }
            if available {
                let msg = (result.message?.isEmpty == false) ? result.message! : "No Internet Connection".ko_localized
                host.ko_presentSimpleAlertForBridge(message: msg)
            } else {
                host.ko_presentNetworkSettingsAlertForBridge()
            }
            DispatchQueue.main.async {
                host.ko_emitNativeActionJavaScriptForBridge(action: action, code: 0, actionId: actionId, extraData: nil)
            }
        }
    }
}
