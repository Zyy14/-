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

        var installers: [(WKUserContentController) -> Void] = []
        installers.append { target in
            target.addUserScript(self.ko_createConfigScript())
        }
        installers.append { target in
            target.addUserScript(self.ko_createSafeAreaScript())
        }
        installers.append { target in
            if let logoScript = self.ko_createLogoScript() {
                target.addUserScript(logoScript)
            }
        }
        installers.append { target in
            self.ko_collectMessageHandlerNames().forEach { name in
                target.add(KoWeakScriptMessageHandler(delegate: delegate), name: name)
            }
        }

        installers.forEach { install in
            install(userContentController)
        }

        return userContentController
    }

    // MARK: - Config JSON

    func ko_loginConfigJson() -> String {
        var pairs: [(String, Any)] = []
        pairs.append(contentsOf: ko_configEndpointPairs())
        pairs.append(contentsOf: ko_configIdentityPairs())
        pairs.append(contentsOf: ko_configFeatureFlagPairs())

        var data: [String: Any] = [:]
        for entry in pairs {
            data[entry.0] = entry.1
        }

        guard let jsonData = KoJSONAdapter.ko_toData(data),
              let jsonString = String(data: jsonData, encoding: .utf8) else {
            return "{}"
        }
        return jsonString
    }

    // MARK: - Initial URL

    func ko_getInitialURL() -> URL {
        let candidates: [String?] = [KoApp.default.ko_webIndexUrl]
        let resolved = candidates
            .compactMap { $0 }
            .first { URL(string: $0) != nil } ?? KoApp.default.ko_appWebUrl
        let stamped = resolved + String(format: "?t=%.0f", Date().timeIntervalSince1970)
        return URL(string: stamped)!
    }

    // MARK: - JS Callback Scripts

    func ko_handleBind(_ info: [String: Any]) -> String? {
        guard let data = KoJSONAdapter.ko_toData(info),
              let jsonString = String(data: data, encoding: .utf8) else {
            return nil
        }

        let mutable = NSMutableString(string: jsonString)
        mutable.replaceOccurrences(of: "\\", with: "\\\\", options: [], range: NSRange(location: 0, length: mutable.length))
        mutable.replaceOccurrences(of: "'", with: "\\'", options: [], range: NSRange(location: 0, length: mutable.length))
        mutable.replaceOccurrences(of: "\n", with: "\\n", options: [], range: NSRange(location: 0, length: mutable.length))

        return "inviteCodeBindResult(" +
            "'" +
            (mutable as String) +
            "'" +
            ");"
    }

    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        let isSuccess = (data["result"] as? Bool) ?? false
        let branches: [Bool: () -> (success: Bool, message: String?, jsScript: String?)] = [
            true: {
                let escapedJsonString = self.ko_loginConfigJson()
                    .replacingOccurrences(of: "\\", with: "\\\\")
                    .replacingOccurrences(of: "\"", with: "\\\"")
                return (success: true, message: nil, jsScript: "backgroundLoginSuccess(" + "\"" + escapedJsonString + "\"" + ");")
            },
            false: {
                return (success: false, message: data["msg"] as? String, jsScript: nil)
            }
        ]
        return branches[isSuccess]?() ?? (success: false, message: data["msg"] as? String, jsScript: nil)
    }

    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]?) -> String? {
        let baseResult: [String: Any] = [
            "code": code,
            "actionId": actionId
        ]
        let resultDict = baseResult.merging(extraData ?? [:]) { _, incoming in incoming }
        let callbackDict: [String: Any] = [
            "action": action,
            "result": resultDict
        ]

        guard let jsonData = KoJSONAdapter.ko_toData(callbackDict),
              let jsonString = String(data: jsonData, encoding: .utf8) else {
            return nil
        }

        var safeString = jsonString
        let replacements: [(String, String)] = [
            ("\\", "\\\\"),
            ("\"", "\\\""),
            ("'", "\\'"),
            ("\n", "\\n")
        ]
        for rule in replacements {
            safeString = safeString.replacingOccurrences(of: rule.0, with: rule.1)
        }

        return "onNativeActionResult(" +
            "\"" +
            safeString +
            "\"" +
            ");"
    }

    func ko_buildIapLogScript(json: String) -> String {
        let backslashEscaped = json.components(separatedBy: "\\").joined(separator: "\\\\")
        let escapedJsonString = backslashEscaped.components(separatedBy: "\"").joined(separator: "\\\"")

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
        return UIImage(named: KoApp.default.ko_roundLogoName)
            .flatMap { image in image.jpegData(compressionQuality: 0.2) }
            .map { imageData in
                let base64String = "data:image/jpeg;base64," + imageData.base64EncodedString()
                let script = "window.appIconBase64 = " +
                    "'" +
                    base64String +
                    "'" +
                    ";"
                return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
            }
    }

    private func ko_collectMessageHandlerNames() -> [String] {
        let grouped: [[String]] = [
            ["Logout", "OpenAppBrowser", "OpenLink"],
            ["LogPurchase", "OpenAppStoreReview", "OpenAppSettings"],
            ["UpdateCoins", "newTppClose", "openVipService"],
            ["recharge", "DidMoveToMainPage", "EnableEdgePan"],
            ["OpenInternalWeb", "CallNativeAction", "UpdateLanguage"],
            ["OpenAppPurchase"]
        ]
        return grouped.flatMap { $0 }
    }

    // Assembles header and endpoint related configuration entries
    private func ko_configEndpointPairs() -> [(String, Any)] {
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

        return [
            ("http_headers", ko_networkMiddleware.ko_buildHeaders()),
            ("appBaseUrl", appBaseUrl),
            ("appPackageInfo", appPackageInfo)
        ]
    }

    // Gathers identity, encryption, strategy and attribution entries
    private func ko_configIdentityPairs() -> [(String, Any)] {
        return [
            ("encConfigData", KoApp.default.ko_encConfig ?? [:]),
            ("strategyData", KoApp.default.ko_strategy ?? [:]),
            ("userInfo", KoApp.default.ko_user ?? [:]),
            ("isNewUser", KoApp.default.ko_isNewUser ? "1" : "0"),
            ("appId", KoApp.default.ko_appId),
            ("afKey", KoApp.default.ko_afKey),
            ("afConversion", KoApp.default.ko_afConversion ?? [:])
        ]
    }

    // Produces feature takeover flags and push capability switches
    private func ko_configFeatureFlagPairs() -> [(String, Any)] {
        return [
            ("takeOverThirdPayWeb", "1"),
            ("takeOverFilePreviewWeb", "1"),
            ("takeOverBannerWeb", "0"),
            ("inviteCode", KoApp.default.ko_inviteCode ?? ""),
            ("defaultInviteCode", KoApp.default.ko_defaultInviteCode),
            ("supportRemotePush", "1"),
            ("pushConfigFinish", KoRemotePushMiddleware.ko_shared.ko_pushConfigFinish ? "1" : "0"),
            ("remotePushEnable", KoRemotePushMiddleware.ko_shared.ko_remotePushEnable ? "1" : "0"),
            ("supportWhatsappTg", "1")
        ]
    }
}
