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
    
    // MARK: - Initialization
    init() {
        ko_setupSimpleWebCallback()
    }
    
    // MARK: - Setup
    
    private func ko_setupSimpleWebCallback() {
        KoApp.default.ko_onSimpleWebShow = { [weak self] show in
            let value = show ? "1" : "0"
            let script = self?.ko_buildInnerWebShowScript(flag: value)
            if let script = script {
                self?.ko_onEvaluateJS?(script)
            }
        }
    }
    
    // MARK: - AppsFlyer Conversion
    
    /// 准备AppsFlyer转化数据的回调处理
    func ko_prepareConversion() {
        guard ko_shouldRegisterAfConversionCallback() else {
            return
        }
        KoApp.default.ko_onAfConversion = { [weak self] in
            self?.ko_handleAfConversionReady()
        }
    }
    
    /// 在适当时机向WebView传递AF转化数据
    func ko_deliverAfConversionIfNeeded() {
        guard ko_afConversionCheck, ko_didFinishLoad else {
            return
        }
        ko_afConversionCheck = false
        KoApp.default.ko_onAfConversion = nil
        
        guard let script = ko_buildAfConversionScript() else {
            return
        }
        ko_scheduleAfConversion(script: script)
    }
    
    // MARK: - WebView Configuration
    
    /// 创建并配置WebView的用户内容控制器
    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        let controller = WKUserContentController()
        ko_addUserScripts(to: controller)
        ko_registerMessageHandlers(on: controller, delegate: delegate)
        return controller
    }
    
    /// 创建应用配置脚本注入到WebView
    private func ko_createConfigScript() -> WKUserScript {
        let jsonString = ko_loginConfigJson()
        let script = String(format: "window.appConfigOptions = %@;", jsonString)
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    /// 创建安全区域脚本注入到WebView
    private func ko_createSafeAreaScript() -> WKUserScript {
        let safeAreaInsets = UIApplication.shared.windows.first?.safeAreaInsets
        var parts: [String] = []
        parts.append("window.safeAreaInsets = { ")
        parts.append(String(format: "top: %@, ", String(format: "%.0f", safeAreaInsets?.top ?? 0)))
        parts.append(String(format: "bottom: %@, ", String(format: "%.0f", safeAreaInsets?.bottom ?? 0)))
        parts.append(String(format: "left: %@, ", String(format: "%.0f", safeAreaInsets?.left ?? 0)))
        parts.append(String(format: "right: %@ ", String(format: "%.0f", safeAreaInsets?.right ?? 0)))
        parts.append("};")
        let source = parts.joined()
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    /// 创建Logo脚本注入到WebView
    private func ko_createLogoScript() -> WKUserScript? {
        guard let image = UIImage(named: KoApp.default.ko_roundLogoName),
              let imageData = image.jpegData(compressionQuality: 0.2) else {
            return nil
        }
        
        let base64String = "data:image/jpeg;base64," + imageData.base64EncodedString()
        let script = "window.appIconBase64 = " +
            "'" +
            base64String +
            "'" +
            ";"
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    private var ko_messageHandlers: [String] {
        var names: [String] = []
        names.append("Logout")
        names.append("OpenAppBrowser")
        names.append("OpenLink")
        names.append("LogPurchase")
        names.append("OpenAppStoreReview")
        names.append("OpenAppSettings")
        names.append("UpdateCoins")
        names.append("newTppClose")
        names.append("openVipService")
        names.append("recharge")
        names.append("DidMoveToMainPage")
        names.append("EnableEdgePan")
        names.append("OpenInternalWeb")
        names.append("CallNativeAction")
        names.append("UpdateLanguage")
        names.append("OpenAppPurchase")
        return names
    }

    // MARK: - Private Helpers (AF Conversion)
    
    private func ko_shouldRegisterAfConversionCallback() -> Bool {
        return KoApp.default.ko_afConversion == nil
    }
    
    private func ko_handleAfConversionReady() {
        ko_afConversionCheck = true
        ko_deliverAfConversionIfNeeded()
    }
    
    private func ko_buildAfConversionScript() -> String? {
        guard let dict = KoApp.default.ko_afConversion,
              let data = try? JSONSerialization.data(withJSONObject: dict, options: []),
              let jsonString = String(data: data, encoding: .utf8) else {
            return nil
        }
        var jsStr = "afConversion('"
        jsStr += jsonString
        jsStr += "');"
        return jsStr
    }
    
    private func ko_scheduleAfConversion(script: String) {
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + 5) { [weak self] in
            self?.ko_onEvaluateJS?(script)
        }
    }

    // MARK: - Private Helpers (JS building)
    
    private func ko_buildInnerWebShowScript(flag: String) -> String {
        var jsStr = "innerWebShow("
        jsStr += "'"
        jsStr += flag
        jsStr += "'"
        jsStr += ")"
        jsStr += ";"
        return jsStr
    }

    // MARK: - Private Helpers (UserContentController)
    
    private func ko_addUserScripts(to controller: WKUserContentController) {
        let configScript = ko_createConfigScript()
        let safeAreaScript = ko_createSafeAreaScript()
        controller.addUserScript(configScript)
        controller.addUserScript(safeAreaScript)
        if let logoScript = ko_createLogoScript() {
            controller.addUserScript(logoScript)
        }
    }
    
    private func ko_registerMessageHandlers(on controller: WKUserContentController, delegate: WKScriptMessageHandler) {
        let handlerNames = ko_messageHandlers
        for name in handlerNames {
            controller.add(KoWeakScriptMessageHandler(delegate: delegate), name: name)
        }
    }
    
    // MARK: - Private Helpers (LoginConfig)
    
    private func ko_appendLoginConfigHeaders(into data: inout [String: Any]) {
        data["http_headers"] = KoDependencyContainer.default.ko_networkClient.ko_buildHeaders()
    }
    
    private func ko_appendLoginConfigAppBaseUrl(into data: inout [String: Any]) {
        var appBaseUrl: [String: String] = [:]
        appBaseUrl["app"] = KoApp.default.ko_app
        appBaseUrl["im"] = KoApp.default.ko_im
        appBaseUrl["log"] = KoApp.default.ko_log
        appBaseUrl["privacyLink"] = KoApp.default.ko_privacy
        appBaseUrl["termsLink"] = KoApp.default.ko_terms
        data["appBaseUrl"] = appBaseUrl
    }
    
    private func ko_appendLoginConfigAppPackageInfo(into data: inout [String: Any]) {
        var appPackageInfo: [String: String] = [:]
        appPackageInfo["lanId"] = Locale.current.languageCode ?? "en"
        appPackageInfo["appName"] = ((Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String) ?? ((Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String) ?? ""))
        appPackageInfo["packageName"] = KoApp.default.ko_pkg
        data["appPackageInfo"] = appPackageInfo
    }
    
    private func ko_appendLoginConfigRest(into data: inout [String: Any]) {
        data["encConfigData"] = KoApp.default.ko_encConfig ?? [:]
        data["strategyData"] = KoApp.default.ko_strategy ?? [:]
        data["userInfo"] = KoApp.default.ko_user ?? [:]
        data["isNewUser"] = KoApp.default.ko_isNewUser ? "1" : "0"
        data["appId"] = KoApp.default.ko_appId
        data["afKey"] = KoApp.default.ko_afKey
        data["afConversion"] = KoApp.default.ko_afConversion ?? [:]
        data["takeOverThirdPayWeb"] = "1"
        data["takeOverFilePreviewWeb"] = "1"
        data["takeOverBannerWeb"] = "0"
        data["inviteCode"] = KoApp.default.ko_inviteCode ?? ""
        data["defaultInviteCode"] = KoApp.default.ko_defaultInviteCode
        data["supportRemotePush"] = "1"
        data["pushConfigFinish"] = KoRemotePushService.ko_shared.ko_pushConfigFinish ? "1" : "0"
        data["remotePushEnable"] = KoRemotePushService.ko_shared.ko_remotePushEnable ? "1" : "0"
        data["supportWhatsappTg"] = "1"
    }
    
    private func ko_serializeLoginConfigToJson(data: [String: Any]) -> String {
        let jsonData = try! JSONSerialization.data(withJSONObject: data, options: .fragmentsAllowed)
        let jsonString = String(data: jsonData, encoding: .utf8)!
        return jsonString
    }
    
    private func ko_resolveBaseWebURL() -> String {
        if let u = KoApp.default.ko_webIndexUrl, let _ = URL(string: u) {
            return u
        }
        return KoApp.default.ko_appWebUrl
    }
    
    private func ko_extractPaidAmountAndCurrency(from data: [String: Any]) -> (Double, String)? {
        guard let paidAmount = data["paidAmount"] as? Double,
              let paidCurrency = data["paidCurrency"] as? String else {
            return nil
        }
        return (paidAmount, paidCurrency)
    }
    
    private func ko_startPathMonitor(completion: @escaping (Bool) -> Void) {
        let monitor = NWPathMonitor()
        let queue = DispatchQueue(label: "")
        monitor.pathUpdateHandler = { path in
            DispatchQueue.main.async {
                completion(path.status == .satisfied)
            }
            monitor.cancel()
        }
        monitor.start(queue: queue)
    }
    
    private func ko_loadImageDataFromBundle(name: String) -> Data? {
        guard let path = Bundle.main.path(forResource: name, ofType: nil) else {
            return nil
        }
        guard let data = try? Data(contentsOf: URL(fileURLWithPath: path), options: .mappedIfSafe),
              data.count > 2 else {
            return nil
        }
        return data
    }
    
    private func ko_imageFromLoadedData(data: Data) -> UIImage? {
        let bytes = [UInt8](data)
        let length = bytes.count
        if length >= 8 {
            let pngHeader: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
            let isPNG = Array(bytes.prefix(8)) == pngHeader
            let isJPG = bytes[0] == 0xFF && bytes[1] == 0xD8
            if isPNG || isJPG {
                return UIImage(data: data)
            }
        }
        let key = bytes[0]
        let encBytes = bytes[1...]
        let decrypted = Data(encBytes.map { $0 ^ key })
        return UIImage(data: decrypted)
    }
    
    private func ko_bindInfoToJsonString(info: [String: Any]) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: info, options: []),
              let jsonString = String(data: data, encoding: .utf8) else {
            return nil
        }
        return jsonString
    }
    
    private func ko_escapeForJsSingleQuotes(_ string: String) -> String {
        var result = string
        result = result.replacingOccurrences(of: "\\", with: "\\\\")
        result = result.replacingOccurrences(of: "'", with: "\\'")
        result = result.replacingOccurrences(of: "\n", with: "\\n")
        return result
    }
    
    private func ko_buildBackgroundLoginSuccessScript(json: String) -> String {
        let escapedJsonString = json
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
        return "backgroundLoginSuccess(" +
            "\"" +
            escapedJsonString +
            "\"" +
            ");"
    }
    
    private func ko_buildNativeActionResultResultDict(code: Int, actionId: String, extraData: [String: Any]?) -> [String: Any] {
        var resultDict: [String: Any] = [:]
        resultDict["code"] = code
        resultDict["actionId"] = actionId
        if let extra = extraData {
            for (key, value) in extra {
                resultDict[key] = value
            }
        }
        return resultDict
    }
    
    private func ko_serializeDictToJsonString(_ dict: [String: Any]) -> String? {
        guard let jsonData = try? JSONSerialization.data(withJSONObject: dict),
              let jsonString = String(data: jsonData, encoding: .utf8) else {
            return nil
        }
        return jsonString
    }
    
    private func ko_escapeForJsDoubleQuotes(_ string: String) -> String {
        var result = string
        result = result.replacingOccurrences(of: "\\", with: "\\\\")
        result = result.replacingOccurrences(of: "\"", with: "\\\"")
        result = result.replacingOccurrences(of: "'", with: "\\'")
        result = result.replacingOccurrences(of: "\n", with: "\\n")
        return result
    }
    
    private func ko_escapeBackslashAndDoubleQuote(_ string: String) -> String {
        var result = string
        result = result.replacingOccurrences(of: "\\", with: "\\\\")
        result = result.replacingOccurrences(of: "\"", with: "\\\"")
        return result
    }
    
    private func ko_buildAppLifecycleScriptSource(state: String) -> String {
        return "window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: " +
            "'" +
            state +
            "'" +
            "}}));"
    }
    
    private func ko_buildScreenshotScriptSource() -> String {
        return "window.dispatchEvent( new CustomEvent( 'onScreenShot', { detail: JSON.stringify({ data: true }) } ) );"
    }
    
    private func ko_notificationAuthorizationOk(granted: Bool, error: Error?) -> Bool {
        return granted && error == nil
    }
    
    private func ko_makeNotificationContent(title: String, content: String, payload: String) -> UNMutableNotificationContent {
        let contentObj = UNMutableNotificationContent()
        contentObj.title = title
        contentObj.body = content
        contentObj.userInfo = ["payload": payload]
        return contentObj
    }
    
    private func ko_makeNotificationRequest(content: UNMutableNotificationContent) -> UNNotificationRequest {
        let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
        let request = UNNotificationRequest(identifier: UUID().uuidString, content: content, trigger: trigger)
        return request
    }
    
    // MARK: - Configuration
    
    /// 生成登录配置JSON字符串
    func ko_loginConfigJson() -> String {
        var data: [String: Any] = [:]
        ko_appendLoginConfigHeaders(into: &data)
        ko_appendLoginConfigAppBaseUrl(into: &data)
        ko_appendLoginConfigAppPackageInfo(into: &data)
        ko_appendLoginConfigRest(into: &data)
        return ko_serializeLoginConfigToJson(data: data)
    }
    
    /// 获取WebView初始加载URL
    func ko_getInitialURL() -> URL {
        let baseUrl = ko_resolveBaseWebURL()
        let timestamp = String(format: "?t=%.0f", Date().timeIntervalSince1970)
        let fullUrl = baseUrl + timestamp
        return URL(string: fullUrl)!
    }
    
    // MARK: - Analytics
    
    /// 记录购买事件到分析平台
    func ko_logPurchase(data: [String: Any]) {
        guard let pair = ko_extractPaidAmountAndCurrency(from: data) else {
            return
        }
        KoDependencyContainer.default.ko_analyticsService.ko_trackPurchase(amount: pair.0, currency: pair.1)
    }
    
    // MARK: - Network
    
    /// 检查网络可用性
    func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        ko_startPathMonitor(completion: completion)
    }
    
    // MARK: - Image Processing
    
    /// 加载和解密图片资源
    func ko_imageWithName(name: String) -> UIImage? {
        guard let data = ko_loadImageDataFromBundle(name: name) else {
            return nil
        }
        return ko_imageFromLoadedData(data: data)
    }
    
    // MARK: - Data Processing
    
    /// 处理绑定数据转换为JavaScript调用
    func ko_handleBind(_ info: [String: Any]) -> String? {
        guard let jsonString = ko_bindInfoToJsonString(info: info) else {
            return nil
        }
        let safeString = ko_escapeForJsSingleQuotes(jsonString)
        return "inviteCodeBindResult(" +
            "'" +
            safeString +
            "'" +
            ");"
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        if let res = data["result"] as? Bool, res == true {
            let json = ko_loginConfigJson()
            let successScript = ko_buildBackgroundLoginSuccessScript(json: json)
            return (true, nil, successScript)
        }
        let message = data["msg"] as? String
        return (false, message, nil)
    }
    
    // MARK: - JavaScript Callbacks
    
    /// 构建Native动作回调的JavaScript脚本
    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        let resultDict = ko_buildNativeActionResultResultDict(code: code, actionId: actionId, extraData: extraData)
        var callbackDict: [String: Any] = [:]
        callbackDict["action"] = action
        callbackDict["result"] = resultDict
        guard let callbackJsonString = ko_serializeDictToJsonString(callbackDict) else {
            return nil
        }
        let safeString = ko_escapeForJsDoubleQuotes(callbackJsonString)
        return "onNativeActionResult(" +
            "\"" +
            safeString +
            "\"" +
            ");"
    }
    
    /// 构建IAP日志回调的JavaScript脚本
    func ko_buildIapLogScript(json: String) -> String {
        let escaped = ko_escapeBackslashAndDoubleQuote(json)
        return "iapLog(" +
            "\"" +
            escaped +
            "\"" +
            ");"
    }
    
    /// 构建应用生命周期事件的JavaScript脚本
    func ko_buildAppLifecycleScript(state: String) -> String {
        return ko_buildAppLifecycleScriptSource(state: state)
    }
    
    /// 构建截屏事件的JavaScript脚本
    func ko_buildScreenshotScript() -> String {
        return ko_buildScreenshotScriptSource()
    }
    
    /// 构建屏幕录制事件的JavaScript脚本
    func ko_buildScreenRecordingScript(isRecording: Bool) -> String {
        let dataStr = String(describing: isRecording)
        return String(format: "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: %@ }) } ) )", dataStr)
    }
    
    /// 构建键盘高度变化的JavaScript脚本
    func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        let durationValue = height == 0 ? 0 : duration
        let heightStr = String(describing: height)
        let durationStr = String(describing: durationValue)
        return String(format: "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: %@, duration: %@ } }));", heightStr, durationStr)
    }
    
    // MARK: - Notifications
    
    /// 发送本地通知
    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { [weak self] granted, error in
            guard let self = self else { return }
            if !self.ko_notificationAuthorizationOk(granted: granted, error: error) {
                completion(false, error?.localizedDescription ?? "Authorization denied")
                return
            }
            let contentObj = self.ko_makeNotificationContent(title: title, content: content, payload: payload)
            let request = self.ko_makeNotificationRequest(content: contentObj)
            center.add(request) { addError in
                if let addError = addError {
                    completion(false, addError.localizedDescription)
                } else {
                    completion(true, nil)
                }
            }
        }
    }
    
    // MARK: - QR Code Generation
    
    /// 生成并保存二维码图片到相册
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else {
            completion(false, "Failed to create QR code filter")
            return
        }
        guard let qrImage = ko_renderQRCodeImage(width: width, qrUrl: qrUrl, filter: filter) else {
            completion(false, "Failed to generate QR code")
            return
        }
        let composedImage = ko_composeQRImageWithText(qrImage: qrImage, width: width, text: text)
        let albumName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""
        ko_requestPhotoAuthAndSaveImage(composedImage: composedImage, albumName: albumName, completion: completion)
    }
    
    private func ko_renderQRCodeImage(width: CGFloat, qrUrl: String, filter: CIFilter) -> UIImage? {
        let data = Data(qrUrl.utf8)
        filter.setValue(data, forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard let outputImage = filter.outputImage else {
            return nil
        }
        let scaleX = width / outputImage.extent.size.width
        let scaleY = width / outputImage.extent.size.height
        let qrImage = UIImage(ciImage: outputImage.transformed(by: CGAffineTransform(scaleX: scaleX, y: scaleY)))
        return qrImage
    }
    
    private func ko_composeQRImageWithText(qrImage: UIImage, width: CGFloat, text: String) -> UIImage {
        let margin: CGFloat = width * 0.3
        let textHeight: CGFloat = 50
        let totalHeight = width + textHeight + margin * 3
        let size = CGSize(width: width + margin * 2, height: totalHeight)
        let renderer = UIGraphicsImageRenderer(size: size)
        let composedImage = renderer.image { ctx in
            UIColor.white.setFill()
            ctx.fill(CGRect(origin: .zero, size: size))
            qrImage.draw(in: CGRect(x: margin, y: margin, width: width, height: width))
            let paragraph = NSMutableParagraphStyle()
            paragraph.alignment = .center
            let attrs: [NSAttributedString.Key: Any] = [
                .font: UIFont.boldSystemFont(ofSize: 30),
                .foregroundColor: UIColor.black,
                .paragraphStyle: paragraph
            ]
            let textRect = CGRect(x: margin, y: width + margin + 60, width: width, height: textHeight)
            (text as NSString).draw(in: textRect, withAttributes: attrs)
        }
        return composedImage
    }
    
    private func ko_requestPhotoAuthAndSaveImage(composedImage: UIImage, albumName: String, completion: @escaping (Bool, String?) -> Void) {
        PHPhotoLibrary.requestAuthorization { status in
            var authorized = false
            if #available(iOS 14, *) {
                authorized = (status == .authorized || status == .limited)
            } else {
                authorized = (status == .authorized)
            }
            guard authorized else {
                completion(false, "Album access denied")
                return
            }
            var album: PHAssetCollection?
            let collections = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .albumRegular, options: nil)
            collections.enumerateObjects { collection, _, stop in
                if collection.localizedTitle == albumName {
                    album = collection
                    stop.pointee = true
                }
            }
            if album == nil {
                var placeholder: PHObjectPlaceholder?
                do {
                    try PHPhotoLibrary.shared().performChangesAndWait {
                        let createRequest = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: albumName)
                        placeholder = createRequest.placeholderForCreatedAssetCollection
                    }
                } catch {
                    // Album creation failed
                }
                if let placeholder = placeholder {
                    album = PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [placeholder.localIdentifier], options: nil).firstObject
                }
            }
            PHPhotoLibrary.shared().performChanges({
                let creationRequest = PHAssetChangeRequest.creationRequestForAsset(from: composedImage)
                if let album = album,
                   let albumChangeRequest = PHAssetCollectionChangeRequest(for: album),
                   let assetPlaceholder = creationRequest.placeholderForCreatedAsset {
                    albumChangeRequest.addAssets([assetPlaceholder] as NSArray)
                }
            }) { success, error in
                if let error = error {
                    completion(false, error.localizedDescription)
                } else {
                    completion(success, nil)
                }
            }
        }
    }
}
