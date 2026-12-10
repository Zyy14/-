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

    /// E2: 函数式替换 for-loop，first(where:) + 直接调用
    func ko_handleMessage(name: String, body: Any, context: KoBridgeContext) {
        guard let matched = ko_nodes.first(where: { $0.ko_canHandle(name: name) }) else { return }
        matched.ko_handle(name: name, body: body, context: context)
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

    /// B1+C1: 提取URL解析方法，用闭包字典替代 switch 分发
    func ko_handle(name: String, body: Any, context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        let urlBody = ko_resolveURL(from: body)
        let dispatch: [String: () -> Void] = [
            "Logout": { host.ko_switchToLoginScreen() },
            "OpenAppBrowser": { urlBody.map { host.ko_presentSafari(url: $0) } },
            "OpenLink": { urlBody.map { host.ko_openExternalURL(url: $0) } },
            "OpenAppStoreReview": { host.ko_presentAppStoreReview() },
            "OpenAppSettings": { host.ko_presentAppSettings() },
            "OpenInternalWeb": {
                if let dict = body as? [String: String] {
                    host.ko_navigateInternalWeb(data: dict)
                }
            }
        ]
        dispatch[name]?()
    }

    /// 从 body 解析 URL 对象
    private func ko_resolveURL(from body: Any) -> URL? {
        guard let str = body as? String else { return nil }
        return URL(string: str)
    }
}

// MARK: - KoWebControlBridgeNode

class KoWebControlBridgeNode: KoBridgeNodeProtocol {

    private let ko_handlerNames: Set<String> = [
        "EnableEdgePan", "DidMoveToMainPage", "newTppClose",
        "openVipService", "recharge", "UpdateCoins"
    ]

    /// JS 直调映射表：消息名 -> JS 脚本
    private let ko_jsScriptMap: [String: String] = [
        "newTppClose": "newTppClose();",
        "openVipService": "openVipService();",
        "recharge": "recharge();"
    ]

    func ko_canHandle(name: String) -> Bool {
        return ko_handlerNames.contains(name)
    }

    /// A1+B3: EnableEdgePan 独立处理，JS脚本通过映射表驱动，消除大段 switch
    func ko_handle(name: String, body: Any, context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        if name == "EnableEdgePan" {
            ko_applyEdgePan(body: body, host: host)
            return
        }
        if name == "DidMoveToMainPage" {
            host.ko_didMoveToMainPage()
            return
        }
        if let script = ko_jsScriptMap[name] {
            host.ko_evaluateJavaScript(script, completion: nil)
        }
    }

    /// 处理边缘滑动手势逻辑
    private func ko_applyEdgePan(body: Any, host: KoBridgeHostProtocol) {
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

// MARK: - KoPurchaseBridgeNode

/// 内购参数包装结构体
private struct KoIapParams {
    let goodsCode: String
    let payChannel: String
    let entry: String
    let source: String

    var asDict: [String: String] {
        return [
            "goodsCode": goodsCode,
            "payChannel": payChannel,
            "entry": entry,
            "source": source
        ]
    }
}

class KoPurchaseBridgeNode: KoBridgeNodeProtocol {

    private let ko_handlerNames: Set<String> = [
        "LogPurchase", "OpenAppPurchase"
    ]

    func ko_canHandle(name: String) -> Bool {
        return ko_handlerNames.contains(name)
    }

    /// A3: 条件守卫前置，各分支职责清晰
    func ko_handle(name: String, body: Any, context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        if name == "LogPurchase" {
            guard let dictionary = body as? [String: Any] else { return }
            host.ko_logPurchase(data: dictionary)
            return
        }
        if name == "OpenAppPurchase" {
            guard let dictionary = body as? [String: Any] else { return }
            ko_openInAppPurchase(data: dictionary, context: context, host: host)
        }
    }

    /// B2+D1: 用 KoIapParams 结构体封装参数，回调按状态驱动
    private func ko_openInAppPurchase(data: [String: Any], context: KoBridgeContext, host: KoBridgeHostProtocol) {
        guard let goodsCode = data["goodsCode"] as? String else { return }
        let iapParams = KoIapParams(
            goodsCode: goodsCode,
            payChannel: "IAP",
            entry: data["paySource"] as? String ?? "",
            source: data["invitationId"] as? String ?? ""
        )
        ko_bindIapLogSink(context: context, host: host)
        KoHUDAdapter.ko_show()
        host.ko_startIapPurchase(parameters: iapParams.asDict) { status, payload in
            ko_handleIapResult(status: status, payload: payload, context: context)
        }
    }

    /// IAP 日志回调绑定
    private func ko_bindIapLogSink(context: KoBridgeContext, host: KoBridgeHostProtocol) {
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

/// IAP 购买结果状态处理，独立于类外作为文件私有函数
private func ko_handleIapResult(status: String, payload: Any?, context: KoBridgeContext) {
    if status == "success" {
        KoHUDAdapter.ko_dismiss()
        if let order = payload as? [String: Any] {
            context.ko_emitNativeAction?("iapSuccess", 1, "0", order)
        }
        return
    }
    if status == "failed" {
        let msg = (payload as? String) ?? "Purchase Failed".ko_localized
        KoHUDAdapter.ko_showInfo(withStatus: msg)
        return
    }
    KoHUDAdapter.ko_dismiss()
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

    /// B1: JSON 解析管道化，逐步解包后转发
    func ko_handle(name: String, body: Any, context: KoBridgeContext) {
        let parsed = (body as? String)
            .flatMap { $0.data(using: .utf8) }
            .flatMap { KoJSONAdapter.ko_toDictFromData($0) }
        guard let dict = parsed,
              let action = dict["action"] as? String,
              let param = dict["param"] as? [String: Any] else {
            return
        }
        ko_handleWebAction(action: action, param: param, context: context)
    }

    /// A2+D2: App安装检测合并为通用方法，分支按语义类别重组
    private func ko_handleWebAction(action: String, param: [String: Any], context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        guard let actionId = param["actionId"] as? String else { return }

        if action == "saveImage" {
            guard let width = param["width"] as? CGFloat,
                  let qrUrl = param["qrUrl"] as? String,
                  let text = param["text"] as? String else { return }
            host.ko_saveQrImage(width: width, qrUrl: qrUrl, text: text) { success, error in
                let extra: [String: Any]? = error.map { ["error": $0] }
                context.ko_emit(action: "saveImage", success: success, callbackId: actionId, extra: extra)
            }
            return
        }

        if action == "shareToNotes" {
            guard let text = param["text"] as? String else { return }
            host.ko_shareToNotes(text: text, actionId: actionId)
            return
        }

        if action == "sendLocalNotification" {
            guard let title = param["title"] as? String,
                  let content = param["content"] as? String,
                  let payload = param["payload"] as? String else {
                context.ko_emitNativeAction?(action, 0, actionId, ["error": "Invalid parameters"])
                return
            }
            host.ko_sendLocalNotification(title: title, content: content, payload: payload) { success, error in
                let extra: [String: Any]? = error.map { ["error": $0] }
                context.ko_emit(action: "sendLocalNotification", success: success, callbackId: actionId, extra: extra)
            }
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

        if action == "onCreateOrder" {
            host.ko_trackCreateOrder()
            context.ko_emitNativeAction?(action, 1, actionId, nil)
            return
        }

        if action == "onPurchase" {
            context.ko_emitNativeAction?(action, 1, actionId, nil)
            return
        }

        let appSchemeMap: [String: String] = [
            "isTestFlightInstalled": "itms-beta://",
            "isWhatsAppInstalled": "whatsapp://send",
            "isTelegramInstalled": "tg://resolve"
        ]
        if let scheme = appSchemeMap[action] {
            let flag = ko_canOpenScheme(scheme)
            context.ko_emit(action: action, success: flag, callbackId: actionId, extra: nil)
        }
    }

    /// 检测指定 URL scheme 是否可被系统打开
    private func ko_canOpenScheme(_ scheme: String) -> Bool {
        guard let url = URL(string: scheme) else { return false }
        return UIApplication.shared.canOpenURL(url)
    }

    /// A3+D3: 成功/失败路径各自独立处理，减少嵌套
    private func ko_handleSilenceLogin(action: String, param: [String: Any], context: KoBridgeContext) {
        guard let host = context.ko_host else { return }
        host.ko_runSilenceReLogin { [weak self, weak host] data in
            guard let self = self,
                  let host = host,
                  let handleLogin = context.ko_handleLoginResponse else { return }
            let result = handleLogin(data)
            if result.success {
                self.ko_applySilenceLoginSuccess(result: result, action: action, param: param, context: context, host: host)
            } else {
                self.ko_applySilenceLoginFailure(result: result, action: action, param: param, context: context, host: host)
            }
        }
    }

    /// 静默登录成功后的处理路径
    private func ko_applySilenceLoginSuccess(result: (success: Bool, message: String?, jsScript: String?), action: String, param: [String: Any], context: KoBridgeContext, host: KoBridgeHostProtocol) {
        if let jsScript = result.jsScript {
            host.ko_evaluateJavaScript(jsScript, completion: nil)
        }
        KoStorageAdapter.ko_shared.ko_remove(forKey: "toC")
        let callbackId = (param["actionId"] as? String) ?? ""
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak host] in
            guard host != nil else { return }
            context.ko_emitNativeAction?(action, 1, callbackId, nil)
        }
    }

    /// 静默登录失败后的处理路径
    private func ko_applySilenceLoginFailure(result: (success: Bool, message: String?, jsScript: String?), action: String, param: [String: Any], context: KoBridgeContext, host: KoBridgeHostProtocol) {
        let callbackId = (param["actionId"] as? String) ?? ""
        context.ko_isNetworkAvailable? { available in
            if available {
                let msg = (result.message.flatMap { $0.isEmpty ? nil : $0 }) ?? "No Internet Connection".ko_localized
                host.ko_presentSimpleAlert(message: msg)
            } else {
                host.ko_presentNetworkSettingsAlert()
            }
            DispatchQueue.main.async {
                context.ko_emitNativeAction?(action, 0, callbackId, nil)
            }
        }
    }
}
