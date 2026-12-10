//
//  KoWebScriptInjectionBuilder.swift
//  Runner
//
//  Web 注入脚本与用户脚本注册（从 KoWebViewModel 拆分）。
//

import UIKit
import WebKit

// MARK: - Script Provider Protocol

/// 脚本提供者协议，统一脚本生成接口
private protocol KoScriptProviding {
    func ko_makeScript() -> WKUserScript?
}

// MARK: - Concrete Script Providers

/// 配置脚本提供者
private struct KoConfigScriptProvider: KoScriptProviding {
    let jsonSource: String
    func ko_makeScript() -> WKUserScript? {
        let src = String(format: "window.appConfigOptions = %@;", jsonSource)
        return WKUserScript(source: src, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
}

/// 安全区域脚本提供者
private struct KoSafeAreaScriptProvider: KoScriptProviding {
    func ko_makeScript() -> WKUserScript? {
        let insets = UIApplication.shared.windows.first?.safeAreaInsets
        var source = "window.safeAreaInsets = { "
        source += String(format: "top: %@, ", String(format: "%.0f", insets?.top ?? 0))
        source += String(format: "bottom: %@, ", String(format: "%.0f", insets?.bottom ?? 0))
        source += String(format: "left: %@, ", String(format: "%.0f", insets?.left ?? 0))
        source += String(format: "right: %@ ", String(format: "%.0f", insets?.right ?? 0))
        source += "};"
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
}

/// Logo 脚本提供者
private struct KoLogoScriptProvider: KoScriptProviding {
    func ko_makeScript() -> WKUserScript? {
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
}

// MARK: - Main Class

public class KoWebScriptInjectionBuilder {

    private let ko_httpHeaders: KoHttpRequestHeadersBuildingPort

    public init(httpHeaders: KoHttpRequestHeadersBuildingPort) {
        self.ko_httpHeaders = httpHeaders
    }

    public func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        let controller = WKUserContentController()
        ko_buildScriptProviders().compactMap { $0.ko_makeScript() }.forEach { controller.addUserScript($0) }
        ko_collectMessageHandlerNames().forEach { controller.add(KoWeakScriptMessageHandler(delegate: delegate), name: $0) }
        return controller
    }

    /// 按协议组合所有脚本提供者
    private func ko_buildScriptProviders() -> [KoScriptProviding] {
        return [
            KoConfigScriptProvider(jsonSource: ko_loginConfigJson()),
            KoSafeAreaScriptProvider(),
            KoLogoScriptProvider()
        ]
    }

    private func ko_createConfigScript() -> WKUserScript {
        let jsonString = ko_loginConfigJson()
        let script = String(format: "window.appConfigOptions = %@;", jsonString)
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    private func ko_createSafeAreaScript() -> WKUserScript {
        let safeAreaInsets = UIApplication.shared.windows.first?.safeAreaInsets
        var source = "window.safeAreaInsets = { "
        source += String(format: "top: %@, ", String(format: "%.0f", safeAreaInsets?.top ?? 0))
        source += String(format: "bottom: %@, ", String(format: "%.0f", safeAreaInsets?.bottom ?? 0))
        source += String(format: "left: %@, ", String(format: "%.0f", safeAreaInsets?.left ?? 0))
        source += String(format: "right: %@ ", String(format: "%.0f", safeAreaInsets?.right ?? 0))
        source += "};"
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

    private func ko_collectMessageHandlerNames() -> [String] {
        let grouped: [[String]] = [
            ["Logout", "OpenAppBrowser", "OpenLink", "LogPurchase"],
            ["OpenAppStoreReview", "OpenAppSettings", "UpdateCoins", "newTppClose"],
            ["openVipService", "recharge", "DidMoveToMainPage", "EnableEdgePan"],
            ["OpenInternalWeb", "CallNativeAction", "UpdateLanguage", "OpenAppPurchase"]
        ]
        return grouped.reduce([]) { $0 + $1 }
    }

    public func ko_loginConfigJson() -> String {
        let segments: [[String: Any]] = [
            ko_buildHeaderSegment(),
            ko_buildUrlSegment(),
            ko_buildPackageSegment(),
            ko_buildRuntimeSegment()
        ]
        let merged = segments.reduce(into: [String: Any]()) { acc, seg in
            seg.forEach { acc[$0.key] = $0.value }
        }
        let jsonData = try! JSONSerialization.data(withJSONObject: merged, options: .fragmentsAllowed)
        return String(data: jsonData, encoding: .utf8)!
    }

    /// HTTP 请求头分组
    private func ko_buildHeaderSegment() -> [String: Any] {
        return ["http_headers": ko_httpHeaders.ko_buildHttpHeadersDictionary()]
    }

    /// BaseURL 分组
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

    /// 运行时状态分组（用户信息、推送、配置等）
    private func ko_buildRuntimeSegment() -> [String: Any] {
        let pushService = KoRemotePushService.ko_shared
        return [
            "encConfigData": KoApp.default.ko_encConfig ?? [:],
            "strategyData": KoApp.default.ko_strategy ?? [:],
            "userInfo": KoApp.default.ko_user ?? [:],
            "isNewUser": KoApp.default.ko_isNewUser ? "1" : "0",
            "appId": KoApp.default.ko_appId,
            "afKey": KoApp.default.ko_afKey,
            "afConversion": KoApp.default.ko_afConversion ?? [:],
            "takeOverThirdPayWeb": "1",
            "takeOverFilePreviewWeb": "1",
            "takeOverBannerWeb": "0",
            "inviteCode": KoApp.default.ko_inviteCode ?? "",
            "defaultInviteCode": KoApp.default.ko_defaultInviteCode,
            "supportRemotePush": "1",
            "pushConfigFinish": pushService.ko_pushConfigFinish ? "1" : "0",
            "remotePushEnable": pushService.ko_remotePushEnable ? "1" : "0",
            "supportWhatsappTg": "1"
        ]
    }

    public func ko_getInitialURL() -> URL {
        var url: String
        if let u = KoApp.default.ko_webIndexUrl, let _ = URL(string: u) {
            url = u
        } else {
            url = KoApp.default.ko_appWebUrl
        }
        url = url + String(format: "?t=%.0f", Date().timeIntervalSince1970)
        return URL(string: url)!
    }
}
