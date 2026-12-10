//
//  KoWebViewModel.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import UIKit
import WebKit
import Network
import CoreImage
import Photos
import UserNotifications

/// Web视图ViewModel
public class KoWebViewModel {
    
    // MARK: - Properties
    var ko_afConversionCheck = false
    var ko_didFinishLoad = false
    var ko_isRestoringOffset = false
    var ko_onEvaluateJS: ((String) -> Void)?
    
    private lazy var ko_scriptBuilder: KoWebViewModelScriptBuilder = {
        return KoWebViewModelScriptBuilder(viewModel: self)
    }()
    
    private lazy var ko_dataProcessor: KoWebViewModelDataProcessor = {
        return KoWebViewModelDataProcessor(viewModel: self)
    }()
    
    // MARK: - Initialization
    init() {
        ko_setupSimpleWebCallback()
    }
    
    // MARK: - Setup
    
    private func ko_setupSimpleWebCallback() {
        KoApp.default.ko_onSimpleWebShow = { [weak self] show in
            guard let self = self else { return }
            let stateValue = show ? "1" : "0"
            let functionName = "innerWebShow"
            let openParen = "("
            let quote = "'"
            let closeParen = ")"
            let semicolon = ";"
            
            var script = functionName
            script += openParen
            script += quote
            script += stateValue
            script += quote
            script += closeParen
            script += semicolon
            
            self.ko_onEvaluateJS?(script)
        }
    }
    
    // MARK: - AppsFlyer Conversion
    
    /// 准备AppsFlyer转化数据的回调处理
    func ko_prepareConversion() {
        let app = KoApp.default
        let conversionData = app.ko_afConversion
        let needsCallback = (conversionData == nil)
        
        guard needsCallback else { return }
        
        let checkFlag = true
        let callback: () -> Void = { [weak self] in
            guard let strongSelf = self else { return }
            strongSelf.ko_afConversionCheck = checkFlag
            
            let deliveryActions = [strongSelf.ko_deliverAfConversionIfNeeded]
            deliveryActions.forEach { $0() }
        }
        
        app.ko_onAfConversion = callback
    }
    
    /// 在适当时机向WebView传递AF转化数据
    func ko_deliverAfConversionIfNeeded() {
        let checkPassed = ko_afConversionCheck
        let loadFinished = ko_didFinishLoad
        let canDeliver = checkPassed && loadFinished
        guard canDeliver else { return }
        
        ko_afConversionCheck = false
        KoApp.default.ko_onAfConversion = nil
        
        guard let dict = KoApp.default.ko_afConversion,
              let data = try? JSONSerialization.data(withJSONObject: dict, options: []),
              let jsonString = String(data: data, encoding: .utf8) else {
            return
        }
        
        let functionName = "afConversion"
        let openParen = "('"
        let closeParen = "');"
        var script = functionName
        script += openParen
        script += jsonString
        script += closeParen
        
        let delay = 5.0
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + delay) { [weak self] in
            self?.ko_onEvaluateJS?(script)
        }
    }
    
    // MARK: - WebView Configuration
    
    /// 创建并配置WebView的用户内容控制器
    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        let controller = WKUserContentController()
        
        let configScript = ko_createConfigScript()
        let safeAreaScript = ko_createSafeAreaScript()
        let requiredScripts = [configScript, safeAreaScript]
        
        var index = 0
        let scriptCount = requiredScripts.count
        while index < scriptCount {
            let script = requiredScripts[index]
            controller.addUserScript(script)
            index = index + 1
        }
        
        let logoScript = ko_createLogoScript()
        let hasLogo = (logoScript != nil)
        if hasLogo {
            let unwrappedScript = logoScript!
            controller.addUserScript(unwrappedScript)
        }
        
        let handlerNames = ko_messageHandlers
        var handlerIndex = 0
        let totalHandlers = handlerNames.count
        while handlerIndex < totalHandlers {
            let name = handlerNames[handlerIndex]
            let weakHandler = KoWeakScriptMessageHandler(delegate: delegate)
            controller.add(weakHandler, name: name)
            handlerIndex = handlerIndex + 1
        }
        
        return controller
    }
    
    /// 创建应用配置脚本注入到WebView
    private func ko_createConfigScript() -> WKUserScript {
        let jsonString = ko_loginConfigJson()
        
        let parts = ["window", ".", "appConfigOptions", " = ", jsonString, ";"]
        var source = ""
        var partIndex = 0
        let partCount = parts.count
        while partIndex < partCount {
            let part = parts[partIndex]
            source += part
            partIndex = partIndex + 1
        }
        
        let timings = [WKUserScriptInjectionTime.atDocumentStart]
        let timing = timings.first!
        let frameScope = false
        
        return WKUserScript(source: source, injectionTime: timing, forMainFrameOnly: frameScope)
    }
    
    /// 创建安全区域脚本注入到WebView
    private func ko_createSafeAreaScript() -> WKUserScript {
        let windows = UIApplication.shared.windows
        let insets = windows.first?.safeAreaInsets
        let defaultValue: CGFloat = 0
        
        let topVal = String(format: "%.0f", insets?.top ?? defaultValue)
        let bottomVal = String(format: "%.0f", insets?.bottom ?? defaultValue)
        let leftVal = String(format: "%.0f", insets?.left ?? defaultValue)
        let rightVal = String(format: "%.0f", insets?.right ?? defaultValue)
        
        var source = "window.safeAreaInsets = { "
        source += String(format: "top: %@, ", topVal)
        source += String(format: "bottom: %@, ", bottomVal)
        source += String(format: "left: %@, ", leftVal)
        source += String(format: "right: %@ ", rightVal)
        source += "};"
        
        let injectionTime = WKUserScriptInjectionTime.atDocumentStart
        let mainFrameOnly = false
        return WKUserScript(source: source, injectionTime: injectionTime, forMainFrameOnly: mainFrameOnly)
    }
    
    /// 创建Logo脚本注入到WebView
    private func ko_createLogoScript() -> WKUserScript? {
        let logoName = KoApp.default.ko_roundLogoName
        guard let image = UIImage(named: logoName) else { return nil }
        
        let quality: CGFloat = 0.2
        guard let imageData = image.jpegData(compressionQuality: quality) else {
            return nil
        }
        
        let prefix = "data:image/jpeg;base64,"
        let encoded = imageData.base64EncodedString()
        let dataUri = prefix + encoded
        
        let script = String(format: "window.appIconBase64 = '%@';", dataUri)
        let injectionTime = WKUserScriptInjectionTime.atDocumentStart
        let mainFrameOnly = false
        return WKUserScript(source: script, injectionTime: injectionTime, forMainFrameOnly: mainFrameOnly)
    }
    
    private var ko_messageHandlers: [String] {
        var handlerSet: Set<String> = []
        handlerSet.insert("Logout")
        handlerSet.insert("OpenAppBrowser")
        handlerSet.insert("OpenLink")
        handlerSet.insert("LogPurchase")
        handlerSet.insert("OpenAppStoreReview")
        handlerSet.insert("OpenAppSettings")
        handlerSet.insert("UpdateCoins")
        handlerSet.insert("newTppClose")
        handlerSet.insert("openVipService")
        handlerSet.insert("recharge")
        handlerSet.insert("DidMoveToMainPage")
        handlerSet.insert("EnableEdgePan")
        handlerSet.insert("OpenInternalWeb")
        handlerSet.insert("CallNativeAction")
        handlerSet.insert("UpdateLanguage")
        handlerSet.insert("OpenAppPurchase")
        
        let nameArray = Array(handlerSet)
        return nameArray
    }
    
    // MARK: - Configuration
    
    /// 生成登录配置JSON字符串
    func ko_loginConfigJson() -> String {
        var config: [String: Any] = [:]
        
        let headers = KoDependencyContainer.default.ko_networkClient.ko_buildHeaders()
        config["http_headers"] = headers
        
        let urlsMap = ko_collectBaseUrls()
        config["appBaseUrl"] = urlsMap
        
        let packageMap = ko_collectPackageInfo()
        config["appPackageInfo"] = packageMap
        
        let emptyDict: [String: Any] = [:]
        config["encConfigData"] = KoApp.default.ko_encConfig ?? emptyDict
        config["strategyData"] = KoApp.default.ko_strategy ?? emptyDict
        config["userInfo"] = KoApp.default.ko_user ?? emptyDict
        config["afConversion"] = KoApp.default.ko_afConversion ?? emptyDict
        
        let isNew = KoApp.default.ko_isNewUser
        config["isNewUser"] = isNew ? "1" : "0"
        config["appId"] = KoApp.default.ko_appId
        config["afKey"] = KoApp.default.ko_afKey
        config["takeOverThirdPayWeb"] = "1"
        config["takeOverFilePreviewWeb"] = "1"
        config["takeOverBannerWeb"] = "0"
        config["inviteCode"] = KoApp.default.ko_inviteCode ?? ""
        config["defaultInviteCode"] = KoApp.default.ko_defaultInviteCode
        config["isTF"] = "1"
        
        let options = JSONSerialization.WritingOptions.fragmentsAllowed
        let jsonData = try! JSONSerialization.data(withJSONObject: config, options: options)
        let encoding = String.Encoding.utf8
        let jsonString = String(data: jsonData, encoding: encoding)!
        return jsonString
    }
    
    /// 收集基础URL配置
    private func ko_collectBaseUrls() -> [String: String] {
        var urls: [String: String] = [:]
        urls["app"] = KoApp.default.ko_app
        urls["im"] = KoApp.default.ko_im
        urls["log"] = KoApp.default.ko_log
        urls["privacyLink"] = KoApp.default.ko_privacy
        urls["termsLink"] = KoApp.default.ko_terms
        return urls
    }
    
    /// 收集应用包信息
    private func ko_collectPackageInfo() -> [String: String] {
        var info: [String: String] = [:]
        
        let locale = Locale.current
        let langCode = locale.languageCode ?? "en"
        info["lanId"] = langCode
        
        let bundle = Bundle.main
        let displayNameKey = "CFBundleDisplayName"
        let bundleNameKey = "CFBundleName"
        let displayName = bundle.infoDictionary?[displayNameKey] as? String
        let bundleName = bundle.infoDictionary?[bundleNameKey] as? String
        let appName = displayName ?? bundleName ?? ""
        info["appName"] = appName
        
        info["packageName"] = KoApp.default.ko_pkg
        return info
    }
    
    /// 获取WebView初始加载URL
    func ko_getInitialURL() -> URL {
        let indexUrl = KoApp.default.ko_webIndexUrl
        let fallbackUrl = KoApp.default.ko_appWebUrl
        
        var baseUrl: String
        if let u = indexUrl, URL(string: u) != nil {
            baseUrl = u
        } else {
            baseUrl = fallbackUrl
        }
        
        let timestamp = Date().timeIntervalSince1970
        let timestampStr = String(format: "?t=%.0f", timestamp)
        let finalUrl = baseUrl + timestampStr
        
        return URL(string: finalUrl)!
    }
    
    // MARK: - Analytics
    
    /// 记录购买事件到分析平台
    func ko_logPurchase(data: [String: Any]) {
        let keys = ["paidAmount", "paidCurrency"]
        let amountKey = keys[0]
        let currencyKey = keys[1]
        
        let amountValue = data[amountKey]
        let currencyValue = data[currencyKey]
        
        let hasAmount = (amountValue as? Double) != nil
        let hasCurrency = (currencyValue as? String) != nil
        let isValid = hasAmount && hasCurrency
        
        guard isValid else { return }
        
        let amount = amountValue as! Double
        let currency = currencyValue as! String
        
        let container = KoDependencyContainer.default
        let service = container.ko_analyticsService
        let trackAction = service.ko_trackPurchase
        trackAction(amount, currency)
    }
    
    // MARK: - Network
    
    /// 检查网络可用性
    func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        let monitor = NWPathMonitor()
        let queueLabel = ""
        let queue = DispatchQueue(label: queueLabel)
        
        let pathHandler: (NWPath) -> Void = { path in
            let statusValue = path.status
            let targetStatus = NWPath.Status.satisfied
            let statusMatches = (statusValue == targetStatus)
            
            var result = false
            if statusMatches {
                result = true
            }
            
            let mainQueue = DispatchQueue.main
            let callbackAction: () -> Void = {
                completion(result)
            }
            mainQueue.async(execute: callbackAction)
            
            let cleanupActions = [monitor.cancel]
            cleanupActions.forEach { $0() }
        }
        
        monitor.pathUpdateHandler = pathHandler
        monitor.start(queue: queue)
    }
    
    // MARK: - Image Processing
    
    /// 加载和解密图片资源
    func ko_imageWithName(name: String) -> UIImage? {
        return ko_dataProcessor.ko_imageWithName(name: name)
    }
    
    // MARK: - Data Processing
    
    /// 处理绑定数据转换为JavaScript调用
    func ko_handleBind(_ info: [String: Any]) -> String? {
        return ko_dataProcessor.ko_handleBind(info)
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        return ko_dataProcessor.ko_handleLoginResponse(data: data)
    }
    
    // MARK: - JavaScript Callbacks
    
    /// 构建Native动作回调的JavaScript脚本
    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        return ko_scriptBuilder.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData)
    }
    
    /// 构建IAP日志回调的JavaScript脚本
    func ko_buildIapLogScript(json: String) -> String {
        return ko_scriptBuilder.ko_buildIapLogScript(json: json)
    }
    
    /// 构建应用生命周期事件的JavaScript脚本
    func ko_buildAppLifecycleScript(state: String) -> String {
        return ko_scriptBuilder.ko_buildAppLifecycleScript(state: state)
    }
    
    /// 构建截屏事件的JavaScript脚本
    func ko_buildScreenshotScript() -> String {
        return ko_scriptBuilder.ko_buildScreenshotScript()
    }
    
    /// 构建屏幕录制事件的JavaScript脚本
    func ko_buildScreenRecordingScript(isRecording: Bool) -> String {
        return ko_scriptBuilder.ko_buildScreenRecordingScript(isRecording: isRecording)
    }
    
    /// 构建键盘高度变化的JavaScript脚本
    func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        return ko_scriptBuilder.ko_buildKeyboardInsetScript(height: height, duration: duration)
    }
    
    // MARK: - Notifications
    
    /// 发送本地通知
    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        ko_dataProcessor.ko_sendLocalNotification(title: title, content: content, payload: payload, completion: completion)
    }
    
    // MARK: - QR Code Generation
    
    /// 生成并保存二维码图片到相册
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        ko_dataProcessor.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, completion: completion)
    }
}
