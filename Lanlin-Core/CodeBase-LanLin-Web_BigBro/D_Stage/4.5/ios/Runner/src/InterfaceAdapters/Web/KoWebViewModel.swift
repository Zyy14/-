//
//  KoWebViewModel.swift
//  Runner
//
//  Web 壳编排：状态与 AppsFlyer/简单 Web 回调；脚本与原生能力由构造注入。
//

import UIKit
import WebKit

/// Web视图ViewModel
public class KoWebViewModel: NSObject {

    var ko_afConversionCheck = false
    var ko_didFinishLoad = false
    var ko_isRestoringOffset = false
    var ko_onEvaluateJS: ((String) -> Void)?

    private let ko_scriptInjection: KoWebScriptInjectionBuilder
    private let ko_jsCallback: KoWebJavaScriptCallbackBuilder
    private let ko_native: KoWebNativeCapabilityService
    private let ko_appBridge: KoWebShellSimpleWebAfPort

    /// 原生能力路由表：key 为能力标识，value 为调用闭包
    private var ko_nativeRouteTable: [String: ([String: Any]) -> Void] = [:]

    /// JS 脚本构建路由表：key 为脚本类型，value 为构建闭包
    private var ko_scriptRouteTable: [String: ([String: Any]) -> String?] = [:]

    public init(
        scriptBuilder: KoWebScriptInjectionBuilder,
        jsCallbackBuilder: KoWebJavaScriptCallbackBuilder,
        nativeService: KoWebNativeCapabilityService,
        appShellBridge: KoWebShellSimpleWebAfPort
    ) {
        self.ko_scriptInjection = scriptBuilder
        self.ko_jsCallback = jsCallbackBuilder
        self.ko_native = nativeService
        self.ko_appBridge = appShellBridge
        super.init()
        ko_setupSimpleWebCallback()
        ko_registerNativeRoutes()
        ko_registerScriptRoutes()
    }

    /// 注册原生能力路由表
    private func ko_registerNativeRoutes() {
        let native = ko_native
        ko_nativeRouteTable["logPurchase"] = { params in
            guard let data = params["data"] as? [String: Any] else { return }
            native.ko_logPurchase(data: data)
        }
        ko_nativeRouteTable["sendNotification"] = { params in
            guard let title = params["title"] as? String,
                  let content = params["content"] as? String,
                  let payload = params["payload"] as? String,
                  let completion = params["completion"] as? (Bool, String?) -> Void else { return }
            native.ko_sendLocalNotification(title: title, content: content, payload: payload, completion: completion)
        }
        ko_nativeRouteTable["generateQR"] = { params in
            guard let width = params["width"] as? CGFloat,
                  let qrUrl = params["qrUrl"] as? String,
                  let text = params["text"] as? String,
                  let completion = params["completion"] as? (Bool, String?) -> Void else { return }
            native.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, completion: completion)
        }
    }

    /// 注册 JS 脚本构建路由表
    private func ko_registerScriptRoutes() {
        let callback = ko_jsCallback
        ko_scriptRouteTable["iapLog"] = { params in
            guard let json = params["json"] as? String else { return nil }
            return callback.ko_buildIapLogScript(json: json)
        }
        ko_scriptRouteTable["lifecycle"] = { params in
            guard let state = params["state"] as? String else { return nil }
            return callback.ko_buildAppLifecycleScript(state: state)
        }
        ko_scriptRouteTable["screenshot"] = { _ in
            return callback.ko_buildScreenshotScript()
        }
        ko_scriptRouteTable["screenRecording"] = { params in
            guard let isRecording = params["isRecording"] as? Bool else { return nil }
            return callback.ko_buildScreenRecordingScript(isRecording: isRecording)
        }
        ko_scriptRouteTable["keyboardInset"] = { params in
            guard let height = params["height"] as? CGFloat,
                  let duration = params["duration"] as? Double else { return nil }
            return callback.ko_buildKeyboardInsetScript(height: height, duration: duration)
        }
    }
    private func ko_setupSimpleWebCallback() {
        ko_appBridge.ko_onSimpleWebShow = { [weak self] show in
            let flagTable: [Bool: String] = [true: "1", false: "0"]
            let flag = flagTable[show] ?? "0"
            var jsStr = "innerWebShow("
            jsStr += "'"
            jsStr += flag
            jsStr += "'"
            jsStr += ")"
            jsStr += ";"
            self?.ko_onEvaluateJS?(jsStr)
        }
    }
    func ko_prepareConversion() {
        let needsRegister = ko_appBridge.ko_afConversion == nil
        guard needsRegister else { return }
        ko_appBridge.ko_onAfConversion = ko_buildConversionReadyHandler()
    }

    /// 构建 AF 归因就绪回调
    private func ko_buildConversionReadyHandler() -> () -> Void {
        return { [weak self] in
            guard let self = self else { return }
            self.ko_afConversionCheck = true
            self.ko_deliverAfConversionIfNeeded()
        }
    }
    func ko_deliverAfConversionIfNeeded() {
        let gateResults: [Bool] = [ko_afConversionCheck, ko_didFinishLoad]
        guard gateResults.allSatisfy({ $0 }) else { return }

        ko_afConversionCheck = false
        ko_appBridge.ko_onAfConversion = nil

        ko_resolveAfConversionScript { [weak self] script in
            guard let script = script else { return }
            DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + 5) {
                self?.ko_onEvaluateJS?(script)
            }
        }
    }

    /// 将 AF 归因字典序列化为 JS 脚本字符串，通过回调返回
    private func ko_resolveAfConversionScript(handler: (String?) -> Void) {
        guard let dict = ko_appBridge.ko_afConversion,
              let data = try? JSONSerialization.data(withJSONObject: dict, options: []),
              let jsonString = String(data: data, encoding: .utf8) else {
            handler(nil)
            return
        }
        var jsStr = "afConversion('"
        jsStr += jsonString
        jsStr += "');"
        handler(jsStr)
    }

    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        return ko_scriptInjection.ko_createUserContentController(delegate)
    }

    func ko_loginConfigJson() -> String {
        return ko_scriptInjection.ko_loginConfigJson()
    }

    func ko_getInitialURL() -> URL {
        return ko_scriptInjection.ko_getInitialURL()
    }

    func ko_logPurchase(data: [String: Any]) {
        ko_nativeRouteTable["logPurchase"]?(["data": data])
    }

    func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        ko_native.ko_isNetworkAvailable(completion: completion)
    }

    func ko_imageWithName(name: String) -> UIImage? {
        return ko_native.ko_imageWithName(name: name)
    }

    func ko_handleBind(_ info: [String: Any]) -> String? {
        return ko_jsCallback.ko_handleBind(info)
    }

    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        return ko_jsCallback.ko_handleLoginResponse(data: data)
    }

    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        return ko_jsCallback.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData)
    }

    func ko_buildIapLogScript(json: String) -> String {
        return ko_scriptRouteTable["iapLog"]?(["json": json]) ?? ko_jsCallback.ko_buildIapLogScript(json: json)
    }

    func ko_buildAppLifecycleScript(state: String) -> String {
        return ko_scriptRouteTable["lifecycle"]?(["state": state]) ?? ko_jsCallback.ko_buildAppLifecycleScript(state: state)
    }

    func ko_buildScreenshotScript() -> String {
        return ko_scriptRouteTable["screenshot"]?([:]) ?? ko_jsCallback.ko_buildScreenshotScript()
    }

    func ko_buildScreenRecordingScript(isRecording: Bool) -> String {
        return ko_scriptRouteTable["screenRecording"]?(["isRecording": isRecording]) ?? ko_jsCallback.ko_buildScreenRecordingScript(isRecording: isRecording)
    }

    func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        return ko_scriptRouteTable["keyboardInset"]?(["height": height, "duration": duration]) ?? ko_jsCallback.ko_buildKeyboardInsetScript(height: height, duration: duration)
    }

    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        let params: [String: Any] = ["title": title, "content": content, "payload": payload, "completion": completion]
        ko_nativeRouteTable["sendNotification"]?(params)
    }

    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        let params: [String: Any] = ["width": width, "qrUrl": qrUrl, "text": text, "completion": completion]
        ko_nativeRouteTable["generateQR"]?(params)
    }
}
