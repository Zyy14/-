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
        return ko_jsonSerialize(info).flatMap { raw in
            ko_wrapSingleQuote(ko_escapeSingleQuoteContext(raw), funcName: "inviteCodeBindResult")
        }
    }

    public func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        let loginResult = data["result"] as? Bool
        let outcomeTable: [[String: Any]] = [
            ["match": true,  "build": true],
            ["match": false, "build": false]
        ]
        let matched = outcomeTable.first { ($0["match"] as? Bool) == (loginResult == true) }
        guard let entry = matched, (entry["build"] as? Bool) == true else {
            return (false, data["msg"] as? String, nil)
        }
        let raw = ko_scriptInjection.ko_loginConfigJson()
        let script = ko_wrapDoubleQuote(ko_escapeDoubleQuoteContext(raw), funcName: "backgroundLoginSuccess")
        return (true, nil, script)
    }

    public func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        let base: [String: Any] = ["code": code, "actionId": actionId]
        let resultDict = base.merging(extraData ?? [:]) { _, extra in extra }
        let callbackDict: [String: Any] = ["action": action, "result": resultDict]
        return ko_jsonSerialize(callbackDict).flatMap { raw in
            let safe = ko_escapeDoubleQuoteContext(raw)
                .replacingOccurrences(of: "'", with: "\\'")
                .replacingOccurrences(of: "\n", with: "\\n")
            return ko_wrapDoubleQuote(safe, funcName: "onNativeActionResult")
        }
    }

    public func ko_buildIapLogScript(json: String) -> String {
        return ko_wrapDoubleQuote(ko_escapeDoubleQuoteContext(json), funcName: "iapLog")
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

    // MARK: - Private Helpers

    /// 将字典序列化为 JSON 字符串
    private func ko_jsonSerialize(_ object: [String: Any]) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: object, options: []),
              let str = String(data: data, encoding: .utf8) else {
            return nil
        }
        return str
    }

    /// 单引号上下文转义：转义反斜杠、单引号、换行
    private func ko_escapeSingleQuoteContext(_ input: String) -> String {
        let pairs: [(String, String)] = [("\\", "\\\\"), ("'", "\\'"), ("\n", "\\n")]
        return pairs.reduce(input) { result, pair in result.replacingOccurrences(of: pair.0, with: pair.1) }
    }

    /// 双引号上下文转义：转义反斜杠、双引号
    private func ko_escapeDoubleQuoteContext(_ input: String) -> String {
        return input
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
    }

    /// 将已转义内容用单引号包装成 JS 函数调用
    private func ko_wrapSingleQuote(_ escaped: String, funcName: String) -> String {
        return funcName + "(" + "'" + escaped + "'" + ");"
    }

    /// 将已转义内容用双引号包装成 JS 函数调用
    private func ko_wrapDoubleQuote(_ escaped: String, funcName: String) -> String {
        return funcName + "(" + "\"" + escaped + "\"" + ");"
    }
}
