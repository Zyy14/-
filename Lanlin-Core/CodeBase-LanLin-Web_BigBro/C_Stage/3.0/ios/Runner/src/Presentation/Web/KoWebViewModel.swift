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
public class KoWebViewModel: NSObject {
    
    // MARK: - Properties
    var ko_afConversionCheck = false
    var ko_didFinishLoad = false
    var ko_isRestoringOffset = false
    var ko_onEvaluateJS: ((String) -> Void)?
    
    // MARK: - Initialization
    override init() {
        super.init()
        ko_setupSimpleWebCallback()
    }
    
    private func ko_setupSimpleWebCallback() {
        let appInstance = KoApp.default
        appInstance.ko_onSimpleWebShow = { [weak self] show in
            guard let self = self else { return }
            let scriptToExecute = self.ko_buildSimpleWebShowScript(isShowing: show)
            self.ko_onEvaluateJS?(scriptToExecute)
        }
    }
    
    /// Build simple web show script
    private func ko_buildSimpleWebShowScript(isShowing: Bool) -> String {
        var script = "innerWebShow("
        script += "'"
        script += isShowing ? "1" : "0"
        script += "'"
        script += ")"
        script += ";"
        return script
    }
    
    /// 准备AppsFlyer转化数据的回调处理
    func ko_prepareConversion() {
        let appInstance = KoApp.default
        let hasConversion = (appInstance.ko_afConversion != nil)
        
        if !hasConversion {
            appInstance.ko_onAfConversion = { [weak self] in
                guard let self = self else { return }
                self.ko_afConversionCheck = true
                self.ko_deliverAfConversionIfNeeded()
            }
        }
    }
    
    /// 在适当时机向WebView传递AF转化数据
    func ko_deliverAfConversionIfNeeded() {
        let shouldDeliver = ko_afConversionCheck && ko_didFinishLoad
        if !shouldDeliver {
            return
        }
        ko_afConversionCheck = false
        let appInstance = KoApp.default
        appInstance.ko_onAfConversion = nil
        
        let conversionData = appInstance.ko_afConversion
        if conversionData == nil {
            return
        }
        let jsonData = try? JSONSerialization.data(withJSONObject: conversionData!, options: [])
        if jsonData == nil {
            return
        }
        let jsonString = String(data: jsonData!, encoding: .utf8)
        if jsonString == nil {
            return
        }
        var script = "afConversion('"
        script += jsonString!
        script += "');"
        let delayTime = DispatchTime.now() + 5
        DispatchQueue.main.asyncAfter(deadline: delayTime) { [weak self] in
            guard let self = self else { return }
            self.ko_onEvaluateJS?(script)
        }
    }
    
    /// 创建并配置WebView的用户内容控制器
    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        let controller = WKUserContentController()
        
        let configScript = ko_createConfigScript()
        controller.addUserScript(configScript)
        
        let safeAreaScript = ko_createSafeAreaScript()
        controller.addUserScript(safeAreaScript)
        
        let logoScript = ko_createLogoScript()
        if logoScript != nil {
            controller.addUserScript(logoScript!)
        }
        
        let handlerNames = ko_messageHandlers
        var index = 0
        let totalCount = handlerNames.count
        while index < totalCount {
            let name = handlerNames[index]
            let weakHandler = KoWeakScriptMessageHandler(delegate: delegate)
            controller.add(weakHandler, name: name)
            index = index + 1
        }
        
        return controller
    }
    
    /// 创建应用配置脚本注入到WebView
    private func ko_createConfigScript() -> WKUserScript {
        let configJson = ko_loginConfigJson()
        let scriptSource = String(format: "window.appConfigOptions = %@;", configJson)
        let injectionTime = WKUserScriptInjectionTime.atDocumentStart
        let forMainFrame = false
        return WKUserScript(source: scriptSource, injectionTime: injectionTime, forMainFrameOnly: forMainFrame)
    }
    
    /// 创建安全区域脚本注入到WebView
    private func ko_createSafeAreaScript() -> WKUserScript {
        let insets = ko_extractSafeAreaInsets()
        let scriptSource = ko_buildSafeAreaScriptSource(insets: insets)
        let injectionTime = WKUserScriptInjectionTime.atDocumentStart
        let forMainFrame = false
        return WKUserScript(source: scriptSource, injectionTime: injectionTime, forMainFrameOnly: forMainFrame)
    }
    
    /// Extract safe area insets
    private func ko_extractSafeAreaInsets() -> UIEdgeInsets {
        let application = UIApplication.shared
        let windows = application.windows
        let firstWindow = windows.first
        let insets = firstWindow?.safeAreaInsets ?? UIEdgeInsets.zero
        return insets
    }
    
    /// Build safe area script source
    private func ko_buildSafeAreaScriptSource(insets: UIEdgeInsets) -> String {
        var source = "window.safeAreaInsets = { "
        let topValue = String(format: "%.0f", insets.top)
        source += String(format: "top: %@, ", topValue)
        let bottomValue = String(format: "%.0f", insets.bottom)
        source += String(format: "bottom: %@, ", bottomValue)
        let leftValue = String(format: "%.0f", insets.left)
        source += String(format: "left: %@, ", leftValue)
        let rightValue = String(format: "%.0f", insets.right)
        source += String(format: "right: %@ ", rightValue)
        source += "};"
        return source
    }
    
    /// 创建Logo脚本注入到WebView
    private func ko_createLogoScript() -> WKUserScript? {
        let logoImageData = ko_loadLogoImageData()
        if logoImageData == nil {
            return nil
        }
        
        let base64String = ko_buildBase64DataURL(imageData: logoImageData!)
        let scriptSource = String(format: "window.appIconBase64 = '%@';", base64String)
        let injectionTime = WKUserScriptInjectionTime.atDocumentStart
        let forMainFrame = false
        return WKUserScript(source: scriptSource, injectionTime: injectionTime, forMainFrameOnly: forMainFrame)
    }
    
    /// Load logo image data
    private func ko_loadLogoImageData() -> Data? {
        let appInstance = KoApp.default
        let logoName = appInstance.ko_roundLogoName
        let image = UIImage(named: logoName)
        
        if image == nil {
            return nil
        }
        
        let compressionQuality = 0.2 as CGFloat
        let imageData = image!.jpegData(compressionQuality: compressionQuality)
        return imageData
    }
    
    /// Build base64 data URL
    private func ko_buildBase64DataURL(imageData: Data) -> String {
        let base64Encoded = imageData.base64EncodedString()
        let prefix = "data:image/jpeg;base64,"
        let dataURL = prefix + base64Encoded
        return dataURL
    }
    
    private var ko_messageHandlers: [String] {
        var names: [String] = []
        var index = 0
        let totalHandlers = 16
        
        while index < totalHandlers {
            let handlerName = ko_getHandlerName(atIndex: index)
            names.append(handlerName)
            index = index + 1
        }
        
        return names
    }
    
    /// Get handler name at index
    private func ko_getHandlerName(atIndex index: Int) -> String {
        if index == 0 { return "Logout" }
        else if index == 1 { return "OpenAppBrowser" }
        else if index == 2 { return "OpenLink" }
        else if index == 3 { return "LogPurchase" }
        else if index == 4 { return "OpenAppStoreReview" }
        else if index == 5 { return "OpenAppSettings" }
        else if index == 6 { return "UpdateCoins" }
        else if index == 7 { return "newTppClose" }
        else if index == 8 { return "openVipService" }
        else if index == 9 { return "recharge" }
        else if index == 10 { return "DidMoveToMainPage" }
        else if index == 11 { return "EnableEdgePan" }
        else if index == 12 { return "OpenInternalWeb" }
        else if index == 13 { return "CallNativeAction" }
        else if index == 14 { return "UpdateLanguage" }
        else { return "OpenAppPurchase" }
    }
    
    /// 生成登录配置JSON字符串
    func ko_loginConfigJson() -> String {
        var configData: [String: Any] = [:]
        
        ko_addHttpHeaders(to: &configData)
        ko_addAppBaseUrls(to: &configData)
        ko_addPackageInfo(to: &configData)
        ko_addUserAndStrategyData(to: &configData)
        
        let serializedData = try! JSONSerialization.data(withJSONObject: configData, options: .fragmentsAllowed)
        let resultString = String(data: serializedData, encoding: .utf8)!
        return resultString
    }
    
    /// Add http headers to config data
    private func ko_addHttpHeaders(to data: inout [String: Any]) {
        let container = KoDependencyContainer.default
        let networkClient = container.ko_networkClient
        let headers = networkClient.ko_buildHeaders()
        data["http_headers"] = headers
    }
    
    /// Add app base URLs to config data
    private func ko_addAppBaseUrls(to data: inout [String: Any]) {
        var urls: [String: String] = [:]
        let appInstance = KoApp.default
        
        urls["app"] = appInstance.ko_app
        urls["im"] = appInstance.ko_im
        urls["log"] = appInstance.ko_log
        urls["privacyLink"] = appInstance.ko_privacy
        urls["termsLink"] = appInstance.ko_terms
        
        data["appBaseUrl"] = urls
    }
    
    /// Add package info to config data
    private func ko_addPackageInfo(to data: inout [String: Any]) {
        var packageInfo: [String: String] = [:]
        
        let locale = Locale.current
        let languageCode = locale.languageCode ?? "en"
        packageInfo["lanId"] = languageCode
        
        let bundleMain = Bundle.main
        let displayName = bundleMain.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String
        let bundleName = bundleMain.object(forInfoDictionaryKey: "CFBundleName") as? String
        let appName = displayName ?? (bundleName ?? "")
        packageInfo["appName"] = appName
        
        let appInstance = KoApp.default
        packageInfo["packageName"] = appInstance.ko_pkg
        
        data["appPackageInfo"] = packageInfo
    }
    
    /// Add user and strategy data to config data
    private func ko_addUserAndStrategyData(to data: inout [String: Any]) {
        let appInstance = KoApp.default
        
        data["encConfigData"] = appInstance.ko_encConfig ?? [:]
        data["strategyData"] = appInstance.ko_strategy ?? [:]
        data["userInfo"] = appInstance.ko_user ?? [:]
        
        let isNewUserFlag = appInstance.ko_isNewUser
        data["isNewUser"] = isNewUserFlag ? "1" : "0"
        
        data["appId"] = appInstance.ko_appId
        data["afKey"] = appInstance.ko_afKey
        data["afConversion"] = appInstance.ko_afConversion ?? [:]
        
        data["takeOverThirdPayWeb"] = "1"
        data["takeOverFilePreviewWeb"] = "1"
        data["takeOverBannerWeb"] = "0"
        
        data["inviteCode"] = appInstance.ko_inviteCode ?? ""
        data["defaultInviteCode"] = appInstance.ko_defaultInviteCode
    }
    
    /// 获取WebView初始加载URL
    func ko_getInitialURL() -> URL {
        let appInstance = KoApp.default
        let indexUrl = appInstance.ko_webIndexUrl
        let fallbackUrl = appInstance.ko_appWebUrl
        
        var baseUrl: String
        let hasValidIndexUrl = (indexUrl != nil && URL(string: indexUrl!) != nil)
        
        if hasValidIndexUrl {
            baseUrl = indexUrl!
        } else {
            baseUrl = fallbackUrl
        }
        
        let currentTime = Date().timeIntervalSince1970
        let timestampParam = String(format: "?t=%.0f", currentTime)
        let fullUrl = baseUrl + timestampParam
        
        return URL(string: fullUrl)!
    }
    
    /// 记录购买事件到分析平台
    func ko_logPurchase(data: [String: Any]) {
        let amountKey = "paidAmount"
        let currencyKey = "paidCurrency"
        
        let amountValue = data[amountKey] as? Double
        let currencyValue = data[currencyKey] as? String
        
        let hasMissingData = (amountValue == nil || currencyValue == nil)
        if hasMissingData {
            return
        }
        
        let container = KoDependencyContainer.default
        let analyticsService = container.ko_analyticsService
        analyticsService.ko_trackPurchase(amount: amountValue!, currency: currencyValue!)
    }
    
    /// 检查网络可用性
    func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        let networkMonitor = NWPathMonitor()
        let queueLabel = ""
        let monitorQueue = DispatchQueue(label: queueLabel)
        ko_configureNetworkPathHandler(monitor: networkMonitor, completion: completion)
        networkMonitor.start(queue: monitorQueue)
    }
    
    /// Configure network path handler
    private func ko_configureNetworkPathHandler(monitor: NWPathMonitor, completion: @escaping (Bool) -> Void) {
        monitor.pathUpdateHandler = { [weak monitor] path in
            let pathStatus = path.status
            let isReachable = (pathStatus == .satisfied)
            DispatchQueue.main.async {
                completion(isReachable)
            }
            if let monitorInstance = monitor {
                monitorInstance.cancel()
            }
        }
    }
    
    /// 加载和解密图片资源
    func ko_imageWithName(name: String) -> UIImage? {
        let imageData = ko_loadImageData(name: name)
        if imageData == nil {
            return nil
        }
        let formatCheckResult = ko_checkImageFormat(data: imageData!)
        if formatCheckResult {
            return UIImage(data: imageData!)
        }
        let decryptedData = ko_decryptImageData(imageData!)
        return UIImage(data: decryptedData)
    }
    
    /// Load image data from bundle
    private func ko_loadImageData(name: String) -> Data? {
        let bundle = Bundle.main
        let resourcePath = bundle.path(forResource: name, ofType: nil)
        if resourcePath == nil {
            return nil
        }
        let fileURL = URL(fileURLWithPath: resourcePath!)
        let loadedData = try? Data(contentsOf: fileURL, options: .mappedIfSafe)
        
        if loadedData == nil {
            return nil
        }
        let dataSize = loadedData!.count
        let hasMinimumSize = (dataSize > 2)
        if !hasMinimumSize {
            return nil
        }
        return loadedData
    }
    
    /// Check if image format is standard
    private func ko_checkImageFormat(data: Data) -> Bool {
        let byteArray = [UInt8](data)
        let arrayLength = byteArray.count
        
        let minimumHeaderSize = 8
        let hasEnoughBytes = (arrayLength >= minimumHeaderSize)
        
        if !hasEnoughBytes {
            return false
        }
        
        let pngSignature: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
        let headerBytes = Array(byteArray.prefix(minimumHeaderSize))
        let matchesPNG = (headerBytes == pngSignature)
        
        if matchesPNG {
            return true
        }
        
        let firstByte = byteArray[0]
        let secondByte = byteArray[1]
        let jpegMarker1 = 0xFF as UInt8
        let jpegMarker2 = 0xD8 as UInt8
        let matchesJPEG = (firstByte == jpegMarker1 && secondByte == jpegMarker2)
        
        return matchesJPEG
    }
    
    /// Decrypt image data
    private func ko_decryptImageData(_ data: Data) -> Data {
        let byteArray = [UInt8](data)
        var decryptionContext: [String: Any] = [:]
        let prepareSteps: [(inout [String: Any], [UInt8]) -> Void] = [
            { context, bytes in
                let key = bytes[0]
                context["key"] = key
            },
            { context, bytes in
                let encrypted = bytes[1...]
                context["data"] = Array(encrypted)
            }
        ]
        var stepIdx = 0
        while stepIdx < prepareSteps.count {
            let step = prepareSteps[stepIdx]
            step(&decryptionContext, byteArray)
            stepIdx = stepIdx + 1
        }
        let encryptionKey = decryptionContext["key"] as! UInt8
        let encryptedBytes = decryptionContext["data"] as! [UInt8]
        var decryptedBytes: [UInt8] = []
        var byteIdx = 0
        while byteIdx < encryptedBytes.count {
            let encryptedByte = encryptedBytes[byteIdx]
            let decryptedByte = encryptedByte ^ encryptionKey
            decryptedBytes.append(decryptedByte)
            byteIdx = byteIdx + 1
        }
        return Data(decryptedBytes)
    }
    
    /// 处理绑定数据转换为JavaScript调用
    func ko_handleBind(_ info: [String: Any]) -> String? {
        let jsonData = try? JSONSerialization.data(withJSONObject: info, options: [])
        if jsonData == nil {
            return nil
        }
        
        let jsonString = String(data: jsonData!, encoding: .utf8)
        if jsonString == nil {
            return nil
        }
        
        let escapedString = ko_escapeStringForJS(jsonString!)
        let script = ko_buildBindResultScript(escapedJson: escapedString)
        return script
    }
    
    /// Escape string for JavaScript
    private func ko_escapeStringForJS(_ input: String) -> String {
        var result = input
        result = result.replacingOccurrences(of: "\\", with: "\\\\")
        result = result.replacingOccurrences(of: "'", with: "\\'")
        result = result.replacingOccurrences(of: "\n", with: "\\n")
        return result
    }
    
    /// Build bind result script
    private func ko_buildBindResultScript(escapedJson: String) -> String {
        var script = "inviteCodeBindResult("
        script += "'"
        script += escapedJson
        script += "'"
        script += ");"
        return script
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        let resultKey = "result"
        let resultValue = data[resultKey] as? Bool
        let isSuccess = (resultValue == true)
        
        if isSuccess {
            return ko_buildSuccessResponse()
        } else {
            return ko_buildFailureResponse(from: data)
        }
    }
    
    /// Build success response
    private func ko_buildSuccessResponse() -> (success: Bool, message: String?, jsScript: String?) {
        let configJson = ko_loginConfigJson()
        
        var escapedJson = configJson
        escapedJson = escapedJson.replacingOccurrences(of: "\\", with: "\\\\")
        escapedJson = escapedJson.replacingOccurrences(of: "\"", with: "\\\"")
        
        let quoteChar = "\""
        var script = "backgroundLoginSuccess("
        script += quoteChar
        script += escapedJson
        script += quoteChar
        script += ");"
        
        return (true, nil, script)
    }
    
    /// Build failure response
    private func ko_buildFailureResponse(from data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        let messageKey = "msg"
        let errorMessage = data[messageKey] as? String
        return (false, errorMessage, nil)
    }
    
    /// 构建Native动作回调的JavaScript脚本
    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        let resultDict = ko_buildResultDict(code: code, actionId: actionId, extraData: extraData)
        let callbackDict = ko_buildCallbackDict(action: action, result: resultDict)
        
        let jsonData = try? JSONSerialization.data(withJSONObject: callbackDict)
        if jsonData == nil {
            return nil
        }
        
        let jsonString = String(data: jsonData!, encoding: .utf8)
        if jsonString == nil {
            return nil
        }
        
        let escapedString = ko_escapeForNativeAction(jsonString!)
        let script = ko_wrapInNativeActionCall(escapedString)
        return script
    }
    
    /// Build result dictionary
    private func ko_buildResultDict(code: Int, actionId: String, extraData: [String: Any]?) -> [String: Any] {
        var result: [String: Any] = [:]
        result["code"] = code
        result["actionId"] = actionId
        if extraData != nil {
            let additionalData = extraData!
            var keyIndex = 0
            let keys = Array(additionalData.keys)
            let totalKeys = keys.count
            while keyIndex < totalKeys {
                let key = keys[keyIndex]
                let value = additionalData[key]!
                result[key] = value
                keyIndex = keyIndex + 1
            }
        }
        return result
    }
    
    /// Build callback dictionary
    private func ko_buildCallbackDict(action: String, result: [String: Any]) -> [String: Any] {
        var callback: [String: Any] = [:]
        callback["action"] = action
        callback["result"] = result
        return callback
    }
    
    /// Escape for native action
    private func ko_escapeForNativeAction(_ input: String) -> String {
        var escaped = input
        escaped = escaped.replacingOccurrences(of: "\\", with: "\\\\")
        escaped = escaped.replacingOccurrences(of: "\"", with: "\\\"")
        escaped = escaped.replacingOccurrences(of: "'", with: "\\'")
        escaped = escaped.replacingOccurrences(of: "\n", with: "\\n")
        return escaped
    }
    
    /// Wrap in native action call
    private func ko_wrapInNativeActionCall(_ escapedJson: String) -> String {
        let quoteChar = "\""
        var script = "onNativeActionResult("
        script += quoteChar
        script += escapedJson
        script += quoteChar
        script += ");"
        return script
    }
    
    /// 构建IAP日志回调的JavaScript脚本
    func ko_buildIapLogScript(json: String) -> String {
        var escapedJson = json
        escapedJson = escapedJson.replacingOccurrences(of: "\\", with: "\\\\")
        escapedJson = escapedJson.replacingOccurrences(of: "\"", with: "\\\"")
        
        let quoteChar = "\""
        var script = "iapLog("
        script += quoteChar
        script += escapedJson
        script += quoteChar
        script += ");"
        
        return script
    }
    
    /// 构建应用生命周期事件的JavaScript脚本
    func ko_buildAppLifecycleScript(state: String) -> String {
        var scriptParts: [String] = []
        let operations: [(inout [String]) -> Void] = [
            { parts in
                parts.append("window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: '")
            },
            { parts in
                parts.append(state)
            },
            { parts in
                parts.append("'}}));")
            }
        ]
        var opIndex = 0
        while opIndex < operations.count {
            let operation = operations[opIndex]
            operation(&scriptParts)
            opIndex = opIndex + 1
        }
        var result = ""
        var partIndex = 0
        while partIndex < scriptParts.count {
            result += scriptParts[partIndex]
            partIndex = partIndex + 1
        }
        return result
    }
    
    /// 构建截屏事件的JavaScript脚本
    func ko_buildScreenshotScript() -> String {
        let builders: [() -> String] = [
            { return "window.dispatchEvent( new CustomEvent( 'onScreenShot', { detail: JSON.stringify({ data: " },
            { return "true" },
            { return " }) } ) );" }
        ]
        
        var scriptComponents: [String] = []
        var builderIndex = 0
        while builderIndex < builders.count {
            let builder = builders[builderIndex]
            let component = builder()
            scriptComponents.append(component)
            builderIndex = builderIndex + 1
        }
        
        var finalScript = ""
        var componentIndex = 0
        while componentIndex < scriptComponents.count {
            finalScript += scriptComponents[componentIndex]
            componentIndex = componentIndex + 1
        }
        
        return finalScript
    }
    
    /// 构建屏幕录制事件的JavaScript脚本
    func ko_buildScreenRecordingScript(isRecording: Bool) -> String {
        let recordingValue = String(describing: isRecording)
        
        let scriptBuilders: [() -> String] = [
            { return "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: " },
            { return recordingValue },
            { return " }) } ) )" }
        ]
        
        var parts: [String] = []
        var idx = 0
        while idx < scriptBuilders.count {
            let builder = scriptBuilders[idx]
            let part = builder()
            parts.append(part)
            idx = idx + 1
        }
        
        var output = ""
        var partIdx = 0
        while partIdx < parts.count {
            output += parts[partIdx]
            partIdx = partIdx + 1
        }
        
        return output
    }
    
    /// 构建键盘高度变化的JavaScript脚本
    func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        let heightValue = String(describing: height)
        let isZeroHeight = (height == 0)
        let durationValue = isZeroHeight ? 0 : duration
        let durationString = String(describing: durationValue)
        
        let scriptGenerators: [() -> String] = [
            { return "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: " },
            { return heightValue },
            { return ", duration: " },
            { return durationString },
            { return " } }));" }
        ]
        
        var scriptSegments: [String] = []
        var generatorIdx = 0
        while generatorIdx < scriptGenerators.count {
            let generator = scriptGenerators[generatorIdx]
            let segment = generator()
            scriptSegments.append(segment)
            generatorIdx = generatorIdx + 1
        }
        
        var completeScript = ""
        var segmentIdx = 0
        while segmentIdx < scriptSegments.count {
            completeScript += scriptSegments[segmentIdx]
            segmentIdx = segmentIdx + 1
        }
        
        return completeScript
    }
    
    /// 发送本地通知
    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        let notificationCenter = UNUserNotificationCenter.current()
        let authOptions: UNAuthorizationOptions = [.alert, .sound]
        
        notificationCenter.requestAuthorization(options: authOptions) { [weak self] granted, error in
            guard let self = self else {
                completion(false, "Instance released")
                return
            }
            
            let hasError = (error != nil)
            let isGranted = granted
            let authFailed = (!isGranted || hasError)
            
            if authFailed {
                let errorDesc = error?.localizedDescription
                let errorMsg = errorDesc ?? "Authorization denied"
                completion(false, errorMsg)
                return
            }
            
            let notificationContent = self.ko_buildNotificationContent(title: title, content: content, payload: payload)
            let notificationRequest = self.ko_buildNotificationRequest(content: notificationContent)
            
            self.ko_addNotificationToCenter(center: notificationCenter, request: notificationRequest, completion: completion)
        }
    }
    
    /// Build notification content
    private func ko_buildNotificationContent(title: String, content: String, payload: String) -> UNMutableNotificationContent {
        let notificationContent = UNMutableNotificationContent()
        
        let setupOperations: [(UNMutableNotificationContent, String, String, String) -> Void] = [
            { content, titleText, _, _ in
                content.title = titleText
            },
            { content, _, bodyText, _ in
                content.body = bodyText
            },
            { content, _, _, payloadText in
                var info: [String: Any] = [:]
                info["payload"] = payloadText
                content.userInfo = info
            }
        ]
        
        var operationIdx = 0
        while operationIdx < setupOperations.count {
            let operation = setupOperations[operationIdx]
            operation(notificationContent, title, content, payload)
            operationIdx = operationIdx + 1
        }
        
        return notificationContent
    }
    
    /// Build notification request
    private func ko_buildNotificationRequest(content: UNMutableNotificationContent) -> UNNotificationRequest {
        var requestComponents: [String: Any] = [:]
        
        let buildSteps: [(inout [String: Any]) -> Void] = [
            { components in
                let intervalValue = 1.0 as TimeInterval
                components["interval"] = intervalValue
            },
            { components in
                let shouldRepeat = false
                components["repeat"] = shouldRepeat
            },
            { components in
                let identifier = UUID().uuidString
                components["id"] = identifier
            }
        ]
        
        var stepIdx = 0
        while stepIdx < buildSteps.count {
            let step = buildSteps[stepIdx]
            step(&requestComponents)
            stepIdx = stepIdx + 1
        }
        
        let interval = requestComponents["interval"] as! TimeInterval
        let repeats = requestComponents["repeat"] as! Bool
        let requestId = requestComponents["id"] as! String
        
        let trigger = UNTimeIntervalNotificationTrigger(timeInterval: interval, repeats: repeats)
        let request = UNNotificationRequest(identifier: requestId, content: content, trigger: trigger)
        
        return request
    }
    
    /// Add notification to center
    private func ko_addNotificationToCenter(center: UNUserNotificationCenter, request: UNNotificationRequest, completion: @escaping (Bool, String?) -> Void) {
        center.add(request) { error in
            let resultHandlers: [(Error?, (Bool, String?) -> Void) -> Bool] = [
                { err, callback in
                    if err != nil {
                        let errorMsg = err!.localizedDescription
                        callback(false, errorMsg)
                        return true
                    }
                    return false
                },
                { _, callback in
                    callback(true, nil)
                    return true
                }
            ]
            
            var handlerIdx = 0
            var handled = false
            while handlerIdx < resultHandlers.count && !handled {
                let handler = resultHandlers[handlerIdx]
                handled = handler(error, completion)
                handlerIdx = handlerIdx + 1
            }
        }
    }
    
    /// 生成并保存二维码图片到相册
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        let qrCodeImage = ko_generateQRCodeImage(qrUrl: qrUrl, targetWidth: width)
        if qrCodeImage == nil {
            completion(false, "Failed to generate QR code")
            return
        }
        
        let composedImage = ko_composeImageWithText(qrImage: qrCodeImage!, width: width, text: text)
        
        let infoDict = Bundle.main.infoDictionary
        let albumName = infoDict?["CFBundleDisplayName"] as? String ?? ""
        
        ko_saveImageToPhotoLibrary(image: composedImage, albumName: albumName, completion: completion)
    }
    
    /// Generate QR code image
    private func ko_generateQRCodeImage(qrUrl: String, targetWidth: CGFloat) -> UIImage? {
        let filterName = "CIQRCodeGenerator"
        let qrFilter = CIFilter(name: filterName)
        
        if qrFilter == nil {
            return nil
        }
        
        let urlData = Data(qrUrl.utf8)
        qrFilter!.setValue(urlData, forKey: "inputMessage")
        qrFilter!.setValue("M", forKey: "inputCorrectionLevel")
        
        let generatedImage = qrFilter!.outputImage
        if generatedImage == nil {
            return nil
        }
        
        let imageExtent = generatedImage!.extent
        let originalWidth = imageExtent.size.width
        let originalHeight = imageExtent.size.height
        
        let scaleFactorX = targetWidth / originalWidth
        let scaleFactorY = targetWidth / originalHeight
        let scaleTransform = CGAffineTransform(scaleX: scaleFactorX, y: scaleFactorY)
        
        let scaledCIImage = generatedImage!.transformed(by: scaleTransform)
        let scaledUIImage = UIImage(ciImage: scaledCIImage)
        
        return scaledUIImage
    }
    
    /// Compose image with text
    private func ko_composeImageWithText(qrImage: UIImage, width: CGFloat, text: String) -> UIImage {
        let marginRatio = 0.3 as CGFloat
        let marginSize = width * marginRatio
        let textAreaHeight = 50 as CGFloat
        
        let totalImageHeight = width + textAreaHeight + marginSize * 3
        let imageSize = CGSize(width: width + marginSize * 2, height: totalImageHeight)
        
        let graphicsRenderer = UIGraphicsImageRenderer(size: imageSize)
        let renderedImage = graphicsRenderer.image { context in
            let backgroundColor = UIColor.white
            backgroundColor.setFill()
            
            let fillRect = CGRect(origin: .zero, size: imageSize)
            context.fill(fillRect)
            
            let qrDrawRect = CGRect(x: marginSize, y: marginSize, width: width, height: width)
            qrImage.draw(in: qrDrawRect)
            
            let textYPosition = width + marginSize + 60
            let textDrawRect = CGRect(x: marginSize, y: textYPosition, width: width, height: textAreaHeight)
            
            let paragraphStyle = NSMutableParagraphStyle()
            paragraphStyle.alignment = .center
            let fontSize = 30 as CGFloat
            let textFont = UIFont.boldSystemFont(ofSize: fontSize)
            let textColor = UIColor.black
            
            var textAttributes: [NSAttributedString.Key: Any] = [:]
            textAttributes[.font] = textFont
            textAttributes[.foregroundColor] = textColor
            textAttributes[.paragraphStyle] = paragraphStyle
            
            let nsText = text as NSString
            nsText.draw(in: textDrawRect, withAttributes: textAttributes)
        }
        
        return renderedImage
    }
    
    /// Save image to photo library
    private func ko_saveImageToPhotoLibrary(image: UIImage, albumName: String, completion: @escaping (Bool, String?) -> Void) {
        PHPhotoLibrary.requestAuthorization { [weak self] authStatus in
            guard let self = self else {
                completion(false, "Instance released")
                return
            }
            
            var isAuthorized = false
            
            if #available(iOS 14, *) {
                let isFullAccess = (authStatus == .authorized)
                let isLimitedAccess = (authStatus == .limited)
                isAuthorized = (isFullAccess || isLimitedAccess)
            } else {
                isAuthorized = (authStatus == .authorized)
            }
            
            if !isAuthorized {
                completion(false, "Album access denied")
                return
            }
            
            let photoLibrary = PHPhotoLibrary.shared()
            let targetAlbum = self.ko_findOrCreateAlbum(name: albumName)
            
            var saveContext: [String: Any] = [:]
            saveContext["image"] = image
            saveContext["album"] = targetAlbum as Any
            saveContext["library"] = photoLibrary
            
            self.ko_performSaveToAlbum(context: saveContext, completion: completion)
        }
    }
    
    /// Find or create album
    private func ko_findOrCreateAlbum(name: String) -> PHAssetCollection? {
        let fetchOptions: PHFetchOptions? = nil
        let albumType = PHAssetCollectionType.album
        let albumSubtype = PHAssetCollectionSubtype.albumRegular
        
        let existingCollections = PHAssetCollection.fetchAssetCollections(with: albumType, subtype: albumSubtype, options: fetchOptions)
        
        var foundAlbum: PHAssetCollection? = nil
        existingCollections.enumerateObjects { collection, _, stopPointer in
            let collectionTitle = collection.localizedTitle
            let isMatchingAlbum = (collectionTitle == name)
            
            if isMatchingAlbum {
                foundAlbum = collection
                stopPointer.pointee = true
            }
        }
        
        if foundAlbum != nil {
            return foundAlbum
        }
        
        var albumPlaceholder: PHObjectPlaceholder? = nil
        let photoLibrary = PHPhotoLibrary.shared()
        
        do {
            try photoLibrary.performChangesAndWait {
                let createReq = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: name)
                albumPlaceholder = createReq.placeholderForCreatedAssetCollection
            }
        } catch {
            return nil
        }
        
        if albumPlaceholder == nil {
            return nil
        }
        
        let placeholderId = albumPlaceholder!.localIdentifier
        let createdAlbums = PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [placeholderId], options: fetchOptions)
        return createdAlbums.firstObject
    }
    
    /// Perform save to album
    private func ko_performSaveToAlbum(context: [String: Any], completion: @escaping (Bool, String?) -> Void) {
        let image = context["image"] as! UIImage
        let album = context["album"] as? PHAssetCollection
        let library = context["library"] as! PHPhotoLibrary
        
        library.performChanges({
            let assetCreateRequest = PHAssetChangeRequest.creationRequestForAsset(from: image)
            let createdAssetPlaceholder = assetCreateRequest.placeholderForCreatedAsset
            
            if album != nil && createdAssetPlaceholder != nil {
                let albumChangeRequest = PHAssetCollectionChangeRequest(for: album!)
                
                if albumChangeRequest != nil {
                    let assetsToAdd = [createdAssetPlaceholder!] as NSArray
                    albumChangeRequest!.addAssets(assetsToAdd)
                }
            }
        }) { saveSuccess, saveError in
            if saveError != nil {
                let errorDesc = saveError!.localizedDescription
                completion(false, errorDesc)
            } else {
                completion(saveSuccess, nil)
            }
        }
    }
}
