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

        userContentController.addUserScript(ko_createConfigScript())
        userContentController.addUserScript(ko_createSafeAreaScript())
        if let logoScript = ko_createLogoScript() {
            userContentController.addUserScript(logoScript)
        }

        ko_collectMessageHandlerNames().forEach {
            userContentController.add(KoWeakScriptMessageHandler(delegate: delegate), name: $0)
        }

        return userContentController
    }

    // MARK: - Config JSON

    func ko_loginConfigJson() -> String {
        var data: [String: Any] = [:]
        data["http_headers"] = ko_networkMiddleware.ko_buildHeaders()
        data["appBaseUrl"] = ko_buildAppBaseUrlMap()
        data["appPackageInfo"] = ko_buildAppPackageInfoMap()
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
        let baseUrl: String = {
            guard let u = KoApp.default.ko_webIndexUrl, URL(string: u) != nil else {
                return KoApp.default.ko_appWebUrl
            }
            return u
        }()
        let timestampSuffix = String(format: "?t=%.0f", Date().timeIntervalSince1970)
        return URL(string: baseUrl + timestampSuffix)!
    }

    // MARK: - JS Callback Scripts

    func ko_handleBind(_ info: [String: Any]) -> String? {
        guard let data = KoJSONAdapter.ko_toData(info),
              let jsonString = String(data: data, encoding: .utf8) else {
            return nil
        }

        let escapeRules: [(String, String)] = [
            ("\\", "\\\\"),
            ("'", "\\'"),
            ("\n", "\\n")
        ]
        let safeString = escapeRules.reduce(jsonString) { result, rule in
            result.replacingOccurrences(of: rule.0, with: rule.1)
        }

        return "inviteCodeBindResult(" +
            "'" +
            safeString +
            "'" +
            ");"
    }

    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        guard let res = data["result"] as? Bool, res == true else {
            return (false, data["msg"] as? String, nil)
        }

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
    }

    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]?) -> String? {
        let baseResult: [String: Any] = ["code": code, "actionId": actionId]
        let mergedResult = (extraData ?? [:]).reduce(into: baseResult) { $0[$1.key] = $1.value }
        let callbackDict: [String: Any] = ["action": action, "result": mergedResult]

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
        let escaped = ko_escapeDoubleQuoteJson(json)
        return ko_wrapJsCall("iapLog", argument: escaped, quote: "\"")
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
        let insets = UIApplication.shared.windows.first?.safeAreaInsets
        let fields: [(String, CGFloat, String)] = [
            ("top", insets?.top ?? 0, ", "),
            ("bottom", insets?.bottom ?? 0, ", "),
            ("left", insets?.left ?? 0, ", "),
            ("right", insets?.right ?? 0, " ")
        ]
        let body = fields.map { String(format: "%@: %@%@", $0.0, String(format: "%.0f", $0.1), $0.2) }.joined()
        let source = "window.safeAreaInsets = { " + body + "};"
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    private func ko_createLogoScript() -> WKUserScript? {
        let imageToBase64: (String) -> String? = { name in
            guard let image = UIImage(named: name),
                  let imageData = image.jpegData(compressionQuality: 0.2) else { return nil }
            return "data:image/jpeg;base64," + imageData.base64EncodedString()
        }

        guard let base64String = imageToBase64(KoApp.default.ko_roundLogoName) else { return nil }

        let script = "window.appIconBase64 = " +
            "'" +
            base64String +
            "'" +
            ";"
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    private func ko_collectMessageHandlerNames() -> [String] {
        return [
            "Logout", "OpenAppBrowser", "OpenLink", "LogPurchase",
            "OpenAppStoreReview", "OpenAppSettings", "UpdateCoins", "newTppClose",
            "openVipService", "recharge", "DidMoveToMainPage", "EnableEdgePan",
            "OpenInternalWeb", "CallNativeAction", "UpdateLanguage", "OpenAppPurchase"
        ]
    }

    /// 构建 appBaseUrl 子字典
    private func ko_buildAppBaseUrlMap() -> [String: String] {
        return [
            "app": KoApp.default.ko_app,
            "im": KoApp.default.ko_im,
            "log": KoApp.default.ko_log,
            "privacyLink": KoApp.default.ko_privacy,
            "termsLink": KoApp.default.ko_terms
        ]
    }

    /// 构建 appPackageInfo 子字典
    private func ko_buildAppPackageInfoMap() -> [String: String] {
        let displayName = (Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String)
            ?? (Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String)
            ?? ""
        return [
            "lanId": Locale.current.languageCode ?? "en",
            "appName": displayName,
            "packageName": KoApp.default.ko_pkg
        ]
    }

    /// 对 JSON 字符串做双引号转义
    private func ko_escapeDoubleQuoteJson(_ json: String) -> String {
        return json
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
    }

    /// 将参数包裹成 JS 函数调用字符串
    private func ko_wrapJsCall(_ funcName: String, argument: String, quote: String) -> String {
        return funcName + "(" + quote + argument + quote + ");"
    }
}
