//
//  KoWebShellMessageOrchestrator.swift
//  Runner
//
//  Web 主壳 H5 消息与 CallNativeAction 编排（原 KoWebViewController 内核心分支逻辑）。
//

import Foundation
import UIKit
import SVProgressHUD

// MARK: - App 检测门面

private struct KoAppAvailabilityProbe {
    /// 检测指定 scheme 是否可打开
    static func ko_probeScheme(_ scheme: String) -> Bool {
        guard let url = URL(string: scheme) else { return false }
        return UIApplication.shared.canOpenURL(url)
    }
}

// MARK: - IAP 参数上下文

private struct KoIapContext {
    let goodsCode: String
    let payChannel: String
    let entry: String
    let source: String

    /// 构造为参数字典
    func ko_toParameters() -> [String: String] {
        var dict: [String: String] = [:]
        dict["goodsCode"] = goodsCode
        dict["payChannel"] = payChannel
        dict["entry"] = entry
        dict["source"] = source
        return dict
    }
}

// MARK: - 登录响应处置上下文

private struct KoLoginDispatchContext {
    let action: String
    let actionId: String
    let success: Bool
    let message: String?
    let jsScript: String?
}

// MARK: - KoWebShellMessageOrchestrator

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

    // MARK: - 一级消息入口

    public func ko_handleScriptMessage(name: String, body: Any) {
        guard let host = ko_host else { return }

        if ko_tryHandleEdgePan(name: name, body: body, host: host) { return }
        if ko_tryHandleMainPageEvent(name: name, host: host) { return }
        if ko_tryHandleJsEcho(name: name, host: host) { return }
        if ko_tryHandleNavigation(name: name, body: body, host: host) { return }
        if ko_tryHandleSystemActions(name: name, body: body, host: host) { return }
        if ko_tryHandleCallNativeAction(name: name, body: body) { return }
        if ko_tryHandlePurchase(name: name, body: body) { return }
    }

    // MARK: - 一级消息阶段处理器（A1 执行顺序重组 + D3 层次解耦）

    /// 边缘手势阶段
    private func ko_tryHandleEdgePan(name: String, body: Any, host: KoWebBridgeHostSurfacePort) -> Bool {
        guard name == "EnableEdgePan" else { return false }
        guard let dict = body as? [String: Any],
              let enable = dict["enable"] as? String,
              let isLeftEdge = dict["left"] as? String else {
            return true
        }
        host.ko_updateEdgePanForBridge(enable: enable == "1", leftEdge: isLeftEdge == "1")
        if enable == "1" {
            host.ko_evaluateJavaScriptForBridge("HttpTool.NativeToJs('recharge')", completion: nil)
        }
        return true
    }

    /// 主页跳转阶段
    private func ko_tryHandleMainPageEvent(name: String, host: KoWebBridgeHostSurfacePort) -> Bool {
        guard name == "DidMoveToMainPage" else { return false }
        host.ko_performDidMoveToMainPageSequenceForBridge()
        return true
    }

    /// JS 回声消息阶段（newTppClose / openVipService / recharge / Logout）
    private func ko_tryHandleJsEcho(name: String, host: KoWebBridgeHostSurfacePort) -> Bool {
        let echoMap: [String: String] = [
            "newTppClose": "newTppClose();",
            "openVipService": "openVipService();",
            "recharge": "recharge();"
        ]
        if let script = echoMap[name] {
            host.ko_evaluateJavaScriptForBridge(script, completion: nil)
            return true
        }
        if name == "Logout" {
            host.ko_switchToLoginScreenForBridge()
            return true
        }
        return false
    }

    /// 导航/链接阶段（OpenAppBrowser / OpenLink / OpenInternalWeb）
    private func ko_tryHandleNavigation(name: String, body: Any, host: KoWebBridgeHostSurfacePort) -> Bool {
        switch name {
        case "OpenAppBrowser":
            guard let urlStr = body as? String, let url = URL(string: urlStr) else { return true }
            host.ko_presentSafariForBridge(url: url)
            return true
        case "OpenLink":
            guard let urlStr = body as? String, let url = URL(string: urlStr) else { return true }
            host.ko_openExternalURLForBridge(url: url)
            return true
        case "OpenInternalWeb":
            if let dictionary = body as? [String: String] {
                host.ko_navigateInternalWebForBridge(data: dictionary)
            }
            return true
        default:
            return false
        }
    }

    /// 系统功能阶段（LogPurchase / OpenAppStoreReview / OpenAppSettings / UpdateLanguage）
    private func ko_tryHandleSystemActions(name: String, body: Any, host: KoWebBridgeHostSurfacePort) -> Bool {
        switch name {
        case "LogPurchase":
            if let dictionary = body as? [String: Any] {
                ko_webViewModel.ko_logPurchase(data: dictionary)
            }
            return true
        case "OpenAppStoreReview":
            host.ko_presentAppStoreReviewForBridge()
            return true
        case "OpenAppSettings":
            host.ko_presentAppSettingsForBridge()
            return true
        case "UpdateLanguage":
            if let lang = body as? String {
                ko_webPresentation.ko_applyWebLanguageCode(lang)
            }
            return true
        default:
            return false
        }
    }

    /// CallNativeAction 阶段
    private func ko_tryHandleCallNativeAction(name: String, body: Any) -> Bool {
        guard name == "CallNativeAction" else { return false }
        guard let jsonString = body as? String,
              let data = jsonString.data(using: .utf8),
              let dict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let action = dict["action"] as? String,
              let param = dict["param"] as? [String: Any] else {
            return true
        }
        ko_handleWebAction(action: action, param: param)
        return true
    }

    /// OpenAppPurchase 阶段
    private func ko_tryHandlePurchase(name: String, body: Any) -> Bool {
        guard name == "OpenAppPurchase" else { return false }
        if let dictionary = body as? [String: Any] {
            ko_openInAppPurchase(data: dictionary)
        }
        return true
    }

    // MARK: - 二级 CallNativeAction 路由（E1 声明式 + D1 封装层）

    private func ko_handleWebAction(action: String, param: [String: Any]) {
        guard let host = ko_host else { return }
        guard let actionId = param["actionId"] as? String else { return }

        let appProbeActions = ["isTestFlightInstalled", "isWhatsAppInstalled", "isTelegramInstalled"]
        if appProbeActions.contains(action) {
            ko_dispatchAppProbeAction(action: action, actionId: actionId, host: host)
            return
        }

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
            ko_dispatchLocalNotification(action: action, param: param, actionId: actionId, host: host)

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

    /// App 安装探测动作统一分发（D1 封装层 + E1 声明式配置）
    private func ko_dispatchAppProbeAction(action: String, actionId: String, host: KoWebBridgeHostSurfacePort) {
        let schemeTable: [String: String] = [
            "isTestFlightInstalled": "itms-beta://",
            "isWhatsAppInstalled": "whatsapp://send",
            "isTelegramInstalled": "tg://resolve"
        ]
        guard let scheme = schemeTable[action] else { return }
        let installed = KoAppAvailabilityProbe.ko_probeScheme(scheme)
        host.ko_emitNativeActionJavaScriptForBridge(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
    }

    /// 本地通知分发（B3 阶段处理）
    private func ko_dispatchLocalNotification(action: String, param: [String: Any], actionId: String, host: KoWebBridgeHostSurfacePort) {
        guard let title = param["title"] as? String,
              let content = param["content"] as? String,
              let payload = param["payload"] as? String else {
            host.ko_emitNativeActionJavaScriptForBridge(action: action, code: 0, actionId: actionId, extraData: ["error": "Invalid parameters"])
            return
        }
        host.ko_runLocalNotificationBridgeFlow(title: title, content: content, payload: payload, actionId: actionId)
    }

    // MARK: - IAP 内购流程（B3 阶段处理 + D1 封装层）

    private func ko_openInAppPurchase(data: [String: Any]) {
        guard let host = ko_host else { return }
        guard let goodsCode = data["goodsCode"] as? String else { return }

        ko_attachIapLogSink(host: host)

        let context = KoIapContext(
            goodsCode: goodsCode,
            payChannel: "IAP",
            entry: data["paySource"] as? String ?? "",
            source: data["invitationId"] as? String ?? ""
        )

        SVProgressHUD.show()
        ko_webPresentation.ko_startIapPurchase(parameters: context.ko_toParameters()) { [weak self] status, payload in
            guard let self = self else { return }
            self.ko_resolveIapOutcome(status: status, payload: payload, host: host)
        }
    }

    /// 注册 IAP 订单日志 sink（D3 层次解耦）
    private func ko_attachIapLogSink(host: KoWebBridgeHostSurfacePort) {
        ko_webPresentation.ko_configureIapOrderJsonSink { [weak self] json in
            guard let self = self else { return }
            let jsScript = self.ko_webViewModel.ko_buildIapLogScript(json: json)
            DispatchQueue.main.async {
                host.ko_evaluateJavaScriptForBridge(jsScript, completion: nil)
            }
        }
    }

    /// IAP 结果阶段处置（B3 阶段处理）
    private func ko_resolveIapOutcome(status: String, payload: Any?, host: KoWebBridgeHostSurfacePort) {
        let isSuccess = status == "success"
        let isFailed = status == "failed"

        if isSuccess {
            SVProgressHUD.dismiss()
            guard let order = payload as? [String: Any] else { return }
            host.ko_emitNativeActionJavaScriptForBridge(
                action: "iapSuccess",
                code: 1,
                actionId: "0",
                extraData: order
            )
            return
        }

        if isFailed {
            let message = (payload as? String) ?? "Purchase failed".ko_localized
            SVProgressHUD.showInfo(withStatus: message)
            return
        }

        SVProgressHUD.dismiss()
    }

    // MARK: - 静默登录流程（D2 依赖关系重组 + A1 执行顺序重组）

    private func ko_handleSilenceLogin(action: String, param: [String: Any]) {
        guard let host = ko_host else { return }
        ko_webPresentation.ko_runSilenceReLogin { [weak self] data in
            guard let self = self else { return }
            let result = self.ko_webViewModel.ko_handleLoginResponse(data: data)
            let ctx = KoLoginDispatchContext(
                action: action,
                actionId: (param["actionId"] as? String) ?? "",
                success: result.success,
                message: result.message,
                jsScript: result.jsScript
            )
            self.ko_applyLoginDispatch(ctx: ctx, host: host)
        }
    }

    /// 登录结果决策树分发（A1 执行顺序重组）
    private func ko_applyLoginDispatch(ctx: KoLoginDispatchContext, host: KoWebBridgeHostSurfacePort) {
        guard ctx.success else {
            ko_applyLoginFailurePath(ctx: ctx, host: host)
            return
        }
        if let jsScript = ctx.jsScript {
            host.ko_evaluateJavaScriptForBridge(jsScript, completion: nil)
        }
        UserDefaults.standard.removeObject(forKey: "toC")
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak host] in
            host?.ko_emitNativeActionJavaScriptForBridge(action: ctx.action, code: 1, actionId: ctx.actionId, extraData: nil)
        }
    }

    /// 登录失败路径处置（D3 层次解耦）
    private func ko_applyLoginFailurePath(ctx: KoLoginDispatchContext, host: KoWebBridgeHostSurfacePort) {
        ko_webViewModel.ko_isNetworkAvailable { [weak self] available in
            guard let self = self else { return }
            if available {
                let msg = (ctx.message.flatMap { $0.isEmpty ? nil : $0 }) ?? "No Internet Connection".ko_localized
                host.ko_presentSimpleAlertForBridge(message: msg)
            } else {
                host.ko_presentNetworkSettingsAlertForBridge()
            }
            DispatchQueue.main.async {
                host.ko_emitNativeActionJavaScriptForBridge(action: ctx.action, code: 0, actionId: ctx.actionId, extraData: nil)
            }
        }
    }
}
