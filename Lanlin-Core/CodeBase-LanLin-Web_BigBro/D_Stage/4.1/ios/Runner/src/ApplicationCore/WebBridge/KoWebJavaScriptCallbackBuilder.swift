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

    /// 单引号上下文的转义规则表
    private let ko_singleQuoteEscapeRules: [(String, String)] = [
        ("\\", "\\\\"),
        ("'", "\\'"),
        ("\n", "\\n")
    ]

    /// 双引号上下文的转义规则表
    private let ko_doubleQuoteEscapeRules: [(String, String)] = [
        ("\\", "\\\\"),
        ("\"", "\\\"")
    ]

    /// 通过规则表对字符串进行管道式转义
    private func ko_applyEscapeRules(_ rules: [(String, String)], to input: String) -> String {
        return rules.reduce(input) { result, rule in
            result.replacingOccurrences(of: rule.0, with: rule.1)
        }
    }

    /// 将字典序列化为 JSON 字符串
    private func ko_serializeToJson(_ dict: [String: Any]) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: dict, options: []),
              let jsonString = String(data: data, encoding: .utf8) else {
            return nil
        }
        return jsonString
    }

    public func ko_handleBind(_ info: [String: Any]) -> String? {
        /* 原实现保留：
        guard let data = try? JSONSerialization.data(withJSONObject: info, options: []),
              let jsonString = String(data: data, encoding: .utf8) else {
            return nil
        }
        let safeString = jsonString
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "'", with: "\\'")
            .replacingOccurrences(of: "\n", with: "\\n")
        return "inviteCodeBindResult(" + "'" + safeString + "'" + ");"
        */
        guard let raw = ko_serializeToJson(info) else { return nil }
        let safe = ko_applyEscapeRules(ko_singleQuoteEscapeRules, to: raw)
        return "inviteCodeBindResult(" + "'" + safe + "'" + ");"
    }

    /// 构造登录成功的 JS 脚本
    private func ko_buildLoginSuccessScript() -> String {
        let json = ko_scriptInjection.ko_loginConfigJson()
        let escaped = ko_applyEscapeRules(ko_doubleQuoteEscapeRules, to: json)
        return "backgroundLoginSuccess(" + "\"" + escaped + "\"" + ");"
    }

    public func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        /* 原实现保留：
        if let res = data["result"] as? Bool, res == true {
            let json = ko_scriptInjection.ko_loginConfigJson()
            let escapedJsonString = json
                .replacingOccurrences(of: "\\", with: "\\\\")
                .replacingOccurrences(of: "\"", with: "\\\"")
            let successScript = "backgroundLoginSuccess(" + "\"" + escapedJsonString + "\"" + ");"
            return (true, nil, successScript)
        } else {
            let message = data["msg"] as? String
            return (false, message, nil)
        }
        */
        let isSuccess = (data["result"] as? Bool) == true
        guard isSuccess else {
            return (false, data["msg"] as? String, nil)
        }
        return (true, nil, ko_buildLoginSuccessScript())
    }

    /// 合并 extraData 到基础结果字典
    private func ko_mergeResultDict(code: Int, actionId: String, extraData: [String: Any]?) -> [String: Any] {
        var base: [String: Any] = ["code": code, "actionId": actionId]
        extraData?.forEach { base[$0.key] = $0.value }
        return base
    }

    /// 对 Native 动作结果字典进行全字符转义（双引号 + 单引号 + 换行）
    private func ko_escapeNativeActionJson(_ raw: String) -> String {
        let allRules: [(String, String)] = ko_doubleQuoteEscapeRules + [("'", "\\'"), ("\n", "\\n")]
        return ko_applyEscapeRules(allRules, to: raw)
    }

    public func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        /* 原实现保留：
        var resultDict: [String: Any] = ["code": code, "actionId": actionId]
        if let extraData = extraData {
            for (key, value) in extraData { resultDict[key] = value }
        }
        let callbackDict: [String: Any] = ["action": action, "result": resultDict]
        guard let jsonData = try? JSONSerialization.data(withJSONObject: callbackDict),
              let jsonString = String(data: jsonData, encoding: .utf8) else { return nil }
        let safeString = jsonString
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
            .replacingOccurrences(of: "'", with: "\\'")
            .replacingOccurrences(of: "\n", with: "\\n")
        return "onNativeActionResult(" + "\"" + safeString + "\"" + ");"
        */
        let resultDict = ko_mergeResultDict(code: code, actionId: actionId, extraData: extraData)
        let callbackDict: [String: Any] = ["action": action, "result": resultDict]
        guard let raw = ko_serializeToJson(callbackDict) else { return nil }
        let safe = ko_escapeNativeActionJson(raw)
        return "onNativeActionResult(" + "\"" + safe + "\"" + ");"
    }

    public func ko_buildIapLogScript(json: String) -> String {
        /* 原实现保留：
        let escapedJsonString = json
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
        return "iapLog(" + "\"" + escapedJsonString + "\"" + ");"
        */
        let escaped = ko_applyEscapeRules(ko_doubleQuoteEscapeRules, to: json)
        return "iapLog(" + "\"" + escaped + "\"" + ");"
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

    /// 计算键盘事件实际使用的动画时长描述字符串
    private func ko_resolvedKeyboardDurationString(height: CGFloat, duration: Double) -> String {
        return height == 0 ? String(describing: 0) : String(describing: duration)
    }

    public func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        /* 原实现保留：
        return String(format: "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: %@, duration: %@ } }));",
            String(describing: height), String(describing: height == 0 ? 0 : duration))
        */
        let durationStr = ko_resolvedKeyboardDurationString(height: height, duration: duration)
        return String(format: "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: %@, duration: %@ } }));",
            String(describing: height), durationStr)
    }
}
