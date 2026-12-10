//
//  KoWebJavaScriptCallbackBuilder.swift
//  Runner
//
//  H5 回调脚本拼装（从 KoWebViewModel 拆分）。
//

import Foundation

/// 转义处理器：接收原始字符串，返回转义后字符串
private typealias KoEscapeTransform = (String) -> String

/// 将一组转义变换按顺序应用到输入字符串上，返回最终结果
private func ko_applyEscapes(_ transforms: [KoEscapeTransform], to input: String) -> String {
    return transforms.reduce(input) { acc, transform in transform(acc) }
}

/// 将字典序列化为 UTF-8 JSON 字符串，失败返回 nil
private func ko_serializeToJSON(_ dict: [String: Any]) -> String? {
    guard let data = try? JSONSerialization.data(withJSONObject: dict, options: []) else { return nil }
    return String(data: data, encoding: .utf8)
}

public class KoWebJavaScriptCallbackBuilder {

    private let ko_scriptInjection: KoWebScriptInjectionBuilder

    public init(scriptInjection: KoWebScriptInjectionBuilder) {
        self.ko_scriptInjection = scriptInjection
    }

    public func ko_handleBind(_ info: [String: Any]) -> String? {
        let singleQuoteEscapes: [KoEscapeTransform] = [
            { $0.replacingOccurrences(of: "\\", with: "\\\\") },
            { $0.replacingOccurrences(of: "'", with: "\\'") },
            { $0.replacingOccurrences(of: "\n", with: "\\n") }
        ]
        return ko_serializeToJSON(info).map { raw in
            let safe = ko_applyEscapes(singleQuoteEscapes, to: raw)
            return "inviteCodeBindResult(" + "'" + safe + "'" + ");"
        }
    }

    public func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        let isSuccess = (data["result"] as? Bool) == true
        return ko_resolveLoginOutcome(isSuccess: isSuccess, data: data)
    }

    /// 根据登录结果分发处理逻辑
    private func ko_resolveLoginOutcome(isSuccess: Bool, data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        guard isSuccess else {
            return (false, data["msg"] as? String, nil)
        }
        let doubleQuoteEscapes: [KoEscapeTransform] = [
            { $0.replacingOccurrences(of: "\\", with: "\\\\") },
            { $0.replacingOccurrences(of: "\"", with: "\\\"") }
        ]
        let escaped = ko_applyEscapes(doubleQuoteEscapes, to: ko_scriptInjection.ko_loginConfigJson())
        let script = "backgroundLoginSuccess(" + "\"" + escaped + "\"" + ");"
        return (true, nil, script)
    }

    public func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        let base: [String: Any] = ["code": code, "actionId": actionId]
        let resultDict = base.merging(extraData ?? [:]) { _, extra in extra }
        let callbackDict: [String: Any] = ["action": action, "result": resultDict]

        let fullEscapes: [KoEscapeTransform] = [
            { $0.replacingOccurrences(of: "\\", with: "\\\\") },
            { $0.replacingOccurrences(of: "\"", with: "\\\"") },
            { $0.replacingOccurrences(of: "'", with: "\\'") },
            { $0.replacingOccurrences(of: "\n", with: "\\n") }
        ]
        return ko_serializeToJSON(callbackDict).map { raw in
            let safe = ko_applyEscapes(fullEscapes, to: raw)
            return "onNativeActionResult(" + "\"" + safe + "\"" + ");"
        }
    }

    public func ko_buildIapLogScript(json: String) -> String {
        let wrap: (String) -> String = { escaped in "iapLog(" + "\"" + escaped + "\"" + ");" }
        let doubleQuoteEscapes: [KoEscapeTransform] = [
            { $0.replacingOccurrences(of: "\\", with: "\\\\") },
            { $0.replacingOccurrences(of: "\"", with: "\\\"") }
        ]
        return wrap(ko_applyEscapes(doubleQuoteEscapes, to: json))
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
