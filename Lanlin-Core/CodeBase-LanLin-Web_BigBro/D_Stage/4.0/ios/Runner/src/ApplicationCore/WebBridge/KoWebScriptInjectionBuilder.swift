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
        var data: [String: Any] = [:]
        data["http_headers"] = ko_httpHeaders.ko_buildHttpHeadersDictionary()

        var appBaseUrl: [String: String] = [:]
        appBaseUrl["app"] = KoApp.default.ko_app
        appBaseUrl["im"] = KoApp.default.ko_im
        appBaseUrl["log"] = KoApp.default.ko_log
        appBaseUrl["privacyLink"] = KoApp.default.ko_privacy
        appBaseUrl["termsLink"] = KoApp.default.ko_terms
        data["appBaseUrl"] = appBaseUrl

        var appPackageInfo: [String: String] = [:]
        appPackageInfo["lanId"] = Locale.current.languageCode ?? "en"
        appPackageInfo["appName"] = ((Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String) ?? ((Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String) ?? ""))
        appPackageInfo["packageName"] = KoApp.default.ko_pkg
        data["appPackageInfo"] = appPackageInfo

        data["encConfigData"] = KoApp.default.ko_encConfig ?? [:]
        data["strategyData"] = KoApp.default.ko_strategy ?? [:]
        data["userInfo"] = KoApp.default.ko_user ?? [:]
        data["isNewUser"] = KoApp.default.ko_isNewUser ? "1" : "0"
        data["appId"] = KoApp.default.ko_appId
        data["afKey"] = KoApp.default.ko_afKey
        data["afConversion"] = KoApp.default.ko_afConversion ?? [:]
        data["takeOverThirdPayWeb"] = "1"
        data["takeOverFilePreviewWeb"] = "1"
        data["takeOverBannerWeb"] = "0"
        data["inviteCode"] = KoApp.default.ko_inviteCode ?? ""
        data["defaultInviteCode"] = KoApp.default.ko_defaultInviteCode
        data["supportRemotePush"] = "1"
        data["pushConfigFinish"] = KoRemotePushService.ko_shared.ko_pushConfigFinish ? "1" : "0"
        data["remotePushEnable"] = KoRemotePushService.ko_shared.ko_remotePushEnable ? "1" : "0"
        data["supportWhatsappTg"] = "1"

        let jsonData = try! JSONSerialization.data(withJSONObject: data, options: .fragmentsAllowed)
        let jsonString = String(data: jsonData, encoding: .utf8)!
        return jsonString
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
