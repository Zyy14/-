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
        ko_installDocumentScripts(into: userContentController)
        ko_bindMessageChannels(userContentController, delegate)
        return userContentController
    }

    // MARK: - Config JSON

    func ko_loginConfigJson() -> String {
        let deps = ko_gatherRuntimeDependencies()

        var data: [String: Any] = [:]
        data["http_headers"] = deps["headers"]
        data["appBaseUrl"] = deps["appBaseUrl"]
        data["appPackageInfo"] = deps["appPackageInfo"]
        data["encConfigData"] = deps["encConfigData"]
        data["strategyData"] = deps["strategyData"]
        data["userInfo"] = deps["userInfo"]
        data["isNewUser"] = deps["isNewUser"]
        data["appId"] = deps["appId"]
        data["afKey"] = deps["afKey"]
        data["afConversion"] = deps["afConversion"]
        data["takeOverThirdPayWeb"] = "1"
        data["takeOverFilePreviewWeb"] = "1"
        data["takeOverBannerWeb"] = "0"
        data["inviteCode"] = deps["inviteCode"]
        data["defaultInviteCode"] = deps["defaultInviteCode"]
        data["supportRemotePush"] = "1"
        data["pushConfigFinish"] = deps["pushConfigFinish"]
        data["remotePushEnable"] = deps["remotePushEnable"]
        data["supportWhatsappTg"] = "1"

        guard let jsonData = KoJSONAdapter.ko_toData(data),
              let jsonString = String(data: jsonData, encoding: .utf8) else {
            return "{}"
        }
        return jsonString
    }

    // MARK: - Initial URL

    func ko_getInitialURL() -> URL {
        var candidates: [String] = []
        if let u = KoApp.default.ko_webIndexUrl, URL(string: u) != nil {
            candidates.append(u)
        }
        candidates.append(KoApp.default.ko_appWebUrl)

        var url = candidates.first ?? KoApp.default.ko_appWebUrl
        url = url + String(format: "?t=%.0f", Date().timeIntervalSince1970)
        return URL(string: url)!
    }

    // MARK: - JS Callback Scripts

    func ko_handleBind(_ info: [String: Any]) -> String? {
        guard let data = KoJSONAdapter.ko_toData(info),
              let jsonString = String(data: data, encoding: .utf8) else {
            return nil
        }

        let buffer = NSMutableString(string: jsonString)
        _ = buffer.replaceOccurrences(of: "\\", with: "\\\\", options: .literal, range: NSRange(location: 0, length: buffer.length))
        _ = buffer.replaceOccurrences(of: "'", with: "\\'", options: .literal, range: NSRange(location: 0, length: buffer.length))
        _ = buffer.replaceOccurrences(of: "\n", with: "\\n", options: .literal, range: NSRange(location: 0, length: buffer.length))
        let safeString = buffer as String

        return "inviteCodeBindResult(" +
            "'" +
            safeString +
            "'" +
            ");"
    }

    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        let succeeded = (data["result"] as? Bool) ?? false
        if succeeded {
            let json = ko_loginConfigJson()
            let escapedJsonString = json
                .components(separatedBy: "\\").joined(separator: "\\\\")
                .components(separatedBy: "\"").joined(separator: "\\\"")

            let successScript = "backgroundLoginSuccess(" +
                "\"" +
                escapedJsonString +
                "\"" +
                ");"

            return (true, nil, successScript)
        }

        return (false, data["msg"] as? String, nil)
    }

    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]?) -> String? {
        var resultDict: [String: Any] = extraData ?? [:]
        if resultDict["code"] == nil {
            resultDict["code"] = code
        }
        if resultDict["actionId"] == nil {
            resultDict["actionId"] = actionId
        }

        let callbackDict: [String: Any] = [
            "action": action,
            "result": resultDict
        ]

        guard let jsonData = KoJSONAdapter.ko_toData(callbackDict),
              let jsonString = String(data: jsonData, encoding: .utf8) else {
            return nil
        }

        let buffer = NSMutableString(string: jsonString)
        _ = buffer.replaceOccurrences(of: "\\", with: "\\\\", options: .literal, range: NSRange(location: 0, length: buffer.length))
        _ = buffer.replaceOccurrences(of: "\"", with: "\\\"", options: .literal, range: NSRange(location: 0, length: buffer.length))
        _ = buffer.replaceOccurrences(of: "'", with: "\\'", options: .literal, range: NSRange(location: 0, length: buffer.length))
        _ = buffer.replaceOccurrences(of: "\n", with: "\\n", options: .literal, range: NSRange(location: 0, length: buffer.length))
        let safeString = buffer as String

        return "onNativeActionResult(" +
            "\"" +
            safeString +
            "\"" +
            ");"
    }

    func ko_buildIapLogScript(json: String) -> String {
        let escapedJsonString = json
            .components(separatedBy: "\\").joined(separator: "\\\\")
            .components(separatedBy: "\"").joined(separator: "\\\"")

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

    // 分层安装：文档级脚本经工厂包装后逐个注入内容控制器
    private func ko_installDocumentScripts(into controller: WKUserContentController) {
        controller.addUserScript(ko_makeDocumentScript(from: ko_configSource()))
        controller.addUserScript(ko_makeDocumentScript(from: ko_safeAreaSource()))
        if let logo = ko_logoSource() {
            controller.addUserScript(ko_makeDocumentScript(from: logo))
        }
    }

    // 工厂：把脚本源码统一封装为文档开始时注入的 WKUserScript
    private func ko_makeDocumentScript(from source: String) -> WKUserScript {
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    // 命令式注册：逐条把 JS 消息通道挂到内容控制器上
    private func ko_bindMessageChannels(_ controller: WKUserContentController, _ delegate: WKScriptMessageHandler) {
        let register: (String) -> Void = { name in
            controller.add(KoWeakScriptMessageHandler(delegate: delegate), name: name)
        }
        register("Logout")
        register("OpenAppBrowser")
        register("OpenLink")
        register("LogPurchase")
        register("OpenAppStoreReview")
        register("OpenAppSettings")
        register("UpdateCoins")
        register("newTppClose")
        register("openVipService")
        register("recharge")
        register("DidMoveToMainPage")
        register("EnableEdgePan")
        register("OpenInternalWeb")
        register("CallNativeAction")
        register("UpdateLanguage")
        register("OpenAppPurchase")
    }

    // 生成配置对象脚本源码
    private func ko_configSource() -> String {
        return String(format: "window.appConfigOptions = %@;", ko_loginConfigJson())
    }

    // 生成安全区脚本源码
    private func ko_safeAreaSource() -> String {
        let safeAreaInsets = UIApplication.shared.windows.first?.safeAreaInsets
        var source = "window.safeAreaInsets = { "
        source += String(format: "top: %@, ", String(format: "%.0f", safeAreaInsets?.top ?? 0))
        source += String(format: "bottom: %@, ", String(format: "%.0f", safeAreaInsets?.bottom ?? 0))
        source += String(format: "left: %@, ", String(format: "%.0f", safeAreaInsets?.left ?? 0))
        source += String(format: "right: %@ ", String(format: "%.0f", safeAreaInsets?.right ?? 0))
        source += "};"
        return source
    }

    // 生成应用图标脚本源码，图片缺失时返回空
    private func ko_logoSource() -> String? {
        guard let image = UIImage(named: KoApp.default.ko_roundLogoName),
              let imageData = image.jpegData(compressionQuality: 0.2) else {
            return nil
        }

        let base64String = "data:image/jpeg;base64," + imageData.base64EncodedString()
        return "window.appIconBase64 = " +
            "'" +
            base64String +
            "'" +
            ";"
    }

    // 依赖聚合层：集中读取运行时外部依赖并注入给配置构建
    private func ko_gatherRuntimeDependencies() -> [String: Any] {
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

        var deps: [String: Any] = [:]
        deps["headers"] = ko_networkMiddleware.ko_buildHeaders()
        deps["appBaseUrl"] = appBaseUrl
        deps["appPackageInfo"] = appPackageInfo
        deps["encConfigData"] = KoApp.default.ko_encConfig ?? [:]
        deps["strategyData"] = KoApp.default.ko_strategy ?? [:]
        deps["userInfo"] = KoApp.default.ko_user ?? [:]
        deps["isNewUser"] = KoApp.default.ko_isNewUser ? "1" : "0"
        deps["appId"] = KoApp.default.ko_appId
        deps["afKey"] = KoApp.default.ko_afKey
        deps["afConversion"] = KoApp.default.ko_afConversion ?? [:]
        deps["inviteCode"] = KoApp.default.ko_inviteCode ?? ""
        deps["defaultInviteCode"] = KoApp.default.ko_defaultInviteCode
        deps["pushConfigFinish"] = KoRemotePushMiddleware.ko_shared.ko_pushConfigFinish ? "1" : "0"
        deps["remotePushEnable"] = KoRemotePushMiddleware.ko_shared.ko_remotePushEnable ? "1" : "0"
        return deps
    }
}
