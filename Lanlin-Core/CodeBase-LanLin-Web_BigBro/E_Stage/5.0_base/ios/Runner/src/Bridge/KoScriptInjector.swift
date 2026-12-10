//
//  KoScriptInjector.swift
//  Runner
//

import UIKit
import WebKit

public class KoScriptInjector {

    private let ko_networkMiddleware: KoNetworkMiddleware

    init(networkMiddleware: KoNetworkMiddleware) {
        self.ko_networkMiddleware = networkMiddleware
    }

    // MARK: - UserContentController

    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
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

    // MARK: - Config JSON

    func ko_loginConfigJson() -> String {
        var data: [String: Any] = [:]
        data["http_headers"] = ko_networkMiddleware.ko_buildHeaders()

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
        data["pushConfigFinish"] = KoRemotePushMiddleware.ko_shared.ko_pushConfigFinish ? "1" : "0"
        data["remotePushEnable"] = KoRemotePushMiddleware.ko_shared.ko_remotePushEnable ? "1" : "0"
        data["supportWhatsappTg"] = "1"

        guard let jsonData = KoJSONAdapter.ko_toData(data),
              let jsonString = String(data: jsonData, encoding: .utf8) else {
            return "{}"
        }
        return jsonString
    }

    // MARK: - Initial URL

    func ko_getInitialURL() -> URL {
        var url: String
        if let u = KoApp.default.ko_webIndexUrl, let _ = URL(string: u) {
            url = u
        } else {
            url = KoApp.default.ko_appWebUrl
        }
        url = url + String(format: "?t=%.0f", Date().timeIntervalSince1970)
        return URL(string: url)!
    }

    // MARK: - JS Callback Scripts

    func ko_handleBind(_ info: [String: Any]) -> String? {
        guard let data = KoJSONAdapter.ko_toData(info),
              let jsonString = String(data: data, encoding: .utf8) else {
            return nil
        }

        let safeString = jsonString
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "'", with: "\\'")
            .replacingOccurrences(of: "\n", with: "\\n")

        return "inviteCodeBindResult(" +
            "'" +
            safeString +
            "'" +
            ");"
    }

    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        if let res = data["result"] as? Bool, res == true {
            let json = ko_loginConfigJson()
            let escapedJsonString = json
                .replacingOccurrences(of: "\\", with: "\\\\")
                .replacingOccurrences(of: "\"", with: "\\\"")

            let successScript = "backgroundLoginSuccess(" +
                "\"" +
                escapedJsonString +
                "\"" +
                ");"

            return (true, nil, successScript)
        } else {
            let message = data["msg"] as? String
            return (false, message, nil)
        }
    }

    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]?) -> String? {
        var resultDict: [String: Any] = [
            "code": code,
            "actionId": actionId
        ]
        if let extraData = extraData {
            for (key, value) in extraData {
                resultDict[key] = value
            }
        }

        let callbackDict: [String: Any] = [
            "action": action,
            "result": resultDict
        ]

        guard let jsonData = KoJSONAdapter.ko_toData(callbackDict),
              let jsonString = String(data: jsonData, encoding: .utf8) else {
            return nil
        }

        let safeString = jsonString
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
            .replacingOccurrences(of: "'", with: "\\'")
            .replacingOccurrences(of: "\n", with: "\\n")

        return "onNativeActionResult(" +
            "\"" +
            safeString +
            "\"" +
            ");"
    }

    func ko_buildIapLogScript(json: String) -> String {
        let escapedJsonString = json
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")

        return "iapLog(" +
            "\"" +
            escapedJsonString +
            "\"" +
            ");"
    }

    func ko_buildAppLifecycleScript(state: String) -> String {
        return "window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: " +
            "'" +
            state +
            "'" +
            "}}));"
    }

    func ko_buildScreenshotScript() -> String {
        return "window.dispatchEvent( new CustomEvent( 'onScreenShot', { detail: JSON.stringify({ data: true }) } ) );"
    }

    func ko_buildScreenRecordingScript(isRecording: Bool) -> String {
        return String(format: "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: %@ }) } ) )", String(describing: isRecording))
    }

    func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        return String(format: "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: %@, duration: %@ } }));", String(describing: height), String(describing: height == 0 ? 0 : duration))
    }

    // MARK: - Private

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
}
