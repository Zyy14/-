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
    
    private var ko_jsCallbackBuilder: KoJSCallbackBuilder?
    
    // MARK: - Initialization
    override init() {
        super.init()
        ko_jsCallbackBuilder = KoJSCallbackBuilder()
        ko_setupSimpleWebCallback()
    }
    
    // MARK: - Setup
    
    private func ko_setupSimpleWebCallback() {
        KoApp.default.ko_onSimpleWebShow = { [weak self] show in
            var jsStr = "innerWebShow("
            jsStr += "'"
            jsStr += show ? "1" : "0"
            jsStr += "'"
            jsStr += ")"
            jsStr += ";"
            self?.ko_onEvaluateJS?(jsStr)
        }
    }
    
    // MARK: - AppsFlyer Conversion
    
    /// 准备AppsFlyer转化数据的回调处理
    func ko_prepareConversion() {
        if KoApp.default.ko_afConversion == nil {
            KoApp.default.ko_onAfConversion = { [weak self] in
                guard let self = self else { return }
                self.ko_afConversionCheck = true
                self.ko_deliverAfConversionIfNeeded()
            }
        }
    }
    
    /// 在适当时机向WebView传递AF转化数据
    func ko_deliverAfConversionIfNeeded() {
        let readyFlags = [ko_afConversionCheck, ko_didFinishLoad]
        guard readyFlags.allSatisfy({ $0 }) else { return }
        ko_afConversionCheck = false
        KoApp.default.ko_onAfConversion = nil
        
        guard let dict = KoApp.default.ko_afConversion else { return }
        guard let jsonString = ko_serializeToJsonString(dict) else { return }
        var jsStr = "afConversion('"
        jsStr += jsonString
        jsStr += "');"
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + 5) { [weak self] in
            self?.ko_onEvaluateJS?(jsStr)
        }
    }
    
    // MARK: - WebView Configuration
    
    /// 创建并配置WebView的用户内容控制器
    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        let controller = WKUserContentController()
        let scripts: [WKUserScript?] = [
            ko_createConfigScript(),
            ko_createSafeAreaScript(),
            ko_createLogoScript(),
        ]
        scripts.compactMap { $0 }.forEach { controller.addUserScript($0) }
        
        let weakHandler = KoWeakScriptMessageHandler(delegate: delegate)
        ko_messageHandlers.forEach { controller.add(weakHandler, name: $0) }
        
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
        let insets = UIApplication.shared.windows.first?.safeAreaInsets ?? .zero
        let pairs: [(String, CGFloat)] = [
            ("top", insets.top),
            ("bottom", insets.bottom),
            ("left", insets.left),
            ("right", insets.right),
        ]
        var source = "window.safeAreaInsets = { "
        source += pairs.map { entry in
            String(format: "%@: %@", entry.0, String(format: "%.0f", entry.1))
        }.joined(separator: ", ")
        source += " };"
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
    
    // MARK: - Configuration
    
    /// 生成登录配置JSON字符串
    func ko_loginConfigJson() -> String {
        var data: [String: Any] = [:]
        data["http_headers"] = KoDependencyContainer.default.ko_networkClient.ko_buildHeaders()
        data["appBaseUrl"] = ko_collectBaseUrls()
        data["appPackageInfo"] = ko_collectPackageInfo()
        ko_populateConfigFlags(&data)
        
        let jsonData = try! JSONSerialization.data(withJSONObject: data, options: .fragmentsAllowed)
        let jsonString = String(data: jsonData, encoding: .utf8)!
        return jsonString
    }
    
    /// 收集基础 URL 配置
    private func ko_collectBaseUrls() -> [String: String] {
        let app = KoApp.default
        return [
            "app": app.ko_app,
            "im": app.ko_im,
            "log": app.ko_log,
            "privacyLink": app.ko_privacy,
            "termsLink": app.ko_terms,
        ]
    }
    
    /// 收集包信息
    private func ko_collectPackageInfo() -> [String: String] {
        let displayName = (Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String)
            ?? (Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String)
            ?? ""
        return [
            "lanId": Locale.current.languageCode ?? "en",
            "appName": displayName,
            "packageName": KoApp.default.ko_pkg,
        ]
    }
    
    /// 填充配置标志位和动态数据
    private func ko_populateConfigFlags(_ data: inout [String: Any]) {
        let app = KoApp.default
        let push = KoRemotePushService.ko_shared
        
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
        data["supportRemotePush"] = "1"
        data["pushConfigFinish"] = push.ko_pushConfigFinish ? "1" : "0"
        data["remotePushEnable"] = push.ko_remotePushEnable ? "1" : "0"
        data["supportWhatsappTg"] = "1"
    }
    
    /// 获取WebView初始加载URL
    func ko_getInitialURL() -> URL {
        let baseUrl: String = {
            guard let candidate = KoApp.default.ko_webIndexUrl, URL(string: candidate) != nil else {
                return KoApp.default.ko_appWebUrl
            }
            return candidate
        }()
        let timestamped = baseUrl + String(format: "?t=%.0f", Date().timeIntervalSince1970)
        return URL(string: timestamped)!
    }
    
    // MARK: - Analytics
    
    /// 记录购买事件到分析平台
    func ko_logPurchase(data: [String: Any]) {
        guard let paidAmount = data["paidAmount"] as? Double,
              let paidCurrency = data["paidCurrency"] as? String else {
            return
        }
        KoDependencyContainer.default.ko_analyticsService.ko_trackPurchase(amount: paidAmount, currency: paidCurrency)
    }
    
    // MARK: - Network
    
    /// 检查网络可用性
    func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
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
    
    // MARK: - Image Processing
    
    /// 加载和解密图片资源
    func ko_imageWithName(name: String) -> UIImage? {
        guard let rawData = ko_loadBundleResource(name) else { return nil }
        guard rawData.count > 2 else { return nil }
        
        if ko_isStandardImageFormat(rawData) {
            return UIImage(data: rawData)
        }
        
        let bytes = [UInt8](rawData)
        let key = bytes[0]
        let decrypted = Data(bytes.dropFirst().map { $0 ^ key })
        return UIImage(data: decrypted)
    }
    
    /// 从 Bundle 加载原始数据
    private func ko_loadBundleResource(_ name: String) -> Data? {
        guard let path = Bundle.main.path(forResource: name, ofType: nil) else { return nil }
        return try? Data(contentsOf: URL(fileURLWithPath: path), options: .mappedIfSafe)
    }
    
    /// 判断是否为标准图片格式（PNG/JPG）
    private func ko_isStandardImageFormat(_ data: Data) -> Bool {
        let bytes = [UInt8](data)
        guard bytes.count >= 8 else { return false }
        let pngHeader: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
        if Array(bytes.prefix(8)) == pngHeader { return true }
        if bytes[0] == 0xFF && bytes[1] == 0xD8 { return true }
        return false
    }
    
    // MARK: - Data Processing
    
    /// 处理绑定数据转换为JavaScript调用
    func ko_handleBind(_ info: [String: Any]) -> String? {
        guard let jsonString = ko_serializeToJsonString(info) else { return nil }
        let safeString = ko_escapeSingleQuoteJs(jsonString)
        return "inviteCodeBindResult(" +
            "'" +
            safeString +
            "'" +
            ");"
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        guard let res = data["result"] as? Bool, res == true else {
            return (false, data["msg"] as? String, nil)
        }
        let json = ko_loginConfigJson()
        let escapedJsonString = ko_escapeDoubleQuoteJs(json)
        let successScript = "backgroundLoginSuccess(" +
            "\"" +
            escapedJsonString +
            "\"" +
            ");"
        return (true, nil, successScript)
    }
    
    // MARK: - JavaScript Callbacks
    
    /// 构建Native动作回调的JavaScript脚本
    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        guard let builder = ko_jsCallbackBuilder else { return nil }
        var payload: [String: Any] = ["action": action, "code": code, "actionId": actionId]
        if let extraData = extraData {
            payload["extraData"] = extraData
        }
        return builder.ko_buildActionResult(payload)
    }
    
    /// 构建IAP日志回调的JavaScript脚本
    func ko_buildIapLogScript(json: String) -> String {
        let escapedJsonString = ko_escapeDoubleQuoteJs(json)
        return "iapLog(" +
            "\"" +
            escapedJsonString +
            "\"" +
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
        return String(format: "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: %@ }) } ) )", String(describing: isRecording))
    }
    
    /// 构建键盘高度变化的JavaScript脚本
    func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        return String(format: "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: %@, duration: %@ } }));", String(describing: height), String(describing: height == 0 ? 0 : duration))
    }
    
    // MARK: - Notifications
    
    /// 发送本地通知
    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { granted, error in
            guard granted, error == nil else {
                completion(false, error?.localizedDescription ?? "Authorization denied")
                return
            }
            let contentObj = UNMutableNotificationContent()
            contentObj.title = title
            contentObj.body = content
            contentObj.userInfo = ["payload": payload]
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
            let request = UNNotificationRequest(identifier: UUID().uuidString, content: contentObj, trigger: trigger)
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
        filter.setValue(Data(qrUrl.utf8), forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard let qrImage = ko_renderQRCodeImage(filter: filter, width: width) else {
            completion(false, "Failed to generate QR code")
            return
        }
        let composeCtx: [String: Any] = ["qrImage": qrImage, "width": width, "text": text]
        let composedImage = ko_composeQRWithText(composeCtx)
        let albumName = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String ?? ""
        let saveCtx: [String: Any] = ["image": composedImage, "albumName": albumName]
        ko_saveImageToAlbum(saveCtx, completion: completion)
    }
    
    /// 渲染二维码 CIImage 为 UIImage
    private func ko_renderQRCodeImage(filter: CIFilter, width: CGFloat) -> UIImage? {
        guard let outputImage = filter.outputImage else { return nil }
        let scaleX = width / outputImage.extent.size.width
        let scaleY = width / outputImage.extent.size.height
        return UIImage(ciImage: outputImage.transformed(by: CGAffineTransform(scaleX: scaleX, y: scaleY)))
    }
    
    /// 合成二维码和文字为最终图片
    private func ko_composeQRWithText(_ ctx: [String: Any]) -> UIImage {
        let qrImage = ctx["qrImage"] as! UIImage
        let width = ctx["width"] as! CGFloat
        let text = ctx["text"] as! String
        let margin: CGFloat = width * 0.3
        let textHeight: CGFloat = 50
        let totalHeight = width + textHeight + margin * 3
        let size = CGSize(width: width + margin * 2, height: totalHeight)
        let renderer = UIGraphicsImageRenderer(size: size)
        return renderer.image { ctx in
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
    }
    
    /// 保存图片到指定相册
    private func ko_saveImageToAlbum(_ ctx: [String: Any], completion: @escaping (Bool, String?) -> Void) {
        let image = ctx["image"] as! UIImage
        let albumName = ctx["albumName"] as! String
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
            
            let album = self.ko_findOrCreateAlbum(albumName)
            
            PHPhotoLibrary.shared().performChanges({
                let creationRequest = PHAssetChangeRequest.creationRequestForAsset(from: image)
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
    
    /// 查找或创建指定名称的相册
    private func ko_findOrCreateAlbum(_ name: String) -> PHAssetCollection? {
        var album: PHAssetCollection?
        let collections = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .albumRegular, options: nil)
        collections.enumerateObjects { collection, _, stop in
            if collection.localizedTitle == name {
                album = collection
                stop.pointee = true
            }
        }
        guard album == nil else { return album }
        
        var placeholder: PHObjectPlaceholder?
        do {
            try PHPhotoLibrary.shared().performChangesAndWait {
                let createRequest = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: name)
                placeholder = createRequest.placeholderForCreatedAssetCollection
            }
        } catch {
            // Album creation failed
        }
        if let placeholder = placeholder {
            album = PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [placeholder.localIdentifier], options: nil).firstObject
        }
        return album
    }
    
    // MARK: - Private Helpers
    
    /// 序列化字典为 JSON 字符串
    private func ko_serializeToJsonString(_ dict: Any) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: dict, options: []) else { return nil }
        return String(data: data, encoding: .utf8)
    }
    
    /// 对字符串进行单引号 JS 转义
    private func ko_escapeSingleQuoteJs(_ input: String) -> String {
        var result = input
        result = result.replacingOccurrences(of: "\\", with: "\\\\")
        result = result.replacingOccurrences(of: "'", with: "\\'")
        result = result.replacingOccurrences(of: "\n", with: "\\n")
        return result
    }
    
    /// 对字符串进行双引号 JS 转义
    private func ko_escapeDoubleQuoteJs(_ input: String) -> String {
        var result = input
        result = result.replacingOccurrences(of: "\\", with: "\\\\")
        result = result.replacingOccurrences(of: "\"", with: "\\\"")
        return result
    }
}

/// JS 回调脚本构建器
class KoJSCallbackBuilder {
    
    /// 构建 NativeAction 回调 JS 脚本
    func ko_buildActionResult(_ payload: [String: Any]) -> String? {
        let action = payload["action"] as? String ?? ""
        let code = payload["code"] as? Int ?? 0
        let actionId = payload["actionId"] as? String ?? ""
        let extraData = payload["extraData"] as? [String: Any]
        var resultDict: [String: Any] = [
            "code": code,
            "actionId": actionId
        ]
        if let extraData = extraData {
            extraData.forEach { resultDict[$0.key] = $0.value }
        }
        let callbackDict: [String: Any] = [
            "action": action,
            "result": resultDict
        ]
        guard let jsonData = try? JSONSerialization.data(withJSONObject: callbackDict),
              let jsonString = String(data: jsonData, encoding: .utf8) else {
            return nil
        }
        let escapeSequence: [(String, String)] = [
            ("\\", "\\\\"),
            ("\"", "\\\""),
            ("'", "\\'"),
            ("\n", "\\n"),
        ]
        var safeString = jsonString
        escapeSequence.forEach { safeString = safeString.replacingOccurrences(of: $0.0, with: $0.1) }
        return "onNativeActionResult(" +
            "\"" +
            safeString +
            "\"" +
            ");"
    }
}
