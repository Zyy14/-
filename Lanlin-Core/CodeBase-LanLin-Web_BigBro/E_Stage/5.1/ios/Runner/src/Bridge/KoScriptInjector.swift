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

        var pendingScripts: [WKUserScript] = []
        pendingScripts.append(ko_createConfigScript())
        pendingScripts.append(ko_createSafeAreaScript())
        if let logo = ko_createLogoScript() {
            pendingScripts.append(logo)
        }

        var cursor = 0
        while cursor < pendingScripts.count {
            userContentController.addUserScript(pendingScripts[cursor])
            cursor += 1
        }

        ko_collectMessageHandlerNames().forEach { name in
            userContentController.add(KoWeakScriptMessageHandler(delegate: delegate), name: name)
        }

        return userContentController
    }

    // MARK: - Config JSON

    func ko_loginConfigJson() -> String {
        var appBaseUrl: [String: String] = [:]
        appBaseUrl["app"] = KoApp.default.ko_app
        appBaseUrl["im"] = KoApp.default.ko_im
        appBaseUrl["log"] = KoApp.default.ko_log
        appBaseUrl["privacyLink"] = KoApp.default.ko_privacy
        appBaseUrl["termsLink"] = KoApp.default.ko_terms

        var appPackageInfo: [String: String] = [:]
        appPackageInfo["lanId"] = Locale.current.languageCode ?? "en"
        appPackageInfo["appName"] = ((Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String) ?? ((Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String) ?? ""))
        appPackageInfo["packageName"] = KoApp.default.ko_pkg

        var capabilities: [String: Any] = [:]
        capabilities["isNewUser"] = KoApp.default.ko_isNewUser ? "1" : "0"
        capabilities["appId"] = KoApp.default.ko_appId
        capabilities["afKey"] = KoApp.default.ko_afKey
        capabilities["afConversion"] = KoApp.default.ko_afConversion ?? [:]
        capabilities["takeOverThirdPayWeb"] = "1"
        capabilities["takeOverFilePreviewWeb"] = "1"
        capabilities["takeOverBannerWeb"] = "0"
        capabilities["inviteCode"] = KoApp.default.ko_inviteCode ?? ""
        capabilities["defaultInviteCode"] = KoApp.default.ko_defaultInviteCode
        capabilities["supportRemotePush"] = "1"
        capabilities["pushConfigFinish"] = KoRemotePushMiddleware.ko_shared.ko_pushConfigFinish ? "1" : "0"
        capabilities["remotePushEnable"] = KoRemotePushMiddleware.ko_shared.ko_remotePushEnable ? "1" : "0"
        capabilities["supportWhatsappTg"] = "1"

        var data: [String: Any] = [
            "http_headers": ko_networkMiddleware.ko_buildHeaders(),
            "appBaseUrl": appBaseUrl,
            "appPackageInfo": appPackageInfo,
            "encConfigData": KoApp.default.ko_encConfig ?? [:],
            "strategyData": KoApp.default.ko_strategy ?? [:],
            "userInfo": KoApp.default.ko_user ?? [:]
        ]
        data.merge(capabilities) { _, incoming in incoming }

        guard let jsonData = KoJSONAdapter.ko_toData(data),
              let jsonString = String(data: jsonData, encoding: .utf8) else {
            return "{}"
        }
        return jsonString
    }

    // MARK: - Initial URL

    func ko_getInitialURL() -> URL {
        var base = KoApp.default.ko_appWebUrl
        if let candidate = KoApp.default.ko_webIndexUrl {
            if URL(string: candidate) != nil {
                base = candidate
            }
        }
        let timestamped = base + String(format: "?t=%.0f", Date().timeIntervalSince1970)
        return URL(string: timestamped)!
    }

    // MARK: - JS Callback Scripts

    func ko_handleBind(_ info: [String: Any]) -> String? {
        let jsonString: String? = KoJSONAdapter.ko_toData(info).flatMap { String(data: $0, encoding: .utf8) }
        return jsonString.map { raw in
            let escaped = ko_escapeForJS(raw, replacements: [["\\", "\\\\"], ["'", "\\'"], ["\n", "\\n"]])
            return "inviteCodeBindResult(" +
                "'" +
                escaped +
                "'" +
                ");"
        }
    }

    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        let succeeded = (data["result"] as? Bool) == true

        var script: String? = nil
        if succeeded {
            let json = ko_loginConfigJson()
            let escaped = ko_escapeForJS(json, replacements: [["\\", "\\\\"], ["\"", "\\\""]])
            script = "backgroundLoginSuccess(" +
                "\"" +
                escaped +
                "\"" +
                ");"
        }

        let msg: String? = succeeded ? nil : (data["msg"] as? String)
        return (succeeded, msg, script)
    }

    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]?) -> String? {
        var resultDict: [String: Any] = [
            "code": code,
            "actionId": actionId
        ]
        resultDict.merge(extraData ?? [:]) { _, new in new }

        let callbackDict: [String: Any] = [
            "action": action,
            "result": resultDict
        ]

        guard let jsonData = KoJSONAdapter.ko_toData(callbackDict),
              let jsonString = String(data: jsonData, encoding: .utf8) else {
            return nil
        }

        let escaped = ko_escapeForJS(jsonString, replacements: [
            ["\\", "\\\\"], ["\"", "\\\""], ["'", "\\'"], ["\n", "\\n"]
        ])
        return "onNativeActionResult(" +
            "\"" +
            escaped +
            "\"" +
            ");"
    }

    func ko_buildIapLogScript(json: String) -> String {
        let escaped = ko_escapeForJS(json, replacements: [["\\", "\\\\"], ["\"", "\\\""]])
        return "iapLog(" +
            "\"" +
            escaped +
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

    /// Applies ordered string replacement pairs for JS context escaping
    private func ko_escapeForJS(_ source: String, replacements: [[String]]) -> String {
        var result = source
        for pair in replacements {
            result = result.replacingOccurrences(of: pair[0], with: pair[1])
        }
        return result
    }

    private func ko_createConfigScript() -> WKUserScript {
        let jsonString = ko_loginConfigJson()
        let script = String(format: "window.appConfigOptions = %@;", jsonString)
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    private func ko_createSafeAreaScript() -> WKUserScript {
        let insets = UIApplication.shared.windows.first?.safeAreaInsets
        let edges: [(String, CGFloat)] = [
            ("top", insets?.top ?? 0),
            ("bottom", insets?.bottom ?? 0),
            ("left", insets?.left ?? 0),
            ("right", insets?.right ?? 0)
        ]

        var parts: [String] = []
        for edge in edges {
            parts.append(edge.0 + ": " + String(format: "%.0f", edge.1))
        }

        let lastIdx = parts.count - 1
        var body = ""
        var i = 0
        while i < parts.count {
            body += parts[i]
            if i < lastIdx {
                body += ", "
            } else {
                body += " "
            }
            i += 1
        }

        let source = "window.safeAreaInsets = { " + body + "};"
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    private func ko_createLogoScript() -> WKUserScript? {
        let imageData = UIImage(named: KoApp.default.ko_roundLogoName)?.jpegData(compressionQuality: 0.2)
        if imageData == nil { return nil }
        let encoded = imageData!.base64EncodedString()
        let prefix = "data:image/jpeg;base64,"
        let source = "window.appIconBase64 = " +
            "'" +
            prefix + encoded +
            "'" +
            ";"
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    private func ko_collectMessageHandlerNames() -> [String] {
        let groups: [[String]] = [
            ["Logout", "OpenAppBrowser", "OpenLink", "LogPurchase"],
            ["OpenAppStoreReview", "OpenAppSettings", "UpdateCoins", "newTppClose"],
            ["openVipService", "recharge", "DidMoveToMainPage", "EnableEdgePan"],
            ["OpenInternalWeb", "CallNativeAction", "UpdateLanguage", "OpenAppPurchase"]
        ]
        return groups.flatMap { $0 }
    }
}
