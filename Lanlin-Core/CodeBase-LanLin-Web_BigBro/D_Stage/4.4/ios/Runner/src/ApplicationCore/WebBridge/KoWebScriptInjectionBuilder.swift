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

    public func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        
        let controller = WKUserContentController()
        ko_installUserScripts(into: controller)
        ko_installMessageHandlers(into: controller, delegate: delegate)
        return controller
    }

    /// 按状态机顺序注册所有注入脚本
    private func ko_installUserScripts(into controller: WKUserContentController) {
        let mandatory: [WKUserScript] = [ko_createConfigScript(), ko_createSafeAreaScript()]
        mandatory.forEach { controller.addUserScript($0) }
        ko_createLogoScript().map { controller.addUserScript($0) }
    }

    /// 通过消息处理器名称集合批量绑定 delegate
    private func ko_installMessageHandlers(into controller: WKUserContentController, delegate: WKScriptMessageHandler) {
        ko_collectMessageHandlerNames().forEach { controller.add(KoWeakScriptMessageHandler(delegate: delegate), name: $0) }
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
        var names: [String] = []
        names.append("Logout")
        names.append("OpenAppBrowser")
        names.append("OpenLink")
        names.append("LogPurchase")
        names.append("OpenAppStoreReview")
        names.append("OpenAppSettings")
        names.append("UpdateCoins")
        names.append("newTppClose")
        names.append("openVipService")
        names.append("recharge")
        names.append("DidMoveToMainPage")
        names.append("EnableEdgePan")
        names.append("OpenInternalWeb")
        names.append("CallNativeAction")
        names.append("UpdateLanguage")
        names.append("OpenAppPurchase")
        return names
    }

    public func ko_loginConfigJson() -> String {
        
        let providers: [(String, () -> Any)] = [
            ("http_headers", { self.ko_httpHeaders.ko_buildHttpHeadersDictionary() }),
            ("appBaseUrl", { self.ko_resolveBaseUrls() }),
            ("appPackageInfo", { self.ko_resolvePackageInfo() }),
            ("encConfigData", { KoApp.default.ko_encConfig ?? [:] }),
            ("strategyData", { KoApp.default.ko_strategy ?? [:] }),
            ("userInfo", { KoApp.default.ko_user ?? [:] }),
            ("isNewUser", { KoApp.default.ko_isNewUser ? "1" : "0" }),
            ("appId", { KoApp.default.ko_appId }),
            ("afKey", { KoApp.default.ko_afKey }),
            ("afConversion", { KoApp.default.ko_afConversion ?? [:] }),
            ("takeOverThirdPayWeb", { "1" }),
            ("takeOverFilePreviewWeb", { "1" }),
            ("takeOverBannerWeb", { "0" }),
            ("inviteCode", { KoApp.default.ko_inviteCode ?? "" }),
            ("defaultInviteCode", { KoApp.default.ko_defaultInviteCode }),
            ("supportRemotePush", { "1" }),
            ("pushConfigFinish", { KoRemotePushService.ko_shared.ko_pushConfigFinish ? "1" : "0" }),
            ("remotePushEnable", { KoRemotePushService.ko_shared.ko_remotePushEnable ? "1" : "0" }),
            ("supportWhatsappTg", { "1" }),
        ]
        let data = providers.reduce(into: [String: Any]()) { result, pair in
            result[pair.0] = pair.1()
        }
        let jsonData = try! JSONSerialization.data(withJSONObject: data, options: .fragmentsAllowed)
        return String(data: jsonData, encoding: .utf8)!
    }

    /// 从 KoApp 依赖中聚合基础 URL 映射
    private func ko_resolveBaseUrls() -> [String: String] {
        let app = KoApp.default
        return [
            "app": app.ko_app,
            "im": app.ko_im,
            "log": app.ko_log,
            "privacyLink": app.ko_privacy,
            "termsLink": app.ko_terms,
        ]
    }

    /// 从运行时环境依赖中聚合包信息
    private func ko_resolvePackageInfo() -> [String: String] {
        let displayName = (Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String)
            ?? ((Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String) ?? "")
        return [
            "lanId": Locale.current.languageCode ?? "en",
            "appName": displayName,
            "packageName": KoApp.default.ko_pkg,
        ]
    }

    public func ko_getInitialURL() -> URL {
        
        let candidates: [() -> String?] = [
            { KoApp.default.ko_webIndexUrl.flatMap { URL(string: $0) != nil ? $0 : nil } },
            { KoApp.default.ko_appWebUrl },
        ]
        let base = candidates.lazy.compactMap { $0() }.first!
        return URL(string: base + String(format: "?t=%.0f", Date().timeIntervalSince1970))!
    }
}
