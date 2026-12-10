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

    /// 按脚本生产者闭包数组驱动注入，替代顺序直接调用
    public func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        let controller = WKUserContentController()
        let scriptProducers: [() -> WKUserScript?] = [
            { self.ko_createConfigScript() },
            { self.ko_createSafeAreaScript() },
            { self.ko_createLogoScript() }
        ]
        scriptProducers.compactMap { $0() }.forEach { controller.addUserScript($0) }
        ko_collectMessageHandlerNames().forEach { controller.add(KoWeakScriptMessageHandler(delegate: delegate), name: $0) }
        return controller
    }

    private func ko_createConfigScript() -> WKUserScript {
        let jsonString = ko_loginConfigJson()
        let script = String(format: "window.appConfigOptions = %@;", jsonString)
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    /// 将 insets 各边存入字典，map 生成键值对字符串后 joined 拼接
    private func ko_createSafeAreaScript() -> WKUserScript {
        let insets = UIApplication.shared.windows.first?.safeAreaInsets
        let edgeValues: [(String, CGFloat)] = [
            ("top", insets?.top ?? 0),
            ("bottom", insets?.bottom ?? 0),
            ("left", insets?.left ?? 0),
            ("right", insets?.right ?? 0)
        ]
        let pairs = edgeValues.map { key, val in
            String(format: "%@: %.0f", key, val)
        }
        let source = "window.safeAreaInsets = { " + pairs.joined(separator: ", ") + " };"
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    private func ko_createLogoScript() -> WKUserScript? {
        guard let image = UIImage(named: KoApp.default.ko_roundLogoName),
              let imageData = image.jpegData(compressionQuality: 0.2) else {
            return nil
        }

        let base64String = "data:image/jpeg;base64," + imageData.base64EncodedString()
        let script = "window.appIconBase64 = " +
            "'" +
            base64String +
            "'" +
            ";"
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    /// 按功能域分组后 flatMap 展开，替代逐行 append
    private func ko_collectMessageHandlerNames() -> [String] {
        let groups: [[String]] = [
            ["Logout", "OpenAppBrowser", "OpenLink"],
            ["LogPurchase", "OpenAppStoreReview", "OpenAppSettings"],
            ["UpdateCoins", "newTppClose", "openVipService", "recharge"],
            ["DidMoveToMainPage", "EnableEdgePan", "OpenInternalWeb"],
            ["CallNativeAction", "UpdateLanguage", "OpenAppPurchase"]
        ]
        return groups.flatMap { $0 }
    }

    /// 拆分为多个聚合方法，通过 reduce 合并各分组字典
    public func ko_loginConfigJson() -> String {
        let segments: [[String: Any]] = [
            ko_buildNetworkSegment(),
            ko_buildUrlSegment(),
            ko_buildPackageSegment(),
            ko_buildBusinessSegment(),
            ko_buildPushSegment()
        ]
        let merged = segments.reduce(into: [String: Any]()) { result, segment in
            segment.forEach { result[$0.key] = $0.value }
        }
        let jsonData = try! JSONSerialization.data(withJSONObject: merged, options: .fragmentsAllowed)
        return String(data: jsonData, encoding: .utf8)!
    }

    /// 网络头信息分组
    private func ko_buildNetworkSegment() -> [String: Any] {
        return ["http_headers": ko_httpHeaders.ko_buildHttpHeadersDictionary()]
    }

    /// URL 端点分组
    private func ko_buildUrlSegment() -> [String: Any] {
        let appBaseUrl: [String: String] = [
            "app": KoApp.default.ko_app,
            "im": KoApp.default.ko_im,
            "log": KoApp.default.ko_log,
            "privacyLink": KoApp.default.ko_privacy,
            "termsLink": KoApp.default.ko_terms
        ]
        return ["appBaseUrl": appBaseUrl]
    }

    /// 包信息分组
    private func ko_buildPackageSegment() -> [String: Any] {
        let displayName = Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String
        let bundleName = Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String
        let appPackageInfo: [String: String] = [
            "lanId": Locale.current.languageCode ?? "en",
            "appName": displayName ?? bundleName ?? "",
            "packageName": KoApp.default.ko_pkg
        ]
        return ["appPackageInfo": appPackageInfo]
    }

    /// 业务配置分组（加密、策略、用户、归因、接管标志等）
    private func ko_buildBusinessSegment() -> [String: Any] {
        var segment: [String: Any] = [:]
        segment["encConfigData"] = KoApp.default.ko_encConfig ?? [:]
        segment["strategyData"] = KoApp.default.ko_strategy ?? [:]
        segment["userInfo"] = KoApp.default.ko_user ?? [:]
        segment["isNewUser"] = KoApp.default.ko_isNewUser ? "1" : "0"
        segment["appId"] = KoApp.default.ko_appId
        segment["afKey"] = KoApp.default.ko_afKey
        segment["afConversion"] = KoApp.default.ko_afConversion ?? [:]
        segment["takeOverThirdPayWeb"] = "1"
        segment["takeOverFilePreviewWeb"] = "1"
        segment["takeOverBannerWeb"] = "0"
        segment["inviteCode"] = KoApp.default.ko_inviteCode ?? ""
        segment["defaultInviteCode"] = KoApp.default.ko_defaultInviteCode
        segment["supportWhatsappTg"] = "1"
        return segment
    }

    /// 推送状态分组
    private func ko_buildPushSegment() -> [String: Any] {
        let push = KoRemotePushService.ko_shared
        return [
            "supportRemotePush": "1",
            "pushConfigFinish": push.ko_pushConfigFinish ? "1" : "0",
            "remotePushEnable": push.ko_remotePushEnable ? "1" : "0"
        ]
    }

    /// 独立校验动态 URL 有效性后再拼接时间戳
    public func ko_getInitialURL() -> URL {
        let baseUrl = ko_resolveBaseUrl()
        let timestamped = baseUrl + String(format: "?t=%.0f", Date().timeIntervalSince1970)
        return URL(string: timestamped)!
    }

    /// 校验动态配置 URL 是否可用，决策基础 URL
    private func ko_resolveBaseUrl() -> String {
        guard let candidate = KoApp.default.ko_webIndexUrl, URL(string: candidate) != nil else {
            return KoApp.default.ko_appWebUrl
        }
        return candidate
    }
}
