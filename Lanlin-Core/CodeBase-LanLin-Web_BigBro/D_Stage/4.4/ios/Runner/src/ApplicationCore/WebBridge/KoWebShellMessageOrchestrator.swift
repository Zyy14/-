//
//  KoWebShellMessageOrchestrator.swift
//  Runner
//
//  Web 主壳 H5 消息与 CallNativeAction 编排（原 KoWebViewController 内核心分支逻辑）。
//

import Foundation
import UIKit
import SVProgressHUD

// MARK: - IAP 购买参数构造器

private struct KoIapParamBuilder {
    private var ko_params: [String: String] = [:]

    func ko_withGoodsCode(_ code: String) -> KoIapParamBuilder {
        var b = self; b.ko_params["goodsCode"] = code; return b
    }
    func ko_withPayChannel(_ channel: String) -> KoIapParamBuilder {
        var b = self; b.ko_params["payChannel"] = channel; return b
    }
    func ko_withEntry(_ entry: String) -> KoIapParamBuilder {
        var b = self; b.ko_params["entry"] = entry; return b
    }
    func ko_withSource(_ source: String) -> KoIapParamBuilder {
        var b = self; b.ko_params["source"] = source; return b
    }
    func ko_build() -> [String: String] { return ko_params }
}

public class KoWebShellMessageOrchestrator {

    private weak var ko_host: KoWebBridgeHostSurfacePort?
    private let ko_webPresentation: KoWebPresentationDrivingPort
    private let ko_webViewModel: KoWebViewModel

    /// 消息名 → 执行闭包 注册表
    private lazy var ko_messageHandlerMap: [String: (Any, KoWebBridgeHostSurfacePort) -> Void] = self.ko_buildMessageHandlerMap()

    public init(
        host: KoWebBridgeHostSurfacePort,
        webPresentation: KoWebPresentationDrivingPort,
        webViewModel: KoWebViewModel
    ) {
        self.ko_host = host
        self.ko_webPresentation = webPresentation
        self.ko_webViewModel = webViewModel
    }

    /// 构建消息处理注册表（命令模式，替代 switch 分支）
    private func ko_buildMessageHandlerMap() -> [String: (Any, KoWebBridgeHostSurfacePort) -> Void] {
        
        var map: [String: (Any, KoWebBridgeHostSurfacePort) -> Void] = [:]

        map["EnableEdgePan"] = { body, host in
            guard let dict = body as? [String: Any],
                  let enable = dict["enable"] as? String,
                  let isLeftEdge = dict["left"] as? String else { return }
            host.ko_updateEdgePanForBridge(enable: enable == "1", leftEdge: isLeftEdge == "1")
            if enable == "1" {
                host.ko_evaluateJavaScriptForBridge("HttpTool.NativeToJs('recharge')", completion: nil)
            }
        }

        map["DidMoveToMainPage"] = { _, host in
            host.ko_performDidMoveToMainPageSequenceForBridge()
        }

        let jsPassthroughPairs: [(String, String)] = [
            ("newTppClose", "newTppClose();"),
            ("openVipService", "openVipService();"),
            ("recharge", "recharge();"),
        ]
        jsPassthroughPairs.forEach { name, script in
            map[name] = { _, host in
                host.ko_evaluateJavaScriptForBridge(script, completion: nil)
            }
        }

        map["Logout"] = { _, host in
            host.ko_switchToLoginScreenForBridge()
        }

        map["OpenAppBrowser"] = { body, host in
            guard let urlStr = body as? String, let url = URL(string: urlStr) else { return }
            host.ko_presentSafariForBridge(url: url)
        }

        map["OpenLink"] = { body, host in
            guard let urlStr = body as? String, let url = URL(string: urlStr) else { return }
            host.ko_openExternalURLForBridge(url: url)
        }

        map["LogPurchase"] = { [weak self] body, _ in
            guard let dict = body as? [String: Any] else { return }
            self?.ko_webViewModel.ko_logPurchase(data: dict)
        }

        map["OpenAppStoreReview"] = { _, host in host.ko_presentAppStoreReviewForBridge() }
        map["OpenAppSettings"] = { _, host in host.ko_presentAppSettingsForBridge() }

        map["OpenInternalWeb"] = { body, host in
            guard let dict = body as? [String: String] else { return }
            host.ko_navigateInternalWebForBridge(data: dict)
        }

        map["UpdateLanguage"] = { [weak self] body, _ in
            guard let lang = body as? String else { return }
            self?.ko_webPresentation.ko_applyWebLanguageCode(lang)
        }

        map["CallNativeAction"] = { [weak self] body, _ in
            guard let jsonString = body as? String,
                  let data = jsonString.data(using: .utf8),
                  let dict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let action = dict["action"] as? String,
                  let param = dict["param"] as? [String: Any] else { return }
            self?.ko_handleWebAction(action: action, param: param)
        }

        return map
    }

    public func ko_handleScriptMessage(name: String, body: Any) {
        guard let host = ko_host else { return }
        ko_messageHandlerMap[name]?(body, host)
    }

    // MARK: - CallNativeAction 处理（观察者注册表模式）

    private func ko_handleWebAction(action: String, param: [String: Any]) {
        
        guard let host = ko_host else { return }
        guard let actionId = param["actionId"] as? String else { return }

        let appSchemeChecks: [String: String] = [
            "isTestFlightInstalled": "itms-beta://",
            "isWhatsAppInstalled": "whatsapp://send",
            "isTelegramInstalled": "tg://resolve",
        ]

        if let scheme = appSchemeChecks[action] {
            let installed = URL(string: scheme).map { UIApplication.shared.canOpenURL($0) } ?? false
            host.ko_emitNativeActionJavaScriptForBridge(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
            return
        }

        ko_dispatchStructuredAction(action: action, param: param, actionId: actionId, host: host)
    }

    /// 处理结构化 action（非 scheme 检测类）
    private func ko_dispatchStructuredAction(action: String, param: [String: Any], actionId: String, host: KoWebBridgeHostSurfacePort) {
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
            ko_routeLocalNotification(param: param, action: action, actionId: actionId, host: host)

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

    /// 本地通知参数校验与路由
    private func ko_routeLocalNotification(param: [String: Any], action: String, actionId: String, host: KoWebBridgeHostSurfacePort) {
        guard let title = param["title"] as? String,
              let content = param["content"] as? String,
              let payload = param["payload"] as? String else {
            host.ko_emitNativeActionJavaScriptForBridge(action: action, code: 0, actionId: actionId, extraData: ["error": "Invalid parameters"])
            return
        }
        host.ko_runLocalNotificationBridgeFlow(title: title, content: content, payload: payload, actionId: actionId)
    }

    // MARK: - 静默登录（路径分离模式）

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
        let resolvedActionId = (param["actionId"] as? String) ?? ""

        guard result.success else {
            ko_handleLoginFailure(message: result.message, action: action, actionId: resolvedActionId, host: host)
            return
        }
        ko_handleLoginSuccess(jsScript: result.jsScript, action: action, actionId: resolvedActionId, host: host)
    }

    /// 登录成功路径
    private func ko_handleLoginSuccess(jsScript: String?, action: String, actionId: String, host: KoWebBridgeHostSurfacePort) {
        jsScript.map { host.ko_evaluateJavaScriptForBridge($0, completion: nil) }
        UserDefaults.standard.removeObject(forKey: "toC")
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak host] in
            host?.ko_emitNativeActionJavaScriptForBridge(action: action, code: 1, actionId: actionId, extraData: nil)
        }
    }

    /// 登录失败路径（网络感知分支）
    private func ko_handleLoginFailure(message: String?, action: String, actionId: String, host: KoWebBridgeHostSurfacePort) {
        ko_webViewModel.ko_isNetworkAvailable { [weak self] available in
            guard self != nil else { return }
            if available {
                let msg = message.flatMap { $0.isEmpty ? nil : $0 } ?? "No Internet Connection".ko_localized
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
