//
//  KoWebShellMessageOrchestrator.swift
//  Runner
//
//  Web 主壳 H5 消息与 CallNativeAction 编排（原 KoWebViewController 内核心分支逻辑）。
//

import Foundation
import UIKit
import SVProgressHUD

// MARK: - 消息处理上下文

private struct KoScriptMessageContext {
    let name: String
    let body: Any
    let host: KoWebBridgeHostSurfacePort
}

private struct KoNativeActionContext {
    let action: String
    let param: [String: Any]
    let actionId: String
    let host: KoWebBridgeHostSurfacePort
}

public class KoWebShellMessageOrchestrator {

    private weak var ko_host: KoWebBridgeHostSurfacePort?
    private let ko_webPresentation: KoWebPresentationDrivingPort
    private let ko_webViewModel: KoWebViewModel

    /// App scheme 检测映射表：action → URL scheme
    private let ko_appSchemeTable: [String: String] = [
        "isTestFlightInstalled": "itms-beta://",
        "isWhatsAppInstalled": "whatsapp://send",
        "isTelegramInstalled": "tg://resolve"
    ]

    public init(
        host: KoWebBridgeHostSurfacePort,
        webPresentation: KoWebPresentationDrivingPort,
        webViewModel: KoWebViewModel
    ) {
        self.ko_host = host
        self.ko_webPresentation = webPresentation
        self.ko_webViewModel = webViewModel
    }

    // MARK: - 公开入口

    public func ko_handleScriptMessage(name: String, body: Any) {
        guard let host = ko_host else { return }
        let ctx = KoScriptMessageContext(name: name, body: body, host: host)
        ko_dispatchScriptMessage(ctx)
    }

    // MARK: - 消息事件驱动分发

    /// 事件驱动：将消息名映射到对应的处理闭包队列
    private func ko_dispatchScriptMessage(_ ctx: KoScriptMessageContext) {
        if ko_tryHandleEdgePan(ctx) { return }
        if ko_tryHandleSimpleJsEcho(ctx) { return }
        if ko_tryHandleNavigation(ctx) { return }
        if ko_tryHandleSystemBridge(ctx) { return }
        if ko_tryHandleCallNativeAction(ctx) { return }
        if ko_tryHandlePurchaseEntry(ctx) { return }
    }

    /// A1: 侧滑手势 - 双步骤状态驱动
    private func ko_tryHandleEdgePan(_ ctx: KoScriptMessageContext) -> Bool {
        guard ctx.name == "EnableEdgePan" else { return false }
        guard let dict = ctx.body as? [String: Any],
              let enable = dict["enable"] as? String,
              let isLeftEdge = dict["left"] as? String else { return true }
        let enableFlag = enable == "1"
        ctx.host.ko_updateEdgePanForBridge(enable: enableFlag, leftEdge: isLeftEdge == "1")
        if enableFlag {
            ctx.host.ko_evaluateJavaScriptForBridge("HttpTool.NativeToJs('recharge')", completion: nil)
        }
        return true
    }

    /// E2: JS 回声消息 - 函数式映射表驱动
    private func ko_tryHandleSimpleJsEcho(_ ctx: KoScriptMessageContext) -> Bool {
        let echoTable: [String: String] = [
            "newTppClose": "newTppClose();",
            "openVipService": "openVipService();",
            "recharge": "recharge();"
        ]
        guard let script = echoTable[ctx.name] else { return false }
        ctx.host.ko_evaluateJavaScriptForBridge(script, completion: nil)
        return true
    }

    /// A1: 页面导航类消息 - 决策树处理
    private func ko_tryHandleNavigation(_ ctx: KoScriptMessageContext) -> Bool {
        switch ctx.name {
        case "DidMoveToMainPage":
            ctx.host.ko_performDidMoveToMainPageSequenceForBridge()
        case "OpenAppBrowser":
            guard let urlStr = ctx.body as? String, let url = URL(string: urlStr) else { return true }
            ctx.host.ko_presentSafariForBridge(url: url)
        case "OpenLink":
            guard let urlStr = ctx.body as? String, let url = URL(string: urlStr) else { return true }
            ctx.host.ko_openExternalURLForBridge(url: url)
        case "OpenInternalWeb":
            if let dictionary = ctx.body as? [String: String] {
                ctx.host.ko_navigateInternalWebForBridge(data: dictionary)
            }
        default:
            return false
        }
        return true
    }

    /// B3: 系统级桥接消息 - 多步骤阶段处理
    private func ko_tryHandleSystemBridge(_ ctx: KoScriptMessageContext) -> Bool {
        switch ctx.name {
        case "Logout":
            ctx.host.ko_switchToLoginScreenForBridge()
        case "LogPurchase":
            guard let dictionary = ctx.body as? [String: Any] else { return true }
            ko_webViewModel.ko_logPurchase(data: dictionary)
        case "OpenAppStoreReview":
            ctx.host.ko_presentAppStoreReviewForBridge()
        case "OpenAppSettings":
            ctx.host.ko_presentAppSettingsForBridge()
        case "UpdateLanguage":
            if let lang = ctx.body as? String {
                ko_webPresentation.ko_applyWebLanguageCode(lang)
            }
        default:
            return false
        }
        return true
    }

    /// CallNativeAction JSON 子协议解析与转发
    private func ko_tryHandleCallNativeAction(_ ctx: KoScriptMessageContext) -> Bool {
        guard ctx.name == "CallNativeAction" else { return false }
        guard let jsonString = ctx.body as? String else { return true }
        let parsed = ko_parseNativeActionPayload(jsonString)
        guard let (action, param) = parsed,
              let actionId = param["actionId"] as? String else { return true }
        let actionCtx = KoNativeActionContext(action: action, param: param, actionId: actionId, host: ctx.host)
        ko_routeNativeAction(actionCtx)
        return true
    }

    private func ko_tryHandlePurchaseEntry(_ ctx: KoScriptMessageContext) -> Bool {
        guard ctx.name == "OpenAppPurchase" else { return false }
        if let dictionary = ctx.body as? [String: Any] {
            ko_openInAppPurchase(data: dictionary)
        }
        return true
    }

    // MARK: - CallNativeAction 路由

    /// D2: 依赖关系重组 - 通过 actionCtx 传递上下文，解耦各处理路径对外部状态的直接访问
    private func ko_routeNativeAction(_ ctx: KoNativeActionContext) {
        if ko_appSchemeTable[ctx.action] != nil {
            ko_handleAppInstallCheck(ctx)
            return
        }
        switch ctx.action {
        case "saveImage":
            ko_handleSaveImage(ctx)
        case "shareToNotes":
            ko_handleShareToNotes(ctx)
        case "sendLocalNotification":
            ko_handleLocalNotification(ctx)
        case "silenceLogin":
            ko_handleSilenceLogin(action: ctx.action, param: ctx.param)
        case "toCLogout":
            UserDefaults.standard.set(true, forKey: "toC")
            ko_webPresentation.ko_clearUserSessionForToC()
        case "onPurchase":
            ctx.host.ko_emitNativeActionJavaScriptForBridge(action: ctx.action, code: 1, actionId: ctx.actionId, extraData: nil)
        case "onCreateOrder":
            ko_webPresentation.ko_trackCreateOrderAnalyticsEvent()
            ctx.host.ko_emitNativeActionJavaScriptForBridge(action: ctx.action, code: 1, actionId: ctx.actionId, extraData: nil)
        default:
            break
        }
    }

    private func ko_handleSaveImage(_ ctx: KoNativeActionContext) {
        guard let width = ctx.param["width"] as? CGFloat,
              let qrUrl = ctx.param["qrUrl"] as? String,
              let text = ctx.param["text"] as? String else { return }
        ctx.host.ko_runSaveQrImageBridgeFlow(width: width, qrUrl: qrUrl, text: text, actionId: ctx.actionId)
    }

    private func ko_handleShareToNotes(_ ctx: KoNativeActionContext) {
        guard let text = ctx.param["text"] as? String else { return }
        ctx.host.ko_runShareToNotesBridgeFlow(text: text, actionId: ctx.actionId)
    }

    private func ko_handleLocalNotification(_ ctx: KoNativeActionContext) {
        guard let title = ctx.param["title"] as? String,
              let content = ctx.param["content"] as? String,
              let payload = ctx.param["payload"] as? String else {
            ctx.host.ko_emitNativeActionJavaScriptForBridge(action: ctx.action, code: 0, actionId: ctx.actionId, extraData: ["error": "Invalid parameters"])
            return
        }
        ctx.host.ko_runLocalNotificationBridgeFlow(title: title, content: content, payload: payload, actionId: ctx.actionId)
    }

    /// E2: scheme 映射表驱动 App 安装检测，替代多分支重复逻辑
    private func ko_handleAppInstallCheck(_ ctx: KoNativeActionContext) {
        let scheme = ko_appSchemeTable[ctx.action] ?? ""
        let installed = URL(string: scheme).map { UIApplication.shared.canOpenURL($0) } ?? false
        ctx.host.ko_emitNativeActionJavaScriptForBridge(action: ctx.action, code: installed ? 1 : 0, actionId: ctx.actionId, extraData: nil)
    }

    // MARK: - JSON 解析

    private func ko_parseNativeActionPayload(_ jsonString: String) -> (String, [String: Any])? {
        guard let data = jsonString.data(using: .utf8),
              let dict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let action = dict["action"] as? String,
              let param = dict["param"] as? [String: Any] else { return nil }
        return (action, param)
    }

    // MARK: - IAP 内购

    private func ko_openInAppPurchase(data: [String: Any]) {
        guard let host = ko_host else { return }
        guard let goodsCode = data["goodsCode"] as? String else { return }
        ko_registerIapOrderSink(host: host)
        let purchaseParam = ko_buildIapPurchaseParam(goodsCode: goodsCode, data: data)
        SVProgressHUD.show()
        ko_webPresentation.ko_startIapPurchase(parameters: purchaseParam) { [weak self] status, payload in
            guard let self = self else { return }
            self.ko_handleIapOutcome(status: status, payload: payload, host: host)
        }
    }

    private func ko_registerIapOrderSink(host: KoWebBridgeHostSurfacePort) {
        ko_webPresentation.ko_configureIapOrderJsonSink { [weak self] json in
            guard let self = self else { return }
            let jsScript = self.ko_webViewModel.ko_buildIapLogScript(json: json)
            DispatchQueue.main.async {
                host.ko_evaluateJavaScriptForBridge(jsScript, completion: nil)
            }
        }
    }

    private func ko_buildIapPurchaseParam(goodsCode: String, data: [String: Any]) -> [String: String] {
        return [
            "goodsCode": goodsCode,
            "payChannel": "IAP",
            "entry": (data["paySource"] as? String ?? ""),
            "source": (data["invitationId"] as? String ?? "")
        ]
    }

    /// B3: IAP 结果作为独立阶段处理，通过回调链驱动 HUD 与 JS 回声
    private func ko_handleIapOutcome(status: String, payload: Any?, host: KoWebBridgeHostSurfacePort) {
        switch status {
        case "success":
            SVProgressHUD.dismiss()
            guard let order = payload as? [String: Any] else { return }
            host.ko_emitNativeActionJavaScriptForBridge(action: "iapSuccess", code: 1, actionId: "0", extraData: order)
        case "failed":
            let message = (payload as? String) ?? "Purchase failed".ko_localized
            SVProgressHUD.showInfo(withStatus: message)
        default:
            SVProgressHUD.dismiss()
        }
    }

    // MARK: - 静默登录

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
        let resolvedId = (param["actionId"] as? String) ?? ""
        guard result.success else {
            ko_handleLoginFailure(result: result, action: action, actionId: resolvedId, host: host)
            return
        }
        ko_handleLoginSuccess(result: result, action: action, actionId: resolvedId, host: host)
    }

    /// D2: 登录成功路径通过回调链传递，解耦 JS 执行与延迟回声两个阶段
    private func ko_handleLoginSuccess(result: (success: Bool, message: String?, jsScript: String?), action: String, actionId: String, host: KoWebBridgeHostSurfacePort) {
        if let jsScript = result.jsScript {
            host.ko_evaluateJavaScriptForBridge(jsScript, completion: nil)
        }
        UserDefaults.standard.removeObject(forKey: "toC")
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak host] in
            host?.ko_emitNativeActionJavaScriptForBridge(action: action, code: 1, actionId: actionId, extraData: nil)
        }
    }

    /// D2: 登录失败路径通过网络检测回调驱动 Alert 与 JS 回声，观察者模式松耦合
    private func ko_handleLoginFailure(result: (success: Bool, message: String?, jsScript: String?), action: String, actionId: String, host: KoWebBridgeHostSurfacePort) {
        ko_webViewModel.ko_isNetworkAvailable { [weak self] available in
            guard let self = self else { return }
            self.ko_presentLoginErrorAlert(result: result, available: available, host: host)
            DispatchQueue.main.async {
                host.ko_emitNativeActionJavaScriptForBridge(action: action, code: 0, actionId: actionId, extraData: nil)
            }
        }
    }

    private func ko_presentLoginErrorAlert(result: (success: Bool, message: String?, jsScript: String?), available: Bool, host: KoWebBridgeHostSurfacePort) {
        guard available else {
            host.ko_presentNetworkSettingsAlertForBridge()
            return
        }
        let msg = (result.message.flatMap { $0.isEmpty ? nil : $0 }) ?? "No Internet Connection".ko_localized
        host.ko_presentSimpleAlertForBridge(message: msg)
    }
}
