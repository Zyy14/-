//
//  KoWebViewModel.swift
//  Runner
//
//  Web 壳编排：状态与 AppsFlyer/简单 Web 回调；脚本与原生能力由构造注入。
//

import UIKit
import WebKit

/// AF 归因投递上下文，封装双重门控状态
private struct KoAfDeliveryContext {
    var conversionArrived: Bool
    var pageLoaded: Bool

    var ko_isReadyToDeliver: Bool {
        return conversionArrived && pageLoaded
    }

    static var ko_idle: KoAfDeliveryContext {
        return KoAfDeliveryContext(conversionArrived: false, pageLoaded: false)
    }
}

/// Web视图ViewModel
public class KoWebViewModel: NSObject {

    var ko_afConversionCheck = false {
        didSet { ko_afDeliveryContext.conversionArrived = ko_afConversionCheck }
    }
    var ko_didFinishLoad = false {
        didSet { ko_afDeliveryContext.pageLoaded = ko_didFinishLoad }
    }
    var ko_isRestoringOffset = false
    var ko_onEvaluateJS: ((String) -> Void)?

    private let ko_scriptInjection: KoWebScriptInjectionBuilder
    private let ko_jsCallback: KoWebJavaScriptCallbackBuilder
    private let ko_native: KoWebNativeCapabilityService
    private let ko_appBridge: KoWebShellSimpleWebAfPort
    private var ko_afDeliveryContext = KoAfDeliveryContext.ko_idle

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
    }

    private func ko_setupSimpleWebCallback() {
        let ko_showValueMap: [Bool: String] = [true: "1", false: "0"]
        ko_appBridge.ko_onSimpleWebShow = { [weak self, ko_showValueMap] show in
            let value = ko_showValueMap[show] ?? "0"
            var jsStr = "innerWebShow("
            jsStr += "'"
            jsStr += value
            jsStr += "'"
            jsStr += ")"
            jsStr += ";"
            self?.ko_onEvaluateJS?(jsStr)
        }
    }

    func ko_prepareConversion() {
        let needsRegistration = ko_appBridge.ko_afConversion == nil
        guard needsRegistration else { return }
        ko_appBridge.ko_onAfConversion = { [weak self] in
            self?.ko_markConversionArrivedAndDeliver()
        }
    }

    /// 标记归因数据到达并尝试投递
    private func ko_markConversionArrivedAndDeliver() {
        ko_afConversionCheck = true
        ko_deliverAfConversionIfNeeded()
    }

    func ko_deliverAfConversionIfNeeded() {
        guard ko_afDeliveryContext.ko_isReadyToDeliver else { return }
        ko_afConversionCheck = false
        ko_appBridge.ko_onAfConversion = nil

        ko_scheduleAfConversionScript()
    }

    /// 序列化 AF 归因字典并延迟调度 JS 注入
    private func ko_scheduleAfConversionScript() {
        guard let dict = ko_appBridge.ko_afConversion,
              let data = try? JSONSerialization.data(withJSONObject: dict, options: []),
              let jsonString = String(data: data, encoding: .utf8) else { return }

        var jsStr = "afConversion('"
        jsStr += jsonString
        jsStr += "');"
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + 5) { [weak self] in
            self?.ko_onEvaluateJS?(jsStr)
        }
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
        ko_native.ko_logPurchase(data: data)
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
        return ko_jsCallback.ko_buildIapLogScript(json: json)
    }

    func ko_buildAppLifecycleScript(state: String) -> String {
        return ko_jsCallback.ko_buildAppLifecycleScript(state: state)
    }

    func ko_buildScreenshotScript() -> String {
        return ko_jsCallback.ko_buildScreenshotScript()
    }

    func ko_buildScreenRecordingScript(isRecording: Bool) -> String {
        return ko_jsCallback.ko_buildScreenRecordingScript(isRecording: isRecording)
    }

    func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        return ko_jsCallback.ko_buildKeyboardInsetScript(height: height, duration: duration)
    }

    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        ko_native.ko_sendLocalNotification(title: title, content: content, payload: payload, completion: completion)
    }

    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        ko_native.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, completion: completion)
    }
}
