//
//  KoWebJavaScriptCallbackBuilder.swift
//  Runner
//
//  H5 回调脚本拼装（从 KoWebViewModel 拆分）。
//

import Foundation

public class KoWebJavaScriptCallbackBuilder {

    private let ko_scriptInjection: KoWebScriptInjectionBuilder

    public init(scriptInjection: KoWebScriptInjectionBuilder) {
        self.ko_scriptInjection = scriptInjection
    }

    public func ko_handleBind(_ info: [String: Any]) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: info, options: []),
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

    public func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        if let res = data["result"] as? Bool, res == true {
            let json = ko_scriptInjection.ko_loginConfigJson()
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

    public func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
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

        guard let jsonData = try? JSONSerialization.data(withJSONObject: callbackDict),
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

    public func ko_buildIapLogScript(json: String) -> String {
        let escapedJsonString = json
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")

        return "iapLog(" +
            "\"" +
            escapedJsonString +
            "\"" +
            ");"
    }

    public func ko_buildAppLifecycleScript(state: String) -> String {
        return "window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: " +
            "'" +
            state +
            "'" +
            "}}));"
    }

    public func ko_buildScreenshotScript() -> String {
        return "window.dispatchEvent( new CustomEvent( 'onScreenShot', { detail: JSON.stringify({ data: true }) } ) );"
    }

    public func ko_buildScreenRecordingScript(isRecording: Bool) -> String {
        return String(format: "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: %@ }) } ) )", String(describing: isRecording))
    }

    public func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        return String(format: "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: %@, duration: %@ } }));", String(describing: height), String(describing: height == 0 ? 0 : duration))
    }
}
