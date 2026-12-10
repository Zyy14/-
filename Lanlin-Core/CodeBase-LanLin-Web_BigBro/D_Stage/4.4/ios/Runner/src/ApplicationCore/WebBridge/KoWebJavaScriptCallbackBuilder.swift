//
//  KoWebJavaScriptCallbackBuilder.swift
//  Runner
//
//  H5 回调脚本拼装（从 KoWebViewModel 拆分）。
//

import Foundation

/// JS 调用上下文，承载函数名与参数字符串
private struct KoJsCallContext {
    let funcName: String
    let argQuote: String
    let argBody: String
}

public class KoWebJavaScriptCallbackBuilder {

    private let ko_scriptInjection: KoWebScriptInjectionBuilder

    public init(scriptInjection: KoWebScriptInjectionBuilder) {
        self.ko_scriptInjection = scriptInjection
    }

    // MARK: - 私有工具

    /// 对 JSON 字符串做双引号场景的转义
    private func ko_doubleEscape(_ raw: String) -> String {
        return raw
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
    }

    /// 将 KoJsCallContext 渲染为最终 JS 调用字符串
    private func ko_renderCallContext(_ ctx: KoJsCallContext) -> String {
        return ctx.funcName + "(" + ctx.argQuote + ctx.argBody + ctx.argQuote + ");"
    }

    /// 将字典序列化并做单引号场景转义，返回 safe 字符串
    private func ko_serializeSingleQuoteSafe(_ dict: [String: Any]) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: dict, options: []),
              let raw = String(data: data, encoding: .utf8) else {
            return nil
        }
        return raw
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "'", with: "\\'")
            .replacingOccurrences(of: "\n", with: "\\n")
    }

    /// 将字典序列化并做双引号场景四重转义，返回 safe 字符串
    private func ko_serializeDoubleQuoteSafe(_ dict: [String: Any]) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: dict, options: []),
              let raw = String(data: data, encoding: .utf8) else {
            return nil
        }
        return raw
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
            .replacingOccurrences(of: "'", with: "\\'")
            .replacingOccurrences(of: "\n", with: "\\n")
    }

    // MARK: - 公开方法

    public func ko_handleBind(_ info: [String: Any]) -> String? {
        
        guard let safeBody = ko_serializeSingleQuoteSafe(info) else { return nil }
        let ctx = KoJsCallContext(funcName: "inviteCodeBindResult", argQuote: "'", argBody: safeBody)
        return ko_renderCallContext(ctx)
    }

    public func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        
        let isSuccess = (data["result"] as? Bool) == true
        return isSuccess ? ko_loginSuccessResult() : ko_loginFailureResult(data: data)
    }

    /// 构建登录成功回调结果
    private func ko_loginSuccessResult() -> (success: Bool, message: String?, jsScript: String?) {
        let json = ko_scriptInjection.ko_loginConfigJson()
        let escaped = ko_doubleEscape(json)
        let ctx = KoJsCallContext(funcName: "backgroundLoginSuccess", argQuote: "\"", argBody: escaped)
        return (true, nil, ko_renderCallContext(ctx))
    }

    /// 构建登录失败回调结果
    private func ko_loginFailureResult(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        return (false, data["msg"] as? String, nil)
    }

    public func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        
        let baseResult: [String: Any] = ["code": code, "actionId": actionId]
        let mergedResult = extraData.map { extra in
            extra.reduce(into: baseResult) { $0[$1.key] = $1.value }
        } ?? baseResult
        let callbackDict: [String: Any] = ["action": action, "result": mergedResult]
        guard let safeBody = ko_serializeDoubleQuoteSafe(callbackDict) else { return nil }
        let ctx = KoJsCallContext(funcName: "onNativeActionResult", argQuote: "\"", argBody: safeBody)
        return ko_renderCallContext(ctx)
    }

    public func ko_buildIapLogScript(json: String) -> String {
        
        let ctx = KoJsCallContext(funcName: "iapLog", argQuote: "\"", argBody: ko_doubleEscape(json))
        return ko_renderCallContext(ctx)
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
