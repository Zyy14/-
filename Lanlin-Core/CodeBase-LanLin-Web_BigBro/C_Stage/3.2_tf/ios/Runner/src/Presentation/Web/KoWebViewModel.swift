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
        KoApp.default.ko_onSimpleWebShow = { [weak self] show in
            let script = self?.ko_innerWebShowScript(show: show) ?? ""
            self?.ko_onEvaluateJS?(script)
        }
    }
    
    /// 根据 show 生成 innerWebShow(...) 的 JS 脚本
    private func ko_innerWebShowScript(show: Bool) -> String {
        var jsStr = "innerWebShow("
        jsStr += "'"
        jsStr += show ? "1" : "0"
        jsStr += "'"
        jsStr += ")"
        jsStr += ";"
        return jsStr
    }
    
    // MARK: - AppsFlyer Conversion
    
    /// 准备AppsFlyer转化数据的回调处理
    func ko_prepareConversion() {
        let block: () -> Void = { [weak self] in
            guard let self = self else { return }
            self.ko_afConversionCheck = true
            self.ko_deliverAfConversionIfNeeded()
        }
        if KoApp.default.ko_afConversion == nil {
            KoApp.default.ko_onAfConversion = block
        }
    }
    
    /// 从当前 AF 转化字典序列化出 JSON 字符串，失败返回 nil
    private func ko_afConversionJsonString() -> String? {
        let dict = KoApp.default.ko_afConversion
        guard let d = dict,
              let data = try? JSONSerialization.data(withJSONObject: d, options: []),
              let s = String(data: data, encoding: .utf8) else { return nil }
        return s
    }
    
    /// 延迟 5 秒后在主线程执行 afConversion(json) 脚本
    private func ko_scheduleAfConversionScript(_ jsonString: String) {
        var jsStr = "afConversion('"
        jsStr += jsonString
        jsStr += "');"
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + 5) { [weak self] in
            self?.ko_onEvaluateJS?(jsStr)
        }
    }
    
    /// 在适当时机向WebView传递AF转化数据
    func ko_deliverAfConversionIfNeeded() {
        if !ko_afConversionCheck || !ko_didFinishLoad { return }
        ko_afConversionCheck = false
        KoApp.default.ko_onAfConversion = nil
        guard let jsonString = ko_afConversionJsonString() else { return }
        ko_scheduleAfConversionScript(jsonString)
    }
    
    // MARK: - WebView Configuration
    
    /// 向用户内容控制器注入配置、安全区、Logo 等脚本
    private func ko_injectScripts(into controller: WKUserContentController) {
        let configScript = ko_createConfigScript()
        controller.addUserScript(configScript)
        let safeAreaScript = ko_createSafeAreaScript()
        controller.addUserScript(safeAreaScript)
        if let logoScript = ko_createLogoScript() {
            controller.addUserScript(logoScript)
        }
    }
    
    /// 注册脚本消息处理器名称到控制器
    private func ko_registerMessageHandlers(on controller: WKUserContentController, delegate: WKScriptMessageHandler) {
        let names = ko_messageHandlers
        for name in names {
            controller.add(KoWeakScriptMessageHandler(delegate: delegate), name: name)
        }
    }
    
    /// 创建并配置WebView的用户内容控制器
    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        let userContentController = WKUserContentController()
        ko_injectScripts(into: userContentController)
        ko_registerMessageHandlers(on: userContentController, delegate: delegate)
        return userContentController
    }
    
    /// 创建应用配置脚本注入到WebView
    private func ko_createConfigScript() -> WKUserScript {
        let jsonString = ko_loginConfigJson()
        let script = String(format: "window.appConfigOptions = %@;", jsonString)
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    /// 生成安全区脚本源码字符串
    private func ko_buildSafeAreaSource() -> String {
        let insets = UIApplication.shared.windows.first?.safeAreaInsets
        var parts: [String] = []
        parts.append("window.safeAreaInsets = { ")
        parts.append(String(format: "top: %@, ", String(format: "%.0f", insets?.top ?? 0)))
        parts.append(String(format: "bottom: %@, ", String(format: "%.0f", insets?.bottom ?? 0)))
        parts.append(String(format: "left: %@, ", String(format: "%.0f", insets?.left ?? 0)))
        parts.append(String(format: "right: %@ ", String(format: "%.0f", insets?.right ?? 0)))
        parts.append("};")
        var source = ""
        for p in parts {
            source += p
        }
        return source
    }
    
    /// 创建安全区域脚本注入到WebView
    private func ko_createSafeAreaScript() -> WKUserScript {
        let source = ko_buildSafeAreaSource()
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    /// 创建Logo脚本注入到WebView
    private func ko_createLogoScript() -> WKUserScript? {
        guard let image = UIImage(named: KoApp.default.ko_roundLogoName),
              let imageData = image.jpegData(compressionQuality: 0.2) else {
            return nil
        }
        let prefix = "data:image/jpeg;base64,"
        let base64String = prefix + imageData.base64EncodedString()
        let script = "window.appIconBase64 = " +
            "'" +
            base64String +
            "'" +
            ";"
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    private var ko_messageHandlers: [String] {
        var names: [String: String] = [:]
        names["Logout"] = "1"
        names["OpenAppBrowser"] = "2"
        names["OpenLink"] = "3"
        names["LogPurchase"] = "4"
        names["OpenAppStoreReview"] = "5"
        names["OpenAppSettings"] = "6"
        names["UpdateCoins"] = "7"
        names["newTppClose"] = "8"
        names["openVipService"] = "9"
        names["recharge"] = "10"
        names["DidMoveToMainPage"] = "11"
        names["EnableEdgePan"] = "12"
        names["OpenInternalWeb"] = "13"
        names["CallNativeAction"] = "14"
        names["UpdateLanguage"] = "15"
        names["OpenAppPurchase"] = "16"
        var keys: [String] = []
        for key in names.keys {
            keys.append(key)
        }
        return keys
    }
    
    // MARK: - Configuration
    
    /// 生成登录配置的字典数据
    private func ko_buildLoginConfigData() -> [String: Any] {
        var data: [String: Any] = [:]
        data["http_headers"] = KoDependencyContainer.default.ko_networkClient.ko_buildHeaders()
        var appBaseUrl: [String: String] = [:]
        appBaseUrl["app"] = KoApp.default.ko_app
        appBaseUrl["im"] = KoApp.default.ko_im
        appBaseUrl["log"] = KoApp.default.ko_log
        appBaseUrl["privacyLink"] = KoApp.default.ko_privacy
        appBaseUrl["termsLink"] = KoApp.default.ko_terms
        data["appBaseUrl"] = appBaseUrl
        var appPackageInfo: [String: String] = [:]
        appPackageInfo["lanId"] = Locale.current.languageCode ?? "en"
        appPackageInfo["appName"] = ((Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String) ?? ((Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String) ?? ""))
        appPackageInfo["packageName"] = KoApp.default.ko_pkg
        data["appPackageInfo"] = appPackageInfo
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
        data["isTF"] = "1"
        data["supportRemotePush"] = "1"
        data["pushConfigFinish"] = KoRemotePushService.ko_shared.ko_pushConfigFinish ? "1" : "0"
        data["remotePushEnable"] = KoRemotePushService.ko_shared.ko_remotePushEnable ? "1" : "0"
        data["supportWhatsappTg"] = "1"
        return data
    }
    
    /// 生成登录配置JSON字符串
    func ko_loginConfigJson() -> String {
        let data = ko_buildLoginConfigData()
        let jsonData = try! JSONSerialization.data(withJSONObject: data, options: .fragmentsAllowed)
        let jsonString = String(data: jsonData, encoding: .utf8)!
        return jsonString
    }
    
    /// 解析出 Web 基础 URL（优先 webIndexUrl 且可解析则用，否则 appWebUrl）
    private func ko_resolveWebBaseURL() -> String {
        let u = KoApp.default.ko_webIndexUrl
        if let s = u, URL(string: s) != nil { return s }
        return KoApp.default.ko_appWebUrl
    }
    
    /// 获取WebView初始加载URL
    func ko_getInitialURL() -> URL {
        let base = ko_resolveWebBaseURL()
        let suffix = String(format: "?t=%.0f", Date().timeIntervalSince1970)
        let full = base + suffix
        return URL(string: full)!
    }
    
    // MARK: - Analytics
    
    /// 记录购买事件到分析平台
    func ko_logPurchase(data: [String: Any]) {
        let pair: (Double, String)? = (data["paidAmount"] as? Double).flatMap { amount in
            (data["paidCurrency"] as? String).map { (amount, $0) }
        }
        guard let (amount, currency) = pair else { return }
        KoDependencyContainer.default.ko_analyticsService.ko_trackPurchase(amount: amount, currency: currency)
    }
    
    // MARK: - Network
    
    /// 检查网络可用性
    func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        let monitor = NWPathMonitor()
        let queue = DispatchQueue(label: "")
        monitor.pathUpdateHandler = { path in
            let satisfied = path.status == .satisfied
            DispatchQueue.main.async { completion(satisfied) }
            monitor.cancel()
        }
        monitor.start(queue: queue)
    }
    
    // MARK: - Image Processing
    
    /// 从原始 Data 检测 PNG/JPG 头并返回图片，否则返回 nil
    private func ko_imageFromUnencryptedData(_ data: Data) -> UIImage? {
        let bytes = [UInt8](data)
        if bytes.count < 8 { return nil }
        let pngHeader: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
        let prefix = Array(bytes.prefix(8))
        if prefix == pngHeader { return UIImage(data: data) }
        if bytes[0] == 0xFF && bytes[1] == 0xD8 { return UIImage(data: data) }
        return nil
    }
    
    /// 用首字节作 key 解密字节并生成图片
    private func ko_imageFromEncryptedBytes(_ bytes: [UInt8]) -> UIImage? {
        let key = bytes[0]
        let encBytes = bytes[1...]
        let decrypted = Data(encBytes.map { $0 ^ key })
        return UIImage(data: decrypted)
    }
    
    /// 加载和解密图片资源
    func ko_imageWithName(name: String) -> UIImage? {
        guard let path = Bundle.main.path(forResource: name, ofType: nil),
              let data = try? Data(contentsOf: URL(fileURLWithPath: path), options: .mappedIfSafe),
              data.count > 2 else {
            return nil
        }
        let bytes = [UInt8](data)
        if let img = ko_imageFromUnencryptedData(data) { return img }
        return ko_imageFromEncryptedBytes(bytes)
    }
    
    // MARK: - Data Processing
    
    /// 对字符串做 JS 单引号转义（反斜杠、单引号、换行）
    private func ko_escapeForJsSingleQuote(_ s: String) -> String {
        var out = s
        out = out.replacingOccurrences(of: "\\", with: "\\\\")
        out = out.replacingOccurrences(of: "'", with: "\\'")
        out = out.replacingOccurrences(of: "\n", with: "\\n")
        return out
    }
    
    /// 对字符串做 JS 双引号转义（反斜杠、双引号）
    private func ko_escapeForJsDoubleQuote(_ s: String) -> String {
        var out = s
        out = out.replacingOccurrences(of: "\\", with: "\\\\")
        out = out.replacingOccurrences(of: "\"", with: "\\\"")
        return out
    }
    
    /// 处理绑定数据转换为JavaScript调用
    func ko_handleBind(_ info: [String: Any]) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: info, options: []),
              let jsonString = String(data: data, encoding: .utf8) else {
            return nil
        }
        let safeString = ko_escapeForJsSingleQuote(jsonString)
        return "inviteCodeBindResult(" +
            "'" +
            safeString +
            "'" +
            ");"
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        let res = data["result"] as? Bool
        if res == true {
            let json = ko_loginConfigJson()
            let escaped = ko_escapeForJsDoubleQuote(json)
            let dq = "\""
            let successScript = "backgroundLoginSuccess(" + dq + escaped + dq + ");"
            return (true, nil, successScript)
        }
        let message = data["msg"] as? String
        return (false, message, nil)
    }
    
    // MARK: - JavaScript Callbacks
    
    /// 构建Native动作回调的JavaScript脚本
    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        var resultDict: [String: Any] = [:]
        resultDict["code"] = code
        resultDict["actionId"] = actionId
        if let extra = extraData {
            for (k, v) in extra { resultDict[k] = v }
        }
        var callbackDict: [String: Any] = [:]
        callbackDict["action"] = action
        callbackDict["result"] = resultDict
        guard let jsonData = try? JSONSerialization.data(withJSONObject: callbackDict),
              let jsonString = String(data: jsonData, encoding: .utf8) else {
            return nil
        }
        let safe = ko_escapeForJsDoubleQuote(jsonString)
        let s2 = safe.replacingOccurrences(of: "'", with: "\\'")
        let s3 = s2.replacingOccurrences(of: "\n", with: "\\n")
        let dq = "\""
        return "onNativeActionResult(" + dq + s3 + dq + ");"
    }
    
    /// 构建IAP日志回调的JavaScript脚本
    func ko_buildIapLogScript(json: String) -> String {
        let escapedJsonString = ko_escapeForJsDoubleQuote(json)
        let dq = "\""
        return "iapLog(" +
            dq +
            escapedJsonString +
            dq +
            ");"
    }
    
    /// 构建应用生命周期事件的JavaScript脚本
    func ko_buildAppLifecycleScript(state: String) -> String {
        return "window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: " +
            "'" +
            state +
            "'" +
            "}}));"
    }
    
    /// 构建截屏事件的JavaScript脚本
    func ko_buildScreenshotScript() -> String {
        return "window.dispatchEvent( new CustomEvent( 'onScreenShot', { detail: JSON.stringify({ data: true }) } ) );"
    }
    
    /// 构建屏幕录制事件的JavaScript脚本
    func ko_buildScreenRecordingScript(isRecording: Bool) -> String {
        let dataStr = String(describing: isRecording)
        return String(format: "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: %@ }) } ) )", dataStr)
    }
    
    /// 构建键盘高度变化的JavaScript脚本
    func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        let hStr = String(describing: height)
        let dVal = height == 0 ? 0 : duration
        let dStr = String(describing: dVal)
        return String(format: "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: %@, duration: %@ } }));", hStr, dStr)
    }
    
    // MARK: - Notifications
    
    /// 创建并添加本地通知请求（需已授权），payload 含 title、content、payload 字符串
    private func ko_addLocalNotificationRequest(payload: [String: Any], completion: @escaping (Bool, String?) -> Void) {
        guard let title = payload["title"] as? String,
              let content = payload["content"] as? String,
              let payloadStr = payload["payload"] as? String else { return }
        let center = UNUserNotificationCenter.current()
        let contentObj = UNMutableNotificationContent()
        contentObj.title = title
        contentObj.body = content
        var userInfo: [String: String] = [:]
        userInfo["payload"] = payloadStr
        contentObj.userInfo = userInfo
        let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
        let request = UNNotificationRequest(identifier: UUID().uuidString, content: contentObj, trigger: trigger)
        center.add(request) { err in
            if let e = err {
                completion(false, e.localizedDescription)
            } else {
                completion(true, nil)
            }
        }
    }
    
    /// 发送本地通知
    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { [weak self] granted, error in
            if !granted || error != nil {
                completion(false, error?.localizedDescription ?? "Authorization denied")
                return
            }
            guard let self = self else { return }
            var p: [String: Any] = [:]
            p["title"] = title
            p["content"] = content
            p["payload"] = payload
            self.ko_addLocalNotificationRequest(payload: p, completion: completion)
        }
    }
    
    // MARK: - QR Code Generation
    
    /// 从已配置的 CIFilter 和参数渲染二维码合成图，params 含 width(CGFloat)、text(String)
    private func ko_renderQRComposedImage(filter: CIFilter, params: [String: Any]) -> (UIImage?, String?) {
        guard let width = params["width"] as? CGFloat,
              let text = params["text"] as? String else {
            return (nil, "Failed to create QR code filter")
        }
        guard let outputImage = filter.outputImage else {
            return (nil, "Failed to generate QR code")
        }
        let scaleX = width / outputImage.extent.size.width
        let scaleY = width / outputImage.extent.size.height
        let qrImage = UIImage(ciImage: outputImage.transformed(by: CGAffineTransform(scaleX: scaleX, y: scaleY)))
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
            var attrs: [NSAttributedString.Key: Any] = [:]
            attrs[.font] = UIFont.boldSystemFont(ofSize: 30)
            attrs[.foregroundColor] = UIColor.black
            attrs[.paragraphStyle] = paragraph
            let textRect = CGRect(x: margin, y: width + margin + 60, width: width, height: textHeight)
            (text as NSString).draw(in: textRect, withAttributes: attrs)
        }
        return (composedImage, nil)
    }
    
    /// 生成并保存二维码图片到相册
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else {
            completion(false, "Failed to create QR code filter")
            return
        }
        let data = Data(qrUrl.utf8)
        filter.setValue(data, forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        var p: [String: Any] = [:]
        p["width"] = width
        p["text"] = text
        let (composedImageOpt, errorMsg) = ko_renderQRComposedImage(filter: filter, params: p)
        guard let composedImage = composedImageOpt else {
            completion(false, errorMsg ?? "Failed to create QR code filter")
            return
        }
        let albumName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""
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
                }
                if let ph = placeholder {
                    album = PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [ph.localIdentifier], options: nil).firstObject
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
