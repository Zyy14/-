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
    
    // MARK: - Setup
    
    private func ko_setupSimpleWebCallback() {
        
        let weakSelf = { [weak self] () -> KoWebViewModel? in
            return self
        }
        KoApp.default.ko_onSimpleWebShow = { show in
            let components: [String] = [
                "innerWebShow(",
                "'",
                show ? "1" : "0",
                "'",
                ")",
                ";"
            ]
            let assembled = components.reduce("") { partial, next in
                return partial + next
            }
            weakSelf()?.ko_onEvaluateJS?(assembled)
        }
    }
    
    // MARK: - AppsFlyer Conversion
    
    /// 准备AppsFlyer转化数据的回调处理
    func ko_prepareConversion() {
        
        let hasConversion = KoApp.default.ko_afConversion != nil
        guard !hasConversion else { return }
        
        let deliveryHandler: () -> Void = { [weak self] in
            guard let strongSelf = self else { return }
            strongSelf.ko_afConversionCheck = true
            strongSelf.ko_deliverAfConversionIfNeeded()
        }
        KoApp.default.ko_onAfConversion = deliveryHandler
    }
    
    /// 在适当时机向WebView传递AF转化数据
    func ko_deliverAfConversionIfNeeded() {
        
        let conditionsMet = ko_afConversionCheck && ko_didFinishLoad
        guard conditionsMet else { return }
        
        ko_afConversionCheck = false
        KoApp.default.ko_onAfConversion = nil
        
        let conversionDict = KoApp.default.ko_afConversion
        let jsonResult = ko_serializeToJson(conversionDict)
        
        guard let jsonString = jsonResult else { return }
        
        let scriptParts = ["afConversion('", jsonString, "');"]
        let finalScript = scriptParts.joined()
        
        let delayTime = DispatchTime.now() + 5
        DispatchQueue.main.asyncAfter(deadline: delayTime) { [weak self] in
            self?.ko_onEvaluateJS?(finalScript)
        }
    }
    
    private func ko_serializeToJson(_ dict: [String: Any]?) -> String? {
        guard let dictionary = dict else { return nil }
        guard let data = try? JSONSerialization.data(withJSONObject: dictionary, options: []) else { return nil }
        return String(data: data, encoding: .utf8)
    }
    
    // MARK: - WebView Configuration
    
    /// 创建并配置WebView的用户内容控制器
    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        
        let controller = WKUserContentController()
        
        let scriptGenerators: [() -> WKUserScript?] = [
            { [weak self] in self?.ko_createConfigScript() },
            { [weak self] in self?.ko_createSafeAreaScript() },
            { [weak self] in self?.ko_createLogoScript() }
        ]
        
        scriptGenerators.forEach { generator in
            if let script = generator() {
                controller.addUserScript(script)
            }
        }
        
        ko_registerMessageHandlers(controller, delegate: delegate)
        
        return controller
    }
    
    private func ko_registerMessageHandlers(_ controller: WKUserContentController, delegate: WKScriptMessageHandler) {
        let handlerNames = ko_messageHandlers
        handlerNames.forEach { name in
            let weakHandler = KoWeakScriptMessageHandler(delegate: delegate)
            controller.add(weakHandler, name: name)
        }
    }
    
    /// 创建应用配置脚本注入到WebView
    private func ko_createConfigScript() -> WKUserScript {
        
        let configJson = ko_loginConfigJson()
        let scriptSource = ko_buildWindowAssignment(key: "appConfigOptions", value: configJson)
        return ko_buildUserScript(source: scriptSource)
    }
    
    /// 创建安全区域脚本注入到WebView
    private func ko_createSafeAreaScript() -> WKUserScript {
        
        let insets = UIApplication.shared.windows.first?.safeAreaInsets
        let insetValues = ko_extractSafeAreaValues(insets)
        let objectBody = ko_buildSafeAreaObjectBody(insetValues)
        let scriptSource = "window.safeAreaInsets = { " + objectBody + "};"
        return ko_buildUserScript(source: scriptSource)
    }
    
    private func ko_extractSafeAreaValues(_ insets: UIEdgeInsets?) -> [String: String] {
        var values: [String: String] = [:]
        values["top"] = String(format: "%.0f", insets?.top ?? 0)
        values["bottom"] = String(format: "%.0f", insets?.bottom ?? 0)
        values["left"] = String(format: "%.0f", insets?.left ?? 0)
        values["right"] = String(format: "%.0f", insets?.right ?? 0)
        return values
    }
    
    private func ko_buildSafeAreaObjectBody(_ values: [String: String]) -> String {
        let orderedKeys = ["top", "bottom", "left", "right"]
        var parts: [String] = []
        orderedKeys.forEach { key in
            let val = values[key] ?? "0"
            let isLast = key == "right"
            let separator = isLast ? " " : ", "
            parts.append(String(format: "%@: %@%@", key, val, separator))
        }
        return parts.joined()
    }
    
    private func ko_buildUserScript(source: String) -> WKUserScript {
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    private func ko_buildWindowAssignment(key: String, value: String) -> String {
        return String(format: "window.%@ = %@;", key, value)
    }
    
    /// 创建Logo脚本注入到WebView
    private func ko_createLogoScript() -> WKUserScript? {
        
        let logoName = KoApp.default.ko_roundLogoName
        let imageResult = ko_loadLogoImage(logoName)
        guard let imageData = imageResult else { return nil }
        
        let base64Content = ko_encodeImageToBase64(imageData)
        let scriptContent = ko_buildLogoScriptContent(base64Content)
        return ko_buildUserScript(source: scriptContent)
    }
    
    private func ko_loadLogoImage(_ name: String) -> Data? {
        guard let image = UIImage(named: name) else { return nil }
        return image.jpegData(compressionQuality: 0.2)
    }
    
    private func ko_encodeImageToBase64(_ data: Data) -> String {
        return "data:image/jpeg;base64," + data.base64EncodedString()
    }
    
    private func ko_buildLogoScriptContent(_ base64: String) -> String {
        return "window.appIconBase64 = " +
            "'" +
            base64 +
            "'" +
            ";"
    }
    
    private var ko_messageHandlers: [String] {
        
        let handlerList: [String] = [
            "Logout",
            "OpenAppBrowser",
            "OpenLink",
            "LogPurchase",
            "OpenAppStoreReview",
            "OpenAppSettings",
            "UpdateCoins",
            "newTppClose",
            "openVipService",
            "recharge",
            "DidMoveToMainPage",
            "EnableEdgePan",
            "OpenInternalWeb",
            "CallNativeAction",
            "UpdateLanguage",
            "OpenAppPurchase"
        ]
        var result: [String] = []
        handlerList.forEach { name in
            result.append(name)
        }
        return result
    }
    
    // MARK: - Configuration
    
    /// 生成登录配置JSON字符串
    func ko_loginConfigJson() -> String {
        
        var configData: [String: Any] = [:]
        
        ko_populateHeaders(&configData)
        ko_populateBaseUrls(&configData)
        ko_populatePackageInfo(&configData)
        ko_populateAppData(&configData)
        ko_populateFeatureFlags(&configData)
        ko_populatePushConfig(&configData)
        
        let jsonData = try! JSONSerialization.data(withJSONObject: configData, options: .fragmentsAllowed)
        return String(data: jsonData, encoding: .utf8)!
    }
    
    private func ko_populateHeaders(_ data: inout [String: Any]) {
        data["http_headers"] = KoDependencyContainer.default.ko_networkClient.ko_buildHeaders()
    }
    
    private func ko_populateBaseUrls(_ data: inout [String: Any]) {
        var urls: [String: String] = [:]
        urls["app"] = KoApp.default.ko_app
        urls["im"] = KoApp.default.ko_im
        urls["log"] = KoApp.default.ko_log
        urls["privacyLink"] = KoApp.default.ko_privacy
        urls["termsLink"] = KoApp.default.ko_terms
        data["appBaseUrl"] = urls
    }
    
    private func ko_populatePackageInfo(_ data: inout [String: Any]) {
        var info: [String: String] = [:]
        info["lanId"] = Locale.current.languageCode ?? "en"
        
        let displayName = Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String
        let bundleName = Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String
        info["appName"] = displayName ?? (bundleName ?? "")
        info["packageName"] = KoApp.default.ko_pkg
        data["appPackageInfo"] = info
    }
    
    private func ko_populateAppData(_ data: inout [String: Any]) {
        let appInstance = KoApp.default
        data["encConfigData"] = appInstance.ko_encConfig ?? [:]
        data["strategyData"] = appInstance.ko_strategy ?? [:]
        data["userInfo"] = appInstance.ko_user ?? [:]
        data["isNewUser"] = appInstance.ko_isNewUser ? "1" : "0"
        data["appId"] = appInstance.ko_appId
        data["afKey"] = appInstance.ko_afKey
        data["afConversion"] = appInstance.ko_afConversion ?? [:]
        data["inviteCode"] = appInstance.ko_inviteCode ?? ""
        data["defaultInviteCode"] = appInstance.ko_defaultInviteCode
    }
    
    private func ko_populateFeatureFlags(_ data: inout [String: Any]) {
        data["takeOverThirdPayWeb"] = "1"
        data["takeOverFilePreviewWeb"] = "1"
        data["takeOverBannerWeb"] = "0"
        data["supportWhatsappTg"] = "1"
        data["supportRemotePush"] = "1"
    }
    
    private func ko_populatePushConfig(_ data: inout [String: Any]) {
        let pushService = KoRemotePushService.ko_shared
        data["pushConfigFinish"] = pushService.ko_pushConfigFinish ? "1" : "0"
        data["remotePushEnable"] = pushService.ko_remotePushEnable ? "1" : "0"
    }
    
    /// 获取WebView初始加载URL
    func ko_getInitialURL() -> URL {
        
        let baseUrl = ko_resolveBaseUrl()
        let timestampSuffix = String(format: "?t=%.0f", Date().timeIntervalSince1970)
        let fullUrl = baseUrl + timestampSuffix
        return URL(string: fullUrl)!
    }
    
    private func ko_resolveBaseUrl() -> String {
        let webIndexUrl = KoApp.default.ko_webIndexUrl
        let isValidUrl = webIndexUrl.flatMap { URL(string: $0) } != nil
        return isValidUrl ? webIndexUrl! : KoApp.default.ko_appWebUrl
    }
    
    // MARK: - Analytics
    
    /// 记录购买事件到分析平台
    func ko_logPurchase(data: [String: Any]) {
        
        let purchaseInfo = ko_extractPurchaseInfo(data)
        guard let amount = purchaseInfo["amount"] as? Double,
              let currency = purchaseInfo["currency"] as? String else { return }
        
        KoDependencyContainer.default.ko_analyticsService.ko_trackPurchase(amount: amount, currency: currency)
    }
    
    private func ko_extractPurchaseInfo(_ data: [String: Any]) -> [String: Any] {
        var result: [String: Any] = [:]
        result["amount"] = data["paidAmount"]
        result["currency"] = data["paidCurrency"]
        return result
    }
    
    // MARK: - Network
    
    /// 检查网络可用性
    func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        
        let networkMonitor = NWPathMonitor()
        let monitorQueue = DispatchQueue(label: "")
        
        let pathHandler: (NWPath) -> Void = { path in
            let isAvailable = path.status == .satisfied
            DispatchQueue.main.async {
                completion(isAvailable)
            }
            networkMonitor.cancel()
        }
        
        networkMonitor.pathUpdateHandler = pathHandler
        networkMonitor.start(queue: monitorQueue)
    }
    
    // MARK: - Image Processing
    
    /// 加载和解密图片资源
    func ko_imageWithName(name: String) -> UIImage? {
        
        let loadResult = ko_loadResourceData(name)
        guard let resourceData = loadResult else { return nil }
        guard resourceData.count > 2 else { return nil }
        
        let bytes = [UInt8](resourceData)
        
        let formatCheckResult = ko_checkImageFormat(bytes)
        if formatCheckResult {
            return UIImage(data: resourceData)
        }
        
        let decryptedData = ko_decryptImageData(bytes)
        return UIImage(data: decryptedData)
    }
    
    private func ko_loadResourceData(_ name: String) -> Data? {
        guard let path = Bundle.main.path(forResource: name, ofType: nil) else { return nil }
        let fileUrl = URL(fileURLWithPath: path)
        return try? Data(contentsOf: fileUrl, options: .mappedIfSafe)
    }
    
    private func ko_checkImageFormat(_ bytes: [UInt8]) -> Bool {
        guard bytes.count >= 8 else { return false }
        
        let pngSignature: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
        let headerBytes = Array(bytes.prefix(8))
        let matchesPng = headerBytes == pngSignature
        let matchesJpg = bytes[0] == 0xFF && bytes[1] == 0xD8
        
        return matchesPng || matchesJpg
    }
    
    private func ko_decryptImageData(_ bytes: [UInt8]) -> Data {
        let decryptionKey = bytes[0]
        let encryptedBytes = bytes[1...]
        let decryptedBytes = encryptedBytes.map { $0 ^ decryptionKey }
        return Data(decryptedBytes)
    }
    
    // MARK: - Data Processing
    
    /// 处理绑定数据转换为JavaScript调用
    func ko_handleBind(_ info: [String: Any]) -> String? {
        
        guard let jsonString = ko_serializeToJson(info) else { return nil }
        
        let escapeRules: [(String, String)] = [
            ("\\", "\\\\"),
            ("'", "\\'"),
            ("\n", "\\n")
        ]
        let safeString = ko_applyEscapeRules(jsonString, rules: escapeRules)
        
        return ko_wrapInFunctionCall(function: "inviteCodeBindResult", value: safeString, quote: "'")
    }
    
    private func ko_applyEscapeRules(_ input: String, rules: [(String, String)]) -> String {
        var result = input
        rules.forEach { pair in
            result = result.replacingOccurrences(of: pair.0, with: pair.1)
        }
        return result
    }
    
    private func ko_wrapInFunctionCall(function: String, value: String, quote: String) -> String {
        return function + "(" +
            quote +
            value +
            quote +
            ");"
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        
        let resultValue = data["result"] as? Bool
        let isSuccess = resultValue == true
        
        guard isSuccess else {
            let errorMsg = data["msg"] as? String
            return (false, errorMsg, nil)
        }
        
        let configJson = ko_loginConfigJson()
        let escapeRules: [(String, String)] = [
            ("\\", "\\\\"),
            ("\"", "\\\"")
        ]
        let escapedJson = ko_applyEscapeRules(configJson, rules: escapeRules)
        let script = ko_wrapInFunctionCall(function: "backgroundLoginSuccess", value: escapedJson, quote: "\"")
        
        return (true, nil, script)
    }
    
    // MARK: - JavaScript Callbacks
    
    /// 构建Native动作回调的JavaScript脚本
    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        
        let resultDict = ko_buildResultDict(code: code, actionId: actionId, extra: extraData)
        let callbackDict = ko_buildCallbackDict(action: action, result: resultDict)
        
        guard let jsonString = ko_serializeToJson(callbackDict) else { return nil }
        
        let escapeRules: [(String, String)] = [
            ("\\", "\\\\"),
            ("\"", "\\\""),
            ("'", "\\'"),
            ("\n", "\\n")
        ]
        let safeString = ko_applyEscapeRules(jsonString, rules: escapeRules)
        
        return ko_wrapInFunctionCall(function: "onNativeActionResult", value: safeString, quote: "\"")
    }
    
    private func ko_buildResultDict(code: Int, actionId: String, extra: [String: Any]?) -> [String: Any] {
        var dict: [String: Any] = [:]
        dict["code"] = code
        dict["actionId"] = actionId
        
        extra?.forEach { key, value in
            dict[key] = value
        }
        return dict
    }
    
    private func ko_buildCallbackDict(action: String, result: [String: Any]) -> [String: Any] {
        var dict: [String: Any] = [:]
        dict["action"] = action
        dict["result"] = result
        return dict
    }
    
    /// 构建IAP日志回调的JavaScript脚本
    func ko_buildIapLogScript(json: String) -> String {
        
        let escapeRules: [(String, String)] = [
            ("\\", "\\\\"),
            ("\"", "\\\"")
        ]
        let escapedJson = ko_applyEscapeRules(json, rules: escapeRules)
        return ko_wrapInFunctionCall(function: "iapLog", value: escapedJson, quote: "\"")
    }
    
    /// 构建应用生命周期事件的JavaScript脚本
    func ko_buildAppLifecycleScript(state: String) -> String {
        
        let eventDetail = "{result: " + "'" + state + "'" + "}"
        return ko_buildCustomEventScript(event: "AppLifecycleState", detail: eventDetail)
    }
    
    private func ko_buildCustomEventScript(event: String, detail: String) -> String {
        return "window.dispatchEvent(new CustomEvent('" + event + "', { detail: " + detail + "}));"
    }
    
    /// 构建截屏事件的JavaScript脚本
    func ko_buildScreenshotScript() -> String {
        return "window.dispatchEvent( new CustomEvent( 'onScreenShot', { detail: JSON.stringify({ data: true }) } ) );"
    }
    
    /// 构建屏幕录制事件的JavaScript脚本
    func ko_buildScreenRecordingScript(isRecording: Bool) -> String {
        
        let recordingValue = String(describing: isRecording)
        return String(format: "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: %@ }) } ) )", recordingValue)
    }
    
    /// 构建键盘高度变化的JavaScript脚本
    func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        
        let heightStr = String(describing: height)
        let durationValue = height == 0 ? 0 : duration
        let durationStr = String(describing: durationValue)
        return String(format: "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: %@, duration: %@ } }));", heightStr, durationStr)
    }
    
    // MARK: - Notifications
    
    /// 发送本地通知
    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        
        let notificationCenter = UNUserNotificationCenter.current()
        let authOptions: UNAuthorizationOptions = [.alert, .sound]
        
        notificationCenter.requestAuthorization(options: authOptions) { [weak self] granted, error in
            let authFailed = !granted || error != nil
            guard !authFailed else {
                let errorMessage = error?.localizedDescription ?? "Authorization denied"
                completion(false, errorMessage)
                return
            }
            
            let notificationParams: [String: Any] = [
                "title": title,
                "content": content,
                "payload": payload
            ]
            self?.ko_scheduleLocalNotification(notificationParams, center: notificationCenter, completion: completion)
        }
    }
    
    private func ko_scheduleLocalNotification(_ params: [String: Any], center: UNUserNotificationCenter, completion: @escaping (Bool, String?) -> Void) {
        let notificationContent = UNMutableNotificationContent()
        notificationContent.title = params["title"] as? String ?? ""
        notificationContent.body = params["content"] as? String ?? ""
        notificationContent.userInfo = ["payload": params["payload"] as? String ?? ""]
        
        let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
        let requestId = UUID().uuidString
        let request = UNNotificationRequest(identifier: requestId, content: notificationContent, trigger: trigger)
        
        center.add(request) { error in
            let success = error == nil
            let errorMsg = error?.localizedDescription
            completion(success, errorMsg)
        }
    }
    
    // MARK: - QR Code Generation
    
    /// 生成并保存二维码图片到相册
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        
        let qrResult = ko_generateQRCodeImage(url: qrUrl, targetWidth: width)
        guard let qrImage = qrResult.image else {
            completion(false, qrResult.error)
            return
        }
        
        let composedImage = ko_composeQRWithText(qrImage: qrImage, width: width, text: text)
        let albumName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""
        
        ko_saveImageToAlbum(composedImage, albumName: albumName, completion: completion)
    }
    
    private func ko_generateQRCodeImage(url: String, targetWidth: CGFloat) -> (image: UIImage?, error: String) {
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else {
            return (nil, "Failed to create QR code filter")
        }
        
        let inputData = Data(url.utf8)
        filter.setValue(inputData, forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        
        guard let ciImage = filter.outputImage else {
            return (nil, "Failed to generate QR code")
        }
        
        let scaleX = targetWidth / ciImage.extent.size.width
        let scaleY = targetWidth / ciImage.extent.size.height
        let scaledImage = ciImage.transformed(by: CGAffineTransform(scaleX: scaleX, y: scaleY))
        
        return (UIImage(ciImage: scaledImage), "")
    }
    
    private func ko_composeQRWithText(qrImage: UIImage, width: CGFloat, text: String) -> UIImage {
        let margin: CGFloat = width * 0.3
        let textHeight: CGFloat = 50
        let totalHeight = width + textHeight + margin * 3
        let canvasSize = CGSize(width: width + margin * 2, height: totalHeight)
        
        let renderer = UIGraphicsImageRenderer(size: canvasSize)
        return renderer.image { ctx in
            UIColor.white.setFill()
            ctx.fill(CGRect(origin: .zero, size: canvasSize))
            
            let qrRect = CGRect(x: margin, y: margin, width: width, height: width)
            qrImage.draw(in: qrRect)
            
            let textAttrs = ko_buildTextAttributes()
            let textRect = CGRect(x: margin, y: width + margin + 60, width: width, height: textHeight)
            (text as NSString).draw(in: textRect, withAttributes: textAttrs)
        }
    }
    
    private func ko_buildTextAttributes() -> [NSAttributedString.Key: Any] {
        let paragraph = NSMutableParagraphStyle()
        paragraph.alignment = .center
        
        var attrs: [NSAttributedString.Key: Any] = [:]
        attrs[.font] = UIFont.boldSystemFont(ofSize: 30)
        attrs[.foregroundColor] = UIColor.black
        attrs[.paragraphStyle] = paragraph
        return attrs
    }
    
    private func ko_saveImageToAlbum(_ image: UIImage, albumName: String, completion: @escaping (Bool, String?) -> Void) {
        PHPhotoLibrary.requestAuthorization { [weak self] status in
            let authorized = self?.ko_checkPhotoAuthorization(status) ?? false
            
            guard authorized else {
                completion(false, "Album access denied")
                return
            }
            
            let album = self?.ko_findOrCreateAlbum(albumName)
            self?.ko_performSaveToAlbum(image, album: album, completion: completion)
        }
    }
    
    private func ko_checkPhotoAuthorization(_ status: PHAuthorizationStatus) -> Bool {
        if #available(iOS 14, *) {
            return status == .authorized || status == .limited
        }
        return status == .authorized
    }
    
    private func ko_findOrCreateAlbum(_ name: String) -> PHAssetCollection? {
        let fetchOptions: PHFetchOptions? = nil
        let collections = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .albumRegular, options: fetchOptions)
        
        var foundAlbum: PHAssetCollection?
        collections.enumerateObjects { collection, _, stop in
            let matches = collection.localizedTitle == name
            if matches {
                foundAlbum = collection
                stop.pointee = true
            }
        }
        
        guard foundAlbum == nil else { return foundAlbum }
        
        var placeholder: PHObjectPlaceholder?
        do {
            try PHPhotoLibrary.shared().performChangesAndWait {
                let createRequest = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: name)
                placeholder = createRequest.placeholderForCreatedAssetCollection
            }
        } catch {
            return nil
        }
        
        guard let placeholderId = placeholder?.localIdentifier else { return nil }
        return PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [placeholderId], options: nil).firstObject
    }
    
    private func ko_performSaveToAlbum(_ image: UIImage, album: PHAssetCollection?, completion: @escaping (Bool, String?) -> Void) {
        PHPhotoLibrary.shared().performChanges({
            let creationRequest = PHAssetChangeRequest.creationRequestForAsset(from: image)
            
            guard let targetAlbum = album else { return }
            guard let albumChangeRequest = PHAssetCollectionChangeRequest(for: targetAlbum) else { return }
            guard let assetPlaceholder = creationRequest.placeholderForCreatedAsset else { return }
            
            albumChangeRequest.addAssets([assetPlaceholder] as NSArray)
        }) { success, error in
            if let error = error {
                completion(false, error.localizedDescription)
            } else {
                completion(success, nil)
            }
        }
    }
}
