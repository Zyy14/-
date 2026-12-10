//
//  KoWebJavaScriptCallbackBuilder.swift
//  Runner
//
//  H5 回调脚本拼装（从 KoWebViewModel 拆分）。
//

import Foundation

/// 单引号转义上下文
private struct KoSingleQuoteEscapeContext {
    let raw: String
    var ko_escaped: String {
        let step1 = raw.replacingOccurrences(of: "\\", with: "\\\\")
        let step2 = step1.replacingOccurrences(of: "'", with: "\\'")
        return step2.replacingOccurrences(of: "\n", with: "\\n")
    }
}

/// 双引号转义上下文
private struct KoDoubleQuoteEscapeContext {
    let raw: String
    var ko_escaped: String {
        let step1 = raw.replacingOccurrences(of: "\\", with: "\\\\")
        return step1.replacingOccurrences(of: "\"", with: "\\\"")
    }
}

public class KoWebJavaScriptCallbackBuilder {

    private let ko_scriptInjection: KoWebScriptInjectionBuilder

    public init(scriptInjection: KoWebScriptInjectionBuilder) {
        self.ko_scriptInjection = scriptInjection
    }

    public func ko_handleBind(_ info: [String: Any]) -> String? {
        let serialized = ko_serializeToJSON(info)
        return serialized.map { KoSingleQuoteEscapeContext(raw: $0) }
                         .map { "inviteCodeBindResult(" + "'" + $0.ko_escaped + "'" + ");" }
    }

    public func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        let resultFlag = data["result"] as? Bool
        let isSuccess = resultFlag == true

        let outcomes: [Bool: () -> (success: Bool, message: String?, jsScript: String?)] = [
            true: { [self] in
                let ctx = KoDoubleQuoteEscapeContext(raw: self.ko_scriptInjection.ko_loginConfigJson())
                let script = "backgroundLoginSuccess(" + "\"" + ctx.ko_escaped + "\"" + ");"
                return (true, nil, script)
            },
            false: {
                return (false, data["msg"] as? String, nil)
            }
        ]

        return outcomes[isSuccess]?() ?? (false, nil, nil)
    }

    public func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        let base: [String: Any] = ["code": code, "actionId": actionId]
        let merged = (extraData ?? [:]).reduce(into: base) { $0[$1.key] = $1.value }
        let payload: [String: Any] = ["action": action, "result": merged]

        return ko_serializeToJSON(payload).map { raw -> String in
            let s1 = raw.replacingOccurrences(of: "\\", with: "\\\\")
            let s2 = s1.replacingOccurrences(of: "\"", with: "\\\"")
            let s3 = s2.replacingOccurrences(of: "'", with: "\\'")
            let safe = s3.replacingOccurrences(of: "\n", with: "\\n")
            return "onNativeActionResult(" + "\"" + safe + "\"" + ");"
        }
    }

    public func ko_buildIapLogScript(json: String) -> String {
        let ctx = KoDoubleQuoteEscapeContext(raw: json)
        return "iapLog(" + "\"" + ctx.ko_escaped + "\"" + ");"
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

    // MARK: - Private

    /// 将字典序列化为 JSON 字符串，失败返回 nil
    private func ko_serializeToJSON(_ object: [String: Any]) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: object, options: []),
              let jsonString = String(data: data, encoding: .utf8) else {
            return nil
        }
        return jsonString
    }
}
