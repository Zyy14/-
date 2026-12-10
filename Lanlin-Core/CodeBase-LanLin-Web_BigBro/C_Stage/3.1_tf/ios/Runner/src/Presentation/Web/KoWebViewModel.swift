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
    
    private lazy var ko_scriptAssembler: (([String]) -> String) = { parts in
        var assembled = ""
        for segment in parts {
            assembled = assembled + segment
        }
        return assembled
    }
    
    private lazy var ko_jsonEncoder: (([String: Any]) -> String?) = { dict in
        guard let encoded = try? JSONSerialization.data(withJSONObject: dict, options: []) else {
            return nil
        }
        return String(data: encoded, encoding: .utf8)
    }
    
    // MARK: - Initialization
    override init() {
        super.init()
        ko_setupSimpleWebCallback()
    }
    
    // MARK: - Setup
    
    private func ko_setupSimpleWebCallback() {
        let buildShowScript: (Bool) -> String = { [weak self] visible in
            guard let assembler = self?.ko_scriptAssembler else { return "" }
            let visibilityFlag = visible ? "1" : "0"
            let scriptParts = ["innerWebShow(", "'", visibilityFlag, "'", ")", ";"]
            return assembler(scriptParts)
        }
        
        KoApp.default.ko_onSimpleWebShow = { [weak self] show in
            let script = buildShowScript(show)
            self?.ko_onEvaluateJS?(script)
        }
    }
    
    // MARK: - AppsFlyer Conversion
    
    /// 准备AppsFlyer转化数据的回调处理
    func ko_prepareConversion() {
        let conversionExists = KoApp.default.ko_afConversion != nil
        guard !conversionExists else { return }
        
        let conversionHandler: () -> Void = { [weak self] in
            self?.ko_markConversionReady()
        }
        KoApp.default.ko_onAfConversion = conversionHandler
    }
    
    /// 标记转化数据就绪
    private func ko_markConversionReady() {
        ko_afConversionCheck = true
        ko_deliverAfConversionIfNeeded()
    }
    
    /// 在适当时机向WebView传递AF转化数据
    func ko_deliverAfConversionIfNeeded() {
        let stateReady = ko_afConversionCheck && ko_didFinishLoad
        guard stateReady else { return }
        
        ko_afConversionCheck = false
        KoApp.default.ko_onAfConversion = nil
        
        guard let conversionScript = ko_buildAfConversionScript() else { return }
        
        let delayedExecution: () -> Void = { [weak self] in
            self?.ko_onEvaluateJS?(conversionScript)
        }
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + 5, execute: delayedExecution)
    }
    
    /// 构建AF转化脚本
    private func ko_buildAfConversionScript() -> String? {
        guard let dict = KoApp.default.ko_afConversion else { return nil }
        guard let jsonString = ko_jsonEncoder(dict) else { return nil }
        return ko_scriptAssembler(["afConversion('", jsonString, "');"])
    }
    
    // MARK: - WebView Configuration
    
    /// 创建并配置WebView的用户内容控制器
    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        let controller = WKUserContentController()
        
        let scriptProviders: [() -> WKUserScript?] = [
            { [weak self] in self?.ko_createConfigScript() },
            { [weak self] in self?.ko_createSafeAreaScript() },
            { [weak self] in self?.ko_createLogoScript() }
        ]
        
        scriptProviders.compactMap { $0() }.forEach { controller.addUserScript($0) }
        
        ko_registerMessageHandlers(controller: controller, delegate: delegate)
        
        return controller
    }
    
    /// 注册消息处理器
    private func ko_registerMessageHandlers(controller: WKUserContentController, delegate: WKScriptMessageHandler) {
        let handlerFactory: (String) -> Void = { name in
            let weakHandler = KoWeakScriptMessageHandler(delegate: delegate)
            controller.add(weakHandler, name: name)
        }
        ko_messageHandlers.forEach(handlerFactory)
    }
    
    /// 创建应用配置脚本注入到WebView
    private func ko_createConfigScript() -> WKUserScript {
        let configJson = ko_loginConfigJson()
        let scriptSource = ko_scriptAssembler(["window.appConfigOptions = ", configJson, ";"])
        return ko_createInjectionScript(source: scriptSource)
    }
    
    /// 创建注入脚本的工厂方法
    private func ko_createInjectionScript(source: String) -> WKUserScript {
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    /// 创建安全区域脚本注入到WebView
    private func ko_createSafeAreaScript() -> WKUserScript {
        let insets = ko_extractSafeAreaInsets()
        let scriptSource = ko_formatSafeAreaScript(insets: insets)
        return ko_createInjectionScript(source: scriptSource)
    }
    
    /// 提取安全区域数据
    private func ko_extractSafeAreaInsets() -> [String: CGFloat] {
        let windowInsets = UIApplication.shared.windows.first?.safeAreaInsets
        var insetsMap: [String: CGFloat] = [:]
        insetsMap["top"] = windowInsets?.top ?? 0
        insetsMap["bottom"] = windowInsets?.bottom ?? 0
        insetsMap["left"] = windowInsets?.left ?? 0
        insetsMap["right"] = windowInsets?.right ?? 0
        return insetsMap
    }
    
    /// 格式化安全区域脚本
    private func ko_formatSafeAreaScript(insets: [String: CGFloat]) -> String {
        let topVal = String(format: "%.0f", insets["top"] ?? 0)
        let bottomVal = String(format: "%.0f", insets["bottom"] ?? 0)
        let leftVal = String(format: "%.0f", insets["left"] ?? 0)
        let rightVal = String(format: "%.0f", insets["right"] ?? 0)
        
        var parts: [String] = []
        parts.append("window.safeAreaInsets = { ")
        parts.append(String(format: "top: %@, ", topVal))
        parts.append(String(format: "bottom: %@, ", bottomVal))
        parts.append(String(format: "left: %@, ", leftVal))
        parts.append(String(format: "right: %@ ", rightVal))
        parts.append("};")
        return ko_scriptAssembler(parts)
    }
    
    /// 创建Logo脚本注入到WebView
    private func ko_createLogoScript() -> WKUserScript? {
        guard let base64Data = ko_encodeLogoToBase64() else { return nil }
        let scriptSource = ko_scriptAssembler(["window.appIconBase64 = ", "'", base64Data, "'", ";"])
        return ko_createInjectionScript(source: scriptSource)
    }
    
    /// 将Logo编码为Base64
    private func ko_encodeLogoToBase64() -> String? {
        let logoName = KoApp.default.ko_roundLogoName
        guard let logoImage = UIImage(named: logoName) else { return nil }
        guard let jpegData = logoImage.jpegData(compressionQuality: 0.2) else { return nil }
        return "data:image/jpeg;base64," + jpegData.base64EncodedString()
    }
    
    private var ko_messageHandlers: [String] {
        return [
            "Logout", "OpenAppBrowser", "OpenLink", "LogPurchase",
            "OpenAppStoreReview", "OpenAppSettings", "UpdateCoins",
            "newTppClose", "openVipService", "recharge", "DidMoveToMainPage",
            "EnableEdgePan", "OpenInternalWeb", "CallNativeAction",
            "UpdateLanguage", "OpenAppPurchase"
        ]
    }
    
    // MARK: - Configuration
    
    /// 生成登录配置JSON字符串
    func ko_loginConfigJson() -> String {
        var configData: [String: Any] = [:]
        
        let dataBuilders: [(inout [String: Any]) -> Void] = [
            ko_populateHttpHeaders,
            ko_populateBaseUrls,
            ko_populatePackageInfo,
            ko_populateAppData,
            ko_populatePushConfig
        ]
        
        dataBuilders.forEach { builder in
            builder(&configData)
        }
        
        let jsonData = try! JSONSerialization.data(withJSONObject: configData, options: .fragmentsAllowed)
        return String(data: jsonData, encoding: .utf8)!
    }
    
    /// 填充HTTP头信息
    private func ko_populateHttpHeaders(_ data: inout [String: Any]) {
        data["http_headers"] = KoDependencyContainer.default.ko_networkClient.ko_buildHeaders()
    }
    
    /// 填充基础URL配置
    private func ko_populateBaseUrls(_ data: inout [String: Any]) {
        var urlMap: [String: String] = [:]
        urlMap["app"] = KoApp.default.ko_app
        urlMap["im"] = KoApp.default.ko_im
        urlMap["log"] = KoApp.default.ko_log
        urlMap["privacyLink"] = KoApp.default.ko_privacy
        urlMap["termsLink"] = KoApp.default.ko_terms
        data["appBaseUrl"] = urlMap
    }
    
    /// 填充包信息
    private func ko_populatePackageInfo(_ data: inout [String: Any]) {
        var packageMap: [String: String] = [:]
        packageMap["lanId"] = Locale.current.languageCode ?? "en"
        
        let displayName = Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String
        let bundleName = Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String
        packageMap["appName"] = displayName ?? (bundleName ?? "")
        packageMap["packageName"] = KoApp.default.ko_pkg
        
        data["appPackageInfo"] = packageMap
    }
    
    /// 填充应用数据
    private func ko_populateAppData(_ data: inout [String: Any]) {
        let app = KoApp.default
        data["encConfigData"] = app.ko_encConfig ?? [:]
        data["strategyData"] = app.ko_strategy ?? [:]
        data["userInfo"] = app.ko_user ?? [:]
        data["isNewUser"] = app.ko_isNewUser ? "1" : "0"
        data["appId"] = app.ko_appId
        data["afKey"] = app.ko_afKey
        data["afConversion"] = app.ko_afConversion ?? [:]
        data["takeOverThirdPayWeb"] = "1"
        data["takeOverFilePreviewWeb"] = "1"
        data["takeOverBannerWeb"] = "0"
        data["inviteCode"] = app.ko_inviteCode ?? ""
        data["defaultInviteCode"] = app.ko_defaultInviteCode
        data["isTF"] = "1" // 增加参数表示是TF包
        data["supportRemotePush"] = "1"
        data["supportWhatsappTg"] = "1"
    }
    
    /// 填充推送配置
    private func ko_populatePushConfig(_ data: inout [String: Any]) {
        let pushService = KoRemotePushService.ko_shared
        data["pushConfigFinish"] = pushService.ko_pushConfigFinish ? "1" : "0"
        data["remotePushEnable"] = pushService.ko_remotePushEnable ? "1" : "0"
    }
    
    /// 获取WebView初始加载URL
    func ko_getInitialURL() -> URL {
        let baseUrl = ko_resolveWebBaseUrl()
        let timestampSuffix = String(format: "?t=%.0f", Date().timeIntervalSince1970)
        let fullUrlString = baseUrl + timestampSuffix
        return URL(string: fullUrlString)!
    }
    
    /// 解析Web基础URL
    private func ko_resolveWebBaseUrl() -> String {
        let customUrl = KoApp.default.ko_webIndexUrl
        let isValidCustomUrl = customUrl.flatMap { URL(string: $0) } != nil
        return isValidCustomUrl ? customUrl! : KoApp.default.ko_appWebUrl
    }
    
    // MARK: - Analytics
    
    /// 记录购买事件到分析平台
    func ko_logPurchase(data: [String: Any]) {
        guard let purchaseInfo = ko_extractPurchaseInfo(data: data) else { return }
        KoDependencyContainer.default.ko_analyticsService.ko_trackPurchase(
            amount: purchaseInfo["amount"] as! Double,
            currency: purchaseInfo["currency"] as! String
        )
    }
    
    /// 提取购买信息
    private func ko_extractPurchaseInfo(data: [String: Any]) -> [String: Any]? {
        guard let amount = data["paidAmount"] as? Double else { return nil }
        guard let currency = data["paidCurrency"] as? String else { return nil }
        return ["amount": amount, "currency": currency]
    }
    
    // MARK: - Network
    
    /// 检查网络可用性
    func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        let networkChecker = NWPathMonitor()
        let backgroundQueue = DispatchQueue(label: "")
        
        let statusHandler: (NWPath) -> Void = { path in
            let isConnected = path.status == .satisfied
            let notifyResult: () -> Void = { completion(isConnected) }
            DispatchQueue.main.async(execute: notifyResult)
            networkChecker.cancel()
        }
        
        networkChecker.pathUpdateHandler = statusHandler
        networkChecker.start(queue: backgroundQueue)
    }
    
    // MARK: - Image Processing
    
    /// 加载和解密图片资源
    func ko_imageWithName(name: String) -> UIImage? {
        guard let imageData = ko_loadResourceData(name: name) else { return nil }
        guard imageData.count > 2 else { return nil }
        
        let imageBytes = [UInt8](imageData)
        
        let isStandardFormat = ko_checkStandardImageFormat(bytes: imageBytes)
        guard !isStandardFormat else { return UIImage(data: imageData) }
        
        let decryptedData = ko_decryptImageData(bytes: imageBytes)
        return UIImage(data: decryptedData)
    }
    
    /// 加载资源数据
    private func ko_loadResourceData(name: String) -> Data? {
        guard let resourcePath = Bundle.main.path(forResource: name, ofType: nil) else { return nil }
        let fileUrl = URL(fileURLWithPath: resourcePath)
        return try? Data(contentsOf: fileUrl, options: .mappedIfSafe)
    }
    
    /// 检查是否为标准图片格式
    private func ko_checkStandardImageFormat(bytes: [UInt8]) -> Bool {
        guard bytes.count >= 8 else { return false }
        
        let pngSignature: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
        let headerBytes = Array(bytes.prefix(8))
        
        let isPngFormat = headerBytes == pngSignature
        let isJpegFormat = bytes[0] == 0xFF && bytes[1] == 0xD8
        
        return isPngFormat || isJpegFormat
    }
    
    /// 解密图片数据
    private func ko_decryptImageData(bytes: [UInt8]) -> Data {
        let decryptionKey = bytes[0]
        let encryptedPayload = bytes.dropFirst()
        let decryptedBytes = encryptedPayload.map { $0 ^ decryptionKey }
        return Data(decryptedBytes)
    }
    
    // MARK: - Data Processing
    
    /// 处理绑定数据转换为JavaScript调用
    func ko_handleBind(_ info: [String: Any]) -> String? {
        guard let rawJson = ko_jsonEncoder(info) else { return nil }
        let sanitized = ko_sanitizeForSingleQuote(rawJson)
        return ko_scriptAssembler(["inviteCodeBindResult(", "'", sanitized, "'", ");"])
    }
    
    /// 为单引号包裹的字符串进行转义
    private func ko_sanitizeForSingleQuote(_ input: String) -> String {
        let escapeRules: [(String, String)] = [
            ("\\", "\\\\"),
            ("'", "\\'"),
            ("\n", "\\n")
        ]
        var result = input
        escapeRules.forEach { pair in
            result = result.replacingOccurrences(of: pair.0, with: pair.1)
        }
        return result
    }
    
    /// 为双引号包裹的字符串进行转义
    private func ko_sanitizeForDoubleQuote(_ input: String) -> String {
        let escapeRules: [(String, String)] = [
            ("\\", "\\\\"),
            ("\"", "\\\"")
        ]
        var result = input
        escapeRules.forEach { pair in
            result = result.replacingOccurrences(of: pair.0, with: pair.1)
        }
        return result
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        let isSuccess = (data["result"] as? Bool) == true
        
        guard isSuccess else {
            let errorMsg = data["msg"] as? String
            return (false, errorMsg, nil)
        }
        
        let configJson = ko_loginConfigJson()
        let escapedConfig = ko_sanitizeForDoubleQuote(configJson)
        let script = ko_scriptAssembler(["backgroundLoginSuccess(", "\"", escapedConfig, "\"", ");"])
        
        return (true, nil, script)
    }
    
    // MARK: - JavaScript Callbacks
    
    /// 构建Native动作回调的JavaScript脚本
    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        let callbackPayload = ko_assembleCallbackPayload(action: action, code: code, actionId: actionId, extra: extraData)
        guard let jsonString = ko_jsonEncoder(callbackPayload) else { return nil }
        let sanitized = ko_sanitizeForCallbackScript(jsonString)
        return ko_scriptAssembler(["onNativeActionResult(", "\"", sanitized, "\"", ");"])
    }
    
    /// 组装回调数据负载
    private func ko_assembleCallbackPayload(action: String, code: Int, actionId: String, extra: [String: Any]?) -> [String: Any] {
        var resultPayload: [String: Any] = ["code": code, "actionId": actionId]
        extra?.forEach { key, value in resultPayload[key] = value }
        return ["action": action, "result": resultPayload]
    }
    
    /// 为回调脚本进行字符串转义
    private func ko_sanitizeForCallbackScript(_ input: String) -> String {
        let escapeSequence: [(String, String)] = [
            ("\\", "\\\\"),
            ("\"", "\\\""),
            ("'", "\\'"),
            ("\n", "\\n")
        ]
        var sanitized = input
        escapeSequence.forEach { pair in
            sanitized = sanitized.replacingOccurrences(of: pair.0, with: pair.1)
        }
        return sanitized
    }
    
    /// 构建IAP日志回调的JavaScript脚本
    func ko_buildIapLogScript(json: String) -> String {
        let escaped = ko_sanitizeForDoubleQuote(json)
        return ko_scriptAssembler(["iapLog(", "\"", escaped, "\"", ");"])
    }
    
    /// 构建应用生命周期事件的JavaScript脚本
    func ko_buildAppLifecycleScript(state: String) -> String {
        let eventParts = [
            "window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: ",
            "'", state, "'",
            "}}));"
        ]
        return ko_scriptAssembler(eventParts)
    }
    
    /// 构建截屏事件的JavaScript脚本
    func ko_buildScreenshotScript() -> String {
        return "window.dispatchEvent( new CustomEvent( 'onScreenShot', { detail: JSON.stringify({ data: true }) } ) );"
    }
    
    /// 构建屏幕录制事件的JavaScript脚本
    func ko_buildScreenRecordingScript(isRecording: Bool) -> String {
        let captureState = String(describing: isRecording)
        return String(format: "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: %@ }) } ) )", captureState)
    }
    
    /// 构建键盘高度变化的JavaScript脚本
    func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        let heightValue = String(describing: height)
        let durationValue = String(describing: height == 0 ? 0 : duration)
        return String(format: "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: %@, duration: %@ } }));", heightValue, durationValue)
    }
    
    // MARK: - Notifications
    
    /// 发送本地通知
    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        let notificationCenter = UNUserNotificationCenter.current()
        let authOptions: UNAuthorizationOptions = [.alert, .sound]
        
        let scheduleNotification: () -> Void = {
            let notificationContent = self.ko_buildNotificationContent(title: title, body: content, payload: payload)
            let notificationRequest = self.ko_buildNotificationRequest(content: notificationContent)
            
            notificationCenter.add(notificationRequest) { scheduleError in
                let result = scheduleError == nil
                let errorMessage = scheduleError?.localizedDescription
                completion(result, errorMessage)
            }
        }
        
        notificationCenter.requestAuthorization(options: authOptions) { granted, authError in
            let authFailed = !granted || authError != nil
            guard !authFailed else {
                let failureReason = authError?.localizedDescription ?? "Authorization denied"
                completion(false, failureReason)
                return
            }
            scheduleNotification()
        }
    }
    
    /// 构建通知内容
    private func ko_buildNotificationContent(title: String, body: String, payload: String) -> UNMutableNotificationContent {
        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        content.userInfo = ["payload": payload]
        return content
    }
    
    /// 构建通知请求
    private func ko_buildNotificationRequest(content: UNMutableNotificationContent) -> UNNotificationRequest {
        let delayTrigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
        let requestId = UUID().uuidString
        return UNNotificationRequest(identifier: requestId, content: content, trigger: delayTrigger)
    }
    
    // MARK: - QR Code Generation
    
    /// 生成并保存二维码图片到相册
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        let qrParams: [String: Any] = ["width": width, "url": qrUrl, "text": text]
        
        guard let qrImage = ko_generateQRCodeImage(params: qrParams) else {
            completion(false, "Failed to generate QR code")
            return
        }
        
        let composedImage = ko_composeQRImageWithText(qrImage: qrImage, params: qrParams)
        ko_saveImageToAlbum(image: composedImage, completion: completion)
    }
    
    /// 生成二维码图片
    private func ko_generateQRCodeImage(params: [String: Any]) -> UIImage? {
        guard let qrFilter = CIFilter(name: "CIQRCodeGenerator") else { return nil }
        
        let urlString = params["url"] as? String ?? ""
        let targetWidth = params["width"] as? CGFloat ?? 200
        
        let inputData = Data(urlString.utf8)
        qrFilter.setValue(inputData, forKey: "inputMessage")
        qrFilter.setValue("M", forKey: "inputCorrectionLevel")
        
        guard let ciOutput = qrFilter.outputImage else { return nil }
        
        let scaleRatio = targetWidth / ciOutput.extent.size.width
        let scaleTransform = CGAffineTransform(scaleX: scaleRatio, y: scaleRatio)
        let scaledOutput = ciOutput.transformed(by: scaleTransform)
        
        return UIImage(ciImage: scaledOutput)
    }
    
    /// 合成二维码和文字图片
    private func ko_composeQRImageWithText(qrImage: UIImage, params: [String: Any]) -> UIImage {
        let qrWidth = params["width"] as? CGFloat ?? 200
        let labelText = params["text"] as? String ?? ""
        
        let marginSize: CGFloat = qrWidth * 0.3
        let labelHeight: CGFloat = 50
        let canvasHeight = qrWidth + labelHeight + marginSize * 3
        let canvasSize = CGSize(width: qrWidth + marginSize * 2, height: canvasHeight)
        
        let imageRenderer = UIGraphicsImageRenderer(size: canvasSize)
        
        return imageRenderer.image { renderContext in
            UIColor.white.setFill()
            renderContext.fill(CGRect(origin: .zero, size: canvasSize))
            
            let qrDrawRect = CGRect(x: marginSize, y: marginSize, width: qrWidth, height: qrWidth)
            qrImage.draw(in: qrDrawRect)
            
            let textAttributes = ko_buildTextAttributes()
            let labelRect = CGRect(x: marginSize, y: qrWidth + marginSize + 60, width: qrWidth, height: labelHeight)
            (labelText as NSString).draw(in: labelRect, withAttributes: textAttributes)
        }
    }
    
    /// 构建文字属性
    private func ko_buildTextAttributes() -> [NSAttributedString.Key: Any] {
        let paragraphStyle = NSMutableParagraphStyle()
        paragraphStyle.alignment = .center
        
        var attributes: [NSAttributedString.Key: Any] = [:]
        attributes[.font] = UIFont.boldSystemFont(ofSize: 30)
        attributes[.foregroundColor] = UIColor.black
        attributes[.paragraphStyle] = paragraphStyle
        return attributes
    }
    
    /// 保存图片到相册
    private func ko_saveImageToAlbum(image: UIImage, completion: @escaping (Bool, String?) -> Void) {
        let targetAlbumName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""
        
        PHPhotoLibrary.requestAuthorization { authStatus in
            let isAuthorized = self.ko_checkPhotoAuthStatus(status: authStatus)
            
            guard isAuthorized else {
                completion(false, "Album access denied")
                return
            }
            
            let targetAlbum = self.ko_findOrCreateAlbum(name: targetAlbumName)
            self.ko_performImageSave(image: image, album: targetAlbum, completion: completion)
        }
    }
    
    /// 检查相册授权状态
    private func ko_checkPhotoAuthStatus(status: PHAuthorizationStatus) -> Bool {
        if #available(iOS 14, *) {
            return status == .authorized || status == .limited
        }
        return status == .authorized
    }
    
    /// 查找或创建相册
    private func ko_findOrCreateAlbum(name: String) -> PHAssetCollection? {
        let existingCollections = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .albumRegular, options: nil)
        var foundAlbum: PHAssetCollection?
        
        existingCollections.enumerateObjects { collection, _, stopFlag in
            let matchFound = collection.localizedTitle == name
            guard matchFound else { return }
            foundAlbum = collection
            stopFlag.pointee = true
        }
        
        guard foundAlbum == nil else { return foundAlbum }
        
        var createdPlaceholder: PHObjectPlaceholder?
        do {
            try PHPhotoLibrary.shared().performChangesAndWait {
                let creationRequest = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: name)
                createdPlaceholder = creationRequest.placeholderForCreatedAssetCollection
            }
        } catch {
            return nil
        }
        
        guard let placeholder = createdPlaceholder else { return nil }
        return PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [placeholder.localIdentifier], options: nil).firstObject
    }
    
    /// 执行图片保存操作
    private func ko_performImageSave(image: UIImage, album: PHAssetCollection?, completion: @escaping (Bool, String?) -> Void) {
        PHPhotoLibrary.shared().performChanges({
            let assetCreation = PHAssetChangeRequest.creationRequestForAsset(from: image)
            
            guard let targetAlbum = album else { return }
            guard let albumModification = PHAssetCollectionChangeRequest(for: targetAlbum) else { return }
            guard let assetPlaceholder = assetCreation.placeholderForCreatedAsset else { return }
            
            albumModification.addAssets([assetPlaceholder] as NSArray)
        }) { saveSuccess, saveError in
            let errorDescription = saveError?.localizedDescription
            completion(saveSuccess, errorDescription)
        }
    }
}
