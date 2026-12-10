//
//  KoWebScriptInjectionBuilder.swift
//  Runner
//
//  Web 注入脚本与用户脚本注册（从 KoWebViewModel 拆分）。
//

import UIKit
import WebKit

public class KoWebScriptInjectionBuilder {

    private let ko_httpHeaders: KoHttpRequestHeadersBuildingPort

    public init(httpHeaders: KoHttpRequestHeadersBuildingPort) {
        self.ko_httpHeaders = httpHeaders
    }

    /// 分阶段构建 UserContentController：脚本注入阶段 → 消息处理器注册阶段
    public func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        /* 原实现保留：
        let userContentController = WKUserContentController()
        let configScript = ko_createConfigScript()
        userContentController.addUserScript(configScript)
        let safeAreaScript = ko_createSafeAreaScript()
        userContentController.addUserScript(safeAreaScript)
        if let logoScript = ko_createLogoScript() {
            userContentController.addUserScript(logoScript)
        }
        let names = ko_collectMessageHandlerNames()
        for name in names {
            userContentController.add(KoWeakScriptMessageHandler(delegate: delegate), name: name)
        }
        return userContentController
        */
        let controller = WKUserContentController()
        ko_applyScriptStages(to: controller)
        ko_registerMessageHandlers(to: controller, delegate: delegate)
        return controller
    }

    /// 按阶段顺序将所有注入脚本添加到 controller
    private func ko_applyScriptStages(to controller: WKUserContentController) {
        let mandatoryScripts = [ko_createConfigScript(), ko_createSafeAreaScript()]
        mandatoryScripts.forEach { controller.addUserScript($0) }
        ko_createLogoScript().map { controller.addUserScript($0) }
    }

    /// 批量注册消息处理器
    private func ko_registerMessageHandlers(to controller: WKUserContentController, delegate: WKScriptMessageHandler) {
        ko_collectMessageHandlerNames().forEach {
            controller.add(KoWeakScriptMessageHandler(delegate: delegate), name: $0)
        }
    }

    private func ko_createConfigScript() -> WKUserScript {
        let jsonString = ko_loginConfigJson()
        let script = String(format: "window.appConfigOptions = %@;", jsonString)
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    /// 将安全区域四边值通过字典映射后组装为 JS 对象字面量
    private func ko_createSafeAreaScript() -> WKUserScript {
        /* 原实现保留：
        let safeAreaInsets = UIApplication.shared.windows.first?.safeAreaInsets
        var source = "window.safeAreaInsets = { "
        source += String(format: "top: %@, ", String(format: "%.0f", safeAreaInsets?.top ?? 0))
        source += String(format: "bottom: %@, ", String(format: "%.0f", safeAreaInsets?.bottom ?? 0))
        source += String(format: "left: %@, ", String(format: "%.0f", safeAreaInsets?.left ?? 0))
        source += String(format: "right: %@ ", String(format: "%.0f", safeAreaInsets?.right ?? 0))
        source += "};"
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
        */
        let insets = UIApplication.shared.windows.first?.safeAreaInsets
        let edgeMap: [(String, CGFloat)] = [
            ("top", insets?.top ?? 0),
            ("bottom", insets?.bottom ?? 0),
            ("left", insets?.left ?? 0),
            ("right", insets?.right ?? 0)
        ]
        let fields = edgeMap.map { String(format: "%@: %.0f", $0.0, $0.1) }.joined(separator: ", ")
        let source = "window.safeAreaInsets = { " + fields + " };"
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    /// 通过可选链路决策树构建 Logo 注入脚本
    private func ko_createLogoScript() -> WKUserScript? {
        /* 原实现保留：
        guard let image = UIImage(named: KoApp.default.ko_roundLogoName),
              let imageData = image.jpegData(compressionQuality: 0.2) else {
            return nil
        }
        let base64String = "data:image/jpeg;base64," + imageData.base64EncodedString()
        let script = "window.appIconBase64 = " + "'" + base64String + "'" + ";"
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
        */
        let imageData = UIImage(named: KoApp.default.ko_roundLogoName).flatMap { $0.jpegData(compressionQuality: 0.2) }
        return imageData.map { data in
            let base64String = "data:image/jpeg;base64," + data.base64EncodedString()
            let script = "window.appIconBase64 = " + "'" + base64String + "'" + ";"
            return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
        }
    }

    private func ko_collectMessageHandlerNames() -> [String] {
        return ["Logout", "OpenAppBrowser", "OpenLink", "LogPurchase",
                "OpenAppStoreReview", "OpenAppSettings", "UpdateCoins",
                "newTppClose", "openVipService", "recharge", "DidMoveToMainPage",
                "EnableEdgePan", "OpenInternalWeb", "CallNativeAction",
                "UpdateLanguage", "OpenAppPurchase"]
    }

    /// 分组构建配置字典后序列化为 JSON 字符串
    public func ko_loginConfigJson() -> String {
        /* 原实现保留：
        var data: [String: Any] = [:]
        data["http_headers"] = ko_httpHeaders.ko_buildHttpHeadersDictionary()
        var appBaseUrl: [String: String] = [:]
        appBaseUrl["app"] = KoApp.default.ko_app
        ...
        let jsonData = try! JSONSerialization.data(withJSONObject: data, options: .fragmentsAllowed)
        let jsonString = String(data: jsonData, encoding: .utf8)!
        return jsonString
        */
        let segments: [[String: Any]] = [
            ko_buildNetworkSegment(),
            ko_buildUrlSegment(),
            ko_buildPackageSegment(),
            ko_buildRuntimeSegment()
        ]
        let merged = segments.reduce(into: [String: Any]()) { $0.merge($1) { _, new in new } }
        let jsonData = try! JSONSerialization.data(withJSONObject: merged, options: .fragmentsAllowed)
        return String(data: jsonData, encoding: .utf8)!
    }

    /// 网络层配置片段
    private func ko_buildNetworkSegment() -> [String: Any] {
        return ["http_headers": ko_httpHeaders.ko_buildHttpHeadersDictionary()]
    }

    /// URL 与包信息配置片段
    private func ko_buildUrlSegment() -> [String: Any] {
        let appBaseUrl: [String: String] = [
            "app": KoApp.default.ko_app,
            "im": KoApp.default.ko_im,
            "log": KoApp.default.ko_log,
            "privacyLink": KoApp.default.ko_privacy,
            "termsLink": KoApp.default.ko_terms
        ]
        let appPackageInfo: [String: String] = [
            "lanId": Locale.current.languageCode ?? "en",
            "appName": (Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String)
                ?? ((Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String) ?? ""),
            "packageName": KoApp.default.ko_pkg
        ]
        return ["appBaseUrl": appBaseUrl, "appPackageInfo": appPackageInfo]
    }

    /// 包配置与推送状态片段
    private func ko_buildPackageSegment() -> [String: Any] {
        let pushService = KoRemotePushService.ko_shared
        return [
            "encConfigData": KoApp.default.ko_encConfig ?? [:],
            "strategyData": KoApp.default.ko_strategy ?? [:],
            "userInfo": KoApp.default.ko_user ?? [:],
            "isNewUser": KoApp.default.ko_isNewUser ? "1" : "0",
            "appId": KoApp.default.ko_appId,
            "afKey": KoApp.default.ko_afKey,
            "afConversion": KoApp.default.ko_afConversion ?? [:],
            "supportRemotePush": "1",
            "pushConfigFinish": pushService.ko_pushConfigFinish ? "1" : "0",
            "remotePushEnable": pushService.ko_remotePushEnable ? "1" : "0"
        ]
    }

    /// 运行时功能开关片段
    private func ko_buildRuntimeSegment() -> [String: Any] {
        return [
            "takeOverThirdPayWeb": "1",
            "takeOverFilePreviewWeb": "1",
            "takeOverBannerWeb": "0",
            "inviteCode": KoApp.default.ko_inviteCode ?? "",
            "defaultInviteCode": KoApp.default.ko_defaultInviteCode,
            "supportWhatsappTg": "1"
        ]
    }

    /// 通过候选 URL 决策表选取初始地址并附加时间戳
    public func ko_getInitialURL() -> URL {
        /* 原实现保留：
        var url: String
        if let u = KoApp.default.ko_webIndexUrl, let _ = URL(string: u) {
            url = u
        } else {
            url = KoApp.default.ko_appWebUrl
        }
        url = url + String(format: "?t=%.0f", Date().timeIntervalSince1970)
        return URL(string: url)!
        */
        let candidates: [() -> String?] = [
            { KoApp.default.ko_webIndexUrl.flatMap { URL(string: $0) != nil ? $0 : nil } },
            { KoApp.default.ko_appWebUrl }
        ]
        let base = candidates.lazy.compactMap { $0() }.first ?? KoApp.default.ko_appWebUrl
        return URL(string: base + String(format: "?t=%.0f", Date().timeIntervalSince1970))!
    }
}
