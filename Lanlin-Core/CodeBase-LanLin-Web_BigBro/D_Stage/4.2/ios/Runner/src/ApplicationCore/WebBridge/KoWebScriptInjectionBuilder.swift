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

    // MARK: - Script registration config

    /// 脚本注入项描述，携带脚本源和可选性标记
    private struct KoScriptEntry {
        let source: String
        let optional: Bool
    }

    /// 从各脚本构建器收集注入条目（C2-配置驱动替代顺序add）
    private func ko_buildScriptEntries() -> [KoScriptEntry] {
        let providers: [(Bool, () -> String?)] = [
            (false, { self.ko_configScriptSource() }),
            (false, { self.ko_safeAreaScriptSource() }),
            (true,  { self.ko_logoScriptSource() }),
        ]
        return providers.compactMap { optional, provider -> KoScriptEntry? in
            guard let source = provider() else { return nil }
            return KoScriptEntry(source: source, optional: optional)
        }
    }

    public func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        let userContentController = WKUserContentController()

        ko_buildScriptEntries().forEach { entry in
            userContentController.addUserScript(
                WKUserScript(source: entry.source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
            )
        }

        ko_collectMessageHandlerNames().forEach { name in
            userContentController.add(KoWeakScriptMessageHandler(delegate: delegate), name: name)
        }

        return userContentController
    }

    // MARK: - Script sources (D1-封装为纯字符串方法，WKUserScript创建上移)

    private func ko_configScriptSource() -> String {
        let jsonString = ko_loginConfigJson()
        return String(format: "window.appConfigOptions = %@;", jsonString)
    }

    private func ko_createConfigScript() -> WKUserScript {
        return WKUserScript(source: ko_configScriptSource(), injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    /// 将安全区各边提取为字典，再格式化为 JS 对象字符串（B2-数据结构重组）
    private func ko_safeAreaInsetValues() -> [String: CGFloat] {
        let insets = UIApplication.shared.windows.first?.safeAreaInsets ?? .zero
        return ["top": insets.top, "bottom": insets.bottom, "left": insets.left, "right": insets.right]
    }

    private func ko_safeAreaScriptSource() -> String {
        let values = ko_safeAreaInsetValues()
        let keys = ["top", "bottom", "left", "right"]
        let pairs = keys.map { key -> String in
            let intVal = String(format: "%.0f", values[key] ?? 0)
            let sep = key == "right" ? " " : ", "
            return String(format: "%@: %@%@", key, intVal, sep)
        }.joined()
        return "window.safeAreaInsets = { " + pairs + "};"
    }

    private func ko_createSafeAreaScript() -> WKUserScript {
        return WKUserScript(source: ko_safeAreaScriptSource(), injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    private func ko_logoScriptSource() -> String? {
        return UIImage(named: KoApp.default.ko_roundLogoName)
            .flatMap { $0.jpegData(compressionQuality: 0.2) }
            .map { data -> String in
                let base64String = "data:image/jpeg;base64," + data.base64EncodedString()
                return "window.appIconBase64 = " + "'" + base64String + "'" + ";"
            }
    }

    private func ko_createLogoScript() -> WKUserScript? {
        guard let source = ko_logoScriptSource() else { return nil }
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    // MARK: - Message handler names (E1-声明式字典分组替代逐行append)

    private func ko_collectMessageHandlerNames() -> [String] {
        let groups: [[String]] = [
            ["Logout", "OpenAppBrowser", "OpenLink", "LogPurchase"],
            ["OpenAppStoreReview", "OpenAppSettings", "UpdateCoins", "newTppClose"],
            ["openVipService", "recharge", "DidMoveToMainPage", "EnableEdgePan"],
            ["OpenInternalWeb", "CallNativeAction", "UpdateLanguage", "OpenAppPurchase"],
        ]
        return groups.flatMap { $0 }
    }

    // MARK: - Config JSON (B2-将多组数据用闭包聚合后统一合并)

    /// 各数据段的构建闭包，返回 (key, value) 对
    private func ko_configSegmentBuilders() -> [(String, Any)] {
        let pushService = KoRemotePushService.ko_shared
        let app = KoApp.default

        let appBaseUrl: [String: String] = [
            "app": app.ko_app,
            "im": app.ko_im,
            "log": app.ko_log,
            "privacyLink": app.ko_privacy,
            "termsLink": app.ko_terms,
        ]

        let bundleDisplayName = Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String
        let bundleName = Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String
        let appPackageInfo: [String: String] = [
            "lanId": Locale.current.languageCode ?? "en",
            "appName": bundleDisplayName ?? (bundleName ?? ""),
            "packageName": app.ko_pkg,
        ]

        return [
            ("http_headers",           ko_httpHeaders.ko_buildHttpHeadersDictionary()),
            ("appBaseUrl",             appBaseUrl),
            ("appPackageInfo",         appPackageInfo),
            ("encConfigData",          app.ko_encConfig ?? [:]),
            ("strategyData",           app.ko_strategy ?? [:]),
            ("userInfo",               app.ko_user ?? [:]),
            ("isNewUser",              app.ko_isNewUser ? "1" : "0"),
            ("appId",                  app.ko_appId),
            ("afKey",                  app.ko_afKey),
            ("afConversion",           app.ko_afConversion ?? [:]),
            ("takeOverThirdPayWeb",    "1"),
            ("takeOverFilePreviewWeb", "1"),
            ("takeOverBannerWeb",      "0"),
            ("inviteCode",             app.ko_inviteCode ?? ""),
            ("defaultInviteCode",      app.ko_defaultInviteCode),
            ("supportRemotePush",      "1"),
            ("pushConfigFinish",       pushService.ko_pushConfigFinish ? "1" : "0"),
            ("remotePushEnable",       pushService.ko_remotePushEnable ? "1" : "0"),
            ("supportWhatsappTg",      "1"),
        ]
    }

    public func ko_loginConfigJson() -> String {
        let data = ko_configSegmentBuilders().reduce(into: [String: Any]()) { acc, pair in
            acc[pair.0] = pair.1
        }
        let jsonData = try! JSONSerialization.data(withJSONObject: data, options: .fragmentsAllowed)
        return String(data: jsonData, encoding: .utf8)!
    }

    // MARK: - Initial URL (E3-函数式链式决策)

    public func ko_getInitialURL() -> URL {
        let base = KoApp.default.ko_webIndexUrl
            .flatMap { URL(string: $0) != nil ? $0 : nil }
            ?? KoApp.default.ko_appWebUrl
        return URL(string: base + String(format: "?t=%.0f", Date().timeIntervalSince1970))!
    }
}
