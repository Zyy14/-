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
    
    private var ko_conversionState: String?
    private var ko_scriptBuilders: [String: ([String: Any]) -> String] = [:]
    
    // MARK: - Initialization
    override init() {
        super.init()
        ko_setupSimpleWebCallback()
    }
    
    // MARK: - Setup
    
    /// 设置简单Web回调
    private func ko_setupSimpleWebCallback() {
        /* 原实现：
        KoApp.default.ko_onSimpleWebShow = { [weak self] show in
            var jsStr = "innerWebShow("
            jsStr += "'"
            jsStr += show ? "1" : "0"
            jsStr += "'"
            jsStr += ")"
            jsStr += ";"
            self?.ko_onEvaluateJS?(jsStr)
        }
        */
        
        let handler: (Bool) -> Void = { [weak self] state in
            guard let self = self else { return }
            let params = self.ko_buildJSParams(state)
            let script = self.ko_assembleJSCall(params)
            self.ko_onEvaluateJS?(script)
        }
        KoApp.default.ko_onSimpleWebShow = handler
    }
    
    /// 构建JS参数
    private func ko_buildJSParams(_ show: Bool) -> [String: String] {
        return ["function": "innerWebShow", "value": show ? "1" : "0"]
    }
    
    /// 组装JS调用语句
    private func ko_assembleJSCall(_ params: [String: String]) -> String {
        var components: [String] = []
        components.append(params["function"] ?? "")
        components.append("(")
        components.append("'")
        components.append(params["value"] ?? "")
        components.append("'")
        components.append(")")
        components.append(";")
        return components.joined()
    }
    
    // MARK: - AppsFlyer Conversion
    
    /// 准备AppsFlyer转化数据的回调处理
    func ko_prepareConversion() {
        /* 原实现：
        if KoApp.default.ko_afConversion == nil {
            KoApp.default.ko_onAfConversion = { [weak self] in
                guard let self = self else { return }
                self.ko_afConversionCheck = true
                self.ko_deliverAfConversionIfNeeded()
            }
        }
        */
        
        ko_conversionState = "pending"
        let needsSetup = ko_checkConversionSetupRequired()
        if needsSetup {
            ko_installConversionHandler()
        }
    }
    
    /// 检查是否需要设置转化处理器
    private func ko_checkConversionSetupRequired() -> Bool {
        return KoApp.default.ko_afConversion == nil
    }
    
    /// 安装转化处理器
    private func ko_installConversionHandler() {
        KoApp.default.ko_onAfConversion = { [weak self] in
            self?.ko_onConversionReady()
        }
    }
    
    /// 转化数据就绪回调
    private func ko_onConversionReady() {
        ko_conversionState = "ready"
        ko_afConversionCheck = true
        ko_deliverAfConversionIfNeeded()
    }
    
    /// 在适当时机向WebView传递AF转化数据
    func ko_deliverAfConversionIfNeeded() {
        /* 原实现：
        guard ko_afConversionCheck, ko_didFinishLoad else { return }
        ko_afConversionCheck = false
        KoApp.default.ko_onAfConversion = nil
        
        if let dict = KoApp.default.ko_afConversion,
           let data = try? JSONSerialization.data(withJSONObject: dict, options: []),
           let jsonString = String(data: data, encoding: .utf8) {
            var jsStr = "afConversion('"
            jsStr += jsonString
            jsStr += "');"
            DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + 5) { [weak self] in
                self?.ko_onEvaluateJS?(jsStr)
            }
        }
        */
        
        let canDeliver = ko_validateDeliveryConditions()
        guard canDeliver else { return }
        
        ko_resetConversionState()
        ko_processConversionData()
    }
    
    /// 验证传递条件
    private func ko_validateDeliveryConditions() -> Bool {
        let conditions = [ko_afConversionCheck, ko_didFinishLoad]
        return conditions.allSatisfy { $0 }
    }
    
    /// 重置转化状态
    private func ko_resetConversionState() {
        ko_afConversionCheck = false
        KoApp.default.ko_onAfConversion = nil
        ko_conversionState = nil
    }
    
    /// 处理转化数据
    private func ko_processConversionData() {
        guard let dict = KoApp.default.ko_afConversion else { return }
        
        let jsonOpt = ko_serializeToJSON(dict)
        if let json = jsonOpt {
            ko_scheduleJSExecution(json)
        }
    }
    
    /// 序列化为JSON字符串
    private func ko_serializeToJSON(_ obj: [String: Any]) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: obj, options: []) else {
            return nil
        }
        return String(data: data, encoding: .utf8)
    }
    
    /// 调度JS执行
    private func ko_scheduleJSExecution(_ json: String) {
        let delay: Double = 5.0
        let script = ko_wrapConversionScript(json)
        
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + delay) { [weak self] in
            self?.ko_onEvaluateJS?(script)
        }
    }
    
    /// 包装转化脚本
    private func ko_wrapConversionScript(_ json: String) -> String {
        var parts: [String] = []
        parts.append("afConversion('")
        parts.append(json)
        parts.append("');")
        return parts.joined()
    }
    
    // MARK: - WebView Configuration
    
    /// 创建并配置WebView的用户内容控制器
    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        /* 原实现：
        let userContentController = WKUserContentController()
        
        let configScript = ko_createConfigScript()
        userContentController.addUserScript(configScript)
        
        let safeAreaScript = ko_createSafeAreaScript()
        userContentController.addUserScript(safeAreaScript)
        
        if let logoScript = ko_createLogoScript() {
            userContentController.addUserScript(logoScript)
        }
        
        ko_messageHandlers.forEach {
            userContentController.add(KoWeakScriptMessageHandler(delegate: delegate), name: $0)
        }
        
        return userContentController
        */
        
        let controller = WKUserContentController()
        ko_injectScripts(controller)
        ko_registerHandlers(controller, delegate)
        return controller
    }
    
    /// 注入脚本
    private func ko_injectScripts(_ controller: WKUserContentController) {
        let scripts = ko_collectUserScripts()
        scripts.forEach { controller.addUserScript($0) }
    }
    
    /// 收集用户脚本
    private func ko_collectUserScripts() -> [WKUserScript] {
        var collection: [WKUserScript] = []
        
        collection.append(ko_createConfigScript())
        collection.append(ko_createSafeAreaScript())
        
        let logoOpt = ko_createLogoScript()
        if let logo = logoOpt {
            collection.append(logo)
        }
        
        return collection
    }
    
    /// 注册消息处理器
    private func ko_registerHandlers(_ controller: WKUserContentController, _ target: WKScriptMessageHandler) {
        let names = ko_messageHandlers
        names.forEach { name in
            let handler = KoWeakScriptMessageHandler(delegate: target)
            controller.add(handler, name: name)
        }
    }
    
    /// 创建应用配置脚本注入到WebView
    private func ko_createConfigScript() -> WKUserScript {
        /* 原实现：
        let jsonString = ko_loginConfigJson()
        let script = String(format: "window.appConfigOptions = %@;", jsonString)
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
        */
        
        let config = ko_loginConfigJson()
        let source = ko_formatConfigScript(config)
        return ko_buildUserScript(source)
    }
    
    /// 格式化配置脚本
    private func ko_formatConfigScript(_ json: String) -> String {
        return String(format: "window.appConfigOptions = %@;", json)
    }
    
    /// 构建用户脚本对象
    private func ko_buildUserScript(_ source: String) -> WKUserScript {
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    /// 创建安全区域脚本注入到WebView
    private func ko_createSafeAreaScript() -> WKUserScript {
        /* 原实现：
        let safeAreaInsets = UIApplication.shared.windows.first?.safeAreaInsets
        var source = "window.safeAreaInsets = { "
        source += String(format: "top: %@, ", String(format: "%.0f", safeAreaInsets?.top ?? 0))
        source += String(format: "bottom: %@, ", String(format: "%.0f", safeAreaInsets?.bottom ?? 0))
        source += String(format: "left: %@, ", String(format: "%.0f", safeAreaInsets?.left ?? 0))
        source += String(format: "right: %@ ", String(format: "%.0f", safeAreaInsets?.right ?? 0))
        source += "};"
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
        */
        
        let insets = ko_extractSafeAreaInsets()
        let data = ko_transformInsetsToDict(insets)
        let script = ko_composeSafeAreaScript(data)
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    /// 提取安全区域边距
    private func ko_extractSafeAreaInsets() -> UIEdgeInsets {
        return UIApplication.shared.windows.first?.safeAreaInsets ?? UIEdgeInsets.zero
    }
    
    /// 转换边距为字典
    private func ko_transformInsetsToDict(_ insets: UIEdgeInsets) -> [String: CGFloat] {
        var dict: [String: CGFloat] = [:]
        dict["top"] = insets.top
        dict["bottom"] = insets.bottom
        dict["left"] = insets.left
        dict["right"] = insets.right
        return dict
    }
    
    /// 组合安全区域脚本
    private func ko_composeSafeAreaScript(_ data: [String: CGFloat]) -> String {
        var lines: [String] = []
        lines.append("window.safeAreaInsets = { ")
        lines.append(String(format: "top: %@, ", String(format: "%.0f", data["top"] ?? 0)))
        lines.append(String(format: "bottom: %@, ", String(format: "%.0f", data["bottom"] ?? 0)))
        lines.append(String(format: "left: %@, ", String(format: "%.0f", data["left"] ?? 0)))
        lines.append(String(format: "right: %@ ", String(format: "%.0f", data["right"] ?? 0)))
        lines.append("};")
        return lines.joined()
    }
    
    /// 创建Logo脚本注入到WebView
    private func ko_createLogoScript() -> WKUserScript? {
        /* 原实现：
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
        */
        
        let imageOpt = ko_loadLogoImage()
        guard let img = imageOpt else { return nil }
        
        let dataOpt = ko_compressImage(img)
        guard let data = dataOpt else { return nil }
        
        let base64 = ko_encodeToBase64(data)
        let source = ko_wrapLogoScript(base64)
        
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    /// 加载Logo图片
    private func ko_loadLogoImage() -> UIImage? {
        return UIImage(named: KoApp.default.ko_roundLogoName)
    }
    
    /// 压缩图片
    private func ko_compressImage(_ image: UIImage) -> Data? {
        return image.jpegData(compressionQuality: 0.2)
    }
    
    /// 编码为Base64
    private func ko_encodeToBase64(_ data: Data) -> String {
        let prefix = "data:image/jpeg;base64,"
        return prefix + data.base64EncodedString()
    }
    
    /// 包装Logo脚本
    private func ko_wrapLogoScript(_ base64: String) -> String {
        var segments: [String] = []
        segments.append("window.appIconBase64 = ")
        segments.append("'")
        segments.append(base64)
        segments.append("'")
        segments.append(";")
        return segments.joined()
    }
    
    private var ko_messageHandlers: [String] {
        /* 原实现：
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
        */
        
        return ko_defineHandlerRegistry()
    }
    
    /// 定义处理器注册表
    private func ko_defineHandlerRegistry() -> [String] {
        let group1 = ["Logout", "OpenAppBrowser", "OpenLink", "LogPurchase"]
        let group2 = ["OpenAppStoreReview", "OpenAppSettings", "UpdateCoins", "newTppClose"]
        let group3 = ["openVipService", "recharge", "DidMoveToMainPage", "EnableEdgePan"]
        let group4 = ["OpenInternalWeb", "CallNativeAction", "UpdateLanguage", "OpenAppPurchase"]
        
        var registry: [String] = []
        registry.append(contentsOf: group1)
        registry.append(contentsOf: group2)
        registry.append(contentsOf: group3)
        registry.append(contentsOf: group4)
        
        return registry
    }
    
    // MARK: - Configuration
    
    /// 生成登录配置JSON字符串
    func ko_loginConfigJson() -> String {
        /* 原实现：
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
        
        let jsonData = try! JSONSerialization.data(withJSONObject: data, options: .fragmentsAllowed)
        let jsonString = String(data: jsonData, encoding: .utf8)!
        return jsonString
        */
        
        var config: [String: Any] = [:]
        ko_assembleNetworkConfig(&config)
        ko_assembleUrlConfig(&config)
        ko_assemblePackageConfig(&config)
        ko_assembleDataConfig(&config)
        ko_assembleFlagConfig(&config)
        
        return ko_convertToJSON(config)
    }
    
    /// 组装网络配置
    private func ko_assembleNetworkConfig(_ config: inout [String: Any]) {
        config["http_headers"] = KoDependencyContainer.default.ko_networkClient.ko_buildHeaders()
    }
    
    /// 组装URL配置
    private func ko_assembleUrlConfig(_ config: inout [String: Any]) {
        var urls: [String: String] = [:]
        let app = KoApp.default
        urls["app"] = app.ko_app
        urls["im"] = app.ko_im
        urls["log"] = app.ko_log
        urls["privacyLink"] = app.ko_privacy
        urls["termsLink"] = app.ko_terms
        config["appBaseUrl"] = urls
    }
    
    /// 组装包配置
    private func ko_assemblePackageConfig(_ config: inout [String: Any]) {
        var pkg: [String: String] = [:]
        pkg["lanId"] = Locale.current.languageCode ?? "en"
        pkg["appName"] = ko_extractAppName()
        pkg["packageName"] = KoApp.default.ko_pkg
        config["appPackageInfo"] = pkg
    }
    
    /// 提取应用名称
    private func ko_extractAppName() -> String {
        let bundle = Bundle.main
        let displayName = bundle.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String
        let bundleName = bundle.object(forInfoDictionaryKey: "CFBundleName") as? String
        return displayName ?? (bundleName ?? "")
    }
    
    /// 组装数据配置
    private func ko_assembleDataConfig(_ config: inout [String: Any]) {
        let app = KoApp.default
        config["encConfigData"] = app.ko_encConfig ?? [:]
        config["strategyData"] = app.ko_strategy ?? [:]
        config["userInfo"] = app.ko_user ?? [:]
        config["isNewUser"] = app.ko_isNewUser ? "1" : "0"
        config["appId"] = app.ko_appId
        config["afKey"] = app.ko_afKey
        config["afConversion"] = app.ko_afConversion ?? [:]
        config["inviteCode"] = app.ko_inviteCode ?? ""
        config["defaultInviteCode"] = app.ko_defaultInviteCode
    }
    
    /// 组装标志配置
    private func ko_assembleFlagConfig(_ config: inout [String: Any]) {
        config["takeOverThirdPayWeb"] = "1"
        config["takeOverFilePreviewWeb"] = "1"
        config["takeOverBannerWeb"] = "0"
        config["supportRemotePush"] = "1"
        config["pushConfigFinish"] = KoRemotePushService.ko_shared.ko_pushConfigFinish ? "1" : "0"
        config["remotePushEnable"] = KoRemotePushService.ko_shared.ko_remotePushEnable ? "1" : "0"
    }
    
    /// 转换为JSON字符串
    private func ko_convertToJSON(_ obj: [String: Any]) -> String {
        let data = try! JSONSerialization.data(withJSONObject: obj, options: .fragmentsAllowed)
        return String(data: data, encoding: .utf8)!
    }
    
    /// 获取WebView初始加载URL
    func ko_getInitialURL() -> URL {
        /* 原实现：
        var url: String
        if let u = KoApp.default.ko_webIndexUrl, let _ = URL(string: u) {
            url = u
        } else {
            url = KoApp.default.ko_appWebUrl
        }
        url = url + String(format: "?t=%.0f", Date().timeIntervalSince1970)
        return URL(string: url)!
        */
        
        let base = ko_determineBaseURL()
        let timestamped = ko_appendTimestamp(base)
        return URL(string: timestamped)!
    }
    
    /// 确定基础URL
    private func ko_determineBaseURL() -> String {
        let indexOpt = KoApp.default.ko_webIndexUrl
        
        var selected: String?
        if let index = indexOpt {
            let valid = ko_validateURL(index)
            if valid {
                selected = index
            }
        }
        
        return selected ?? KoApp.default.ko_appWebUrl
    }
    
    /// 验证URL
    private func ko_validateURL(_ string: String) -> Bool {
        return URL(string: string) != nil
    }
    
    /// 追加时间戳
    private func ko_appendTimestamp(_ base: String) -> String {
        let timestamp = Date().timeIntervalSince1970
        let suffix = String(format: "?t=%.0f", timestamp)
        return base + suffix
    }
    
    // MARK: - Analytics
    
    /// 记录购买事件到分析平台
    func ko_logPurchase(data: [String: Any]) {
        /* 原实现：
        guard let paidAmount = data["paidAmount"] as? Double,
              let paidCurrency = data["paidCurrency"] as? String else {
            return
        }
        KoDependencyContainer.default.ko_analyticsService.ko_trackPurchase(amount: paidAmount, currency: paidCurrency)
        */
        
        let extracted = ko_extractPurchaseInfo(data)
        guard let info = extracted else { return }
        
        ko_trackPurchaseEvent(info)
    }
    
    /// 提取购买信息
    private func ko_extractPurchaseInfo(_ data: [String: Any]) -> (amount: Double, currency: String)? {
        guard let amt = data["paidAmount"] as? Double else { return nil }
        guard let cur = data["paidCurrency"] as? String else { return nil }
        return (amt, cur)
    }
    
    /// 追踪购买事件
    private func ko_trackPurchaseEvent(_ info: (amount: Double, currency: String)) {
        KoDependencyContainer.default.ko_analyticsService.ko_trackPurchase(amount: info.amount, currency: info.currency)
    }
    
    // MARK: - Network
    
    /// 检查网络可用性
    func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        /* 原实现：
        let monitor = NWPathMonitor()
        let queue = DispatchQueue(label: "")
        
        monitor.pathUpdateHandler = { path in
            DispatchQueue.main.async {
                completion(path.status == .satisfied)
            }
            monitor.cancel()
        }
        
        monitor.start(queue: queue)
        */
        
        let observer = NWPathMonitor()
        let queue = DispatchQueue(label: "")
        
        ko_setupPathObserver(observer, completion)
        observer.start(queue: queue)
    }
    
    /// 设置路径观察器
    private func ko_setupPathObserver(_ monitor: NWPathMonitor, _ callback: @escaping (Bool) -> Void) {
        monitor.pathUpdateHandler = { [weak monitor] path in
            let available = path.status == .satisfied
            DispatchQueue.main.async {
                callback(available)
            }
            monitor?.cancel()
        }
    }
    
    // MARK: - Image Processing
    
    /// 加载和解密图片资源
    func ko_imageWithName(name: String) -> UIImage? {
        /* 原实现：
        guard let path = Bundle.main.path(forResource: name, ofType: nil),
              let data = try? Data(contentsOf: URL(fileURLWithPath: path), options: .mappedIfSafe),
              data.count > 2 else {
            return nil
        }
        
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
        */
        
        let dataOpt = ko_loadImageData(name)
        guard let data = dataOpt else { return nil }
        
        let directImage = ko_tryDirectDecode(data)
        if let img = directImage {
            return img
        }
        
        return ko_decryptAndDecode(data)
    }
    
    /// 加载图片数据
    private func ko_loadImageData(_ name: String) -> Data? {
        guard let path = Bundle.main.path(forResource: name, ofType: nil) else {
            return nil
        }
        
        let url = URL(fileURLWithPath: path)
        guard let data = try? Data(contentsOf: url, options: .mappedIfSafe) else {
            return nil
        }
        
        return data.count > 2 ? data : nil
    }
    
    /// 尝试直接解码
    private func ko_tryDirectDecode(_ data: Data) -> UIImage? {
        let bytes = [UInt8](data)
        let isStandard = ko_checkStandardFormat(bytes)
        
        if isStandard {
            return UIImage(data: data)
        }
        
        return nil
    }
    
    /// 检查标准格式
    private func ko_checkStandardFormat(_ bytes: [UInt8]) -> Bool {
        guard bytes.count >= 8 else { return false }
        
        let pngSig: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
        let isPNG = Array(bytes.prefix(8)) == pngSig
        
        let isJPG = bytes[0] == 0xFF && bytes[1] == 0xD8
        
        return isPNG || isJPG
    }
    
    /// 解密并解码
    private func ko_decryptAndDecode(_ data: Data) -> UIImage? {
        let bytes = [UInt8](data)
        let key = bytes[0]
        let encrypted = bytes[1...]
        
        let decrypted = Data(encrypted.map { $0 ^ key })
        return UIImage(data: decrypted)
    }
    
    // MARK: - Data Processing
    
    /// 处理绑定数据转换为JavaScript调用
    func ko_handleBind(_ info: [String: Any]) -> String? {
        /* 原实现：
        guard let data = try? JSONSerialization.data(withJSONObject: info, options: []),
              let jsonString = String(data: data, encoding: .utf8) else {
            return nil
        }
        
        let safeString = jsonString
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "'", with: "\\'")
            .replacingOccurrences(of: "\n", with: "\\n")
        
        return "inviteCodeBindResult(" +
            "'" +
            safeString +
            "'" +
            ");"
        */
        
        let jsonOpt = ko_convertToJSONString(info)
        guard let json = jsonOpt else { return nil }
        
        let escaped = ko_escapeForJS(json)
        return ko_wrapInBindCall(escaped)
    }
    
    /// 转换为JSON字符串
    private func ko_convertToJSONString(_ obj: [String: Any]) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: obj, options: []) else {
            return nil
        }
        return String(data: data, encoding: .utf8)
    }
    
    /// 为JS转义
    private func ko_escapeForJS(_ string: String) -> String {
        var result = string
        result = result.replacingOccurrences(of: "\\", with: "\\\\")
        result = result.replacingOccurrences(of: "'", with: "\\'")
        result = result.replacingOccurrences(of: "\n", with: "\\n")
        return result
    }
    
    /// 包装在绑定调用中
    private func ko_wrapInBindCall(_ content: String) -> String {
        var parts: [String] = []
        parts.append("inviteCodeBindResult(")
        parts.append("'")
        parts.append(content)
        parts.append("'")
        parts.append(");")
        return parts.joined()
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResponse(data: [String: Any]) -> (success: Bool, message: String?, jsScript: String?) {
        /* 原实现：
        if let res = data["result"] as? Bool, res == true {
            let json = ko_loginConfigJson()
            let escapedJsonString = json
                .replacingOccurrences(of: "\\", with: "\\\\")
                .replacingOccurrences(of: "\"", with: "\\\"")
            
            let successScript = "backgroundLoginSuccess(" +
                "\"" +
                escapedJsonString +
                "\"" +
                ");"
            
            return (true, nil, successScript)
        } else {
            let message = data["msg"] as? String
            return (false, message, nil)
        }
        */
        
        let success = ko_checkLoginSuccess(data)
        
        if success {
            let script = ko_buildSuccessScript()
            return (true, nil, script)
        } else {
            let msg = ko_extractErrorMessage(data)
            return (false, msg, nil)
        }
    }
    
    /// 检查登录成功
    private func ko_checkLoginSuccess(_ data: [String: Any]) -> Bool {
        guard let result = data["result"] as? Bool else { return false }
        return result == true
    }
    
    /// 构建成功脚本
    private func ko_buildSuccessScript() -> String {
        let config = ko_loginConfigJson()
        let escaped = ko_escapeJSONForJS(config)
        return ko_formatSuccessCall(escaped)
    }
    
    /// 为JS转义JSON
    private func ko_escapeJSONForJS(_ json: String) -> String {
        var result = json
        result = result.replacingOccurrences(of: "\\", with: "\\\\")
        result = result.replacingOccurrences(of: "\"", with: "\\\"")
        return result
    }
    
    /// 格式化成功调用
    private func ko_formatSuccessCall(_ content: String) -> String {
        var segments: [String] = []
        segments.append("backgroundLoginSuccess(")
        segments.append("\"")
        segments.append(content)
        segments.append("\"")
        segments.append(");")
        return segments.joined()
    }
    
    /// 提取错误消息
    private func ko_extractErrorMessage(_ data: [String: Any]) -> String? {
        return data["msg"] as? String
    }
    
    // MARK: - JavaScript Callbacks
    
    /// 构建Native动作回调的JavaScript脚本
    func ko_buildNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) -> String? {
        /* 原实现：
        var resultDict: [String: Any] = [
            "code": code,
            "actionId": actionId
        ]
        if let extraData = extraData {
            for (key, value) in extraData {
                resultDict[key] = value
            }
        }
        
        let callbackDict: [String: Any] = [
            "action": action,
            "result": resultDict
        ]
        
        guard let jsonData = try? JSONSerialization.data(withJSONObject: callbackDict),
              let jsonString = String(data: jsonData, encoding: .utf8) else {
            return nil
        }
        
        let safeString = jsonString
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
            .replacingOccurrences(of: "'", with: "\\'")
            .replacingOccurrences(of: "\n", with: "\\n")
        
        return "onNativeActionResult(" +
            "\"" +
            safeString +
            "\"" +
            ");"
        */
        
        let result = ko_composeResultDict(code, actionId, extraData)
        let callback = ko_composeCallbackDict(action, result)
        
        let jsonOpt = ko_serializeDictToJSON(callback)
        guard let json = jsonOpt else { return nil }
        
        let safe = ko_sanitizeForJS(json)
        return ko_wrapInCallback(safe)
    }
    
    /// 组合结果字典
    private func ko_composeResultDict(_ code: Int, _ actionId: String, _ extra: [String: Any]?) -> [String: Any] {
        var dict: [String: Any] = [:]
        dict["code"] = code
        dict["actionId"] = actionId
        
        if let data = extra {
            data.forEach { key, value in
                dict[key] = value
            }
        }
        
        return dict
    }
    
    /// 组合回调字典
    private func ko_composeCallbackDict(_ action: String, _ result: [String: Any]) -> [String: Any] {
        return ["action": action, "result": result]
    }
    
    /// 序列化字典为JSON
    private func ko_serializeDictToJSON(_ dict: [String: Any]) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: dict) else {
            return nil
        }
        return String(data: data, encoding: .utf8)
    }
    
    /// 净化为JS安全字符串
    private func ko_sanitizeForJS(_ string: String) -> String {
        var cleaned = string
        cleaned = cleaned.replacingOccurrences(of: "\\", with: "\\\\")
        cleaned = cleaned.replacingOccurrences(of: "\"", with: "\\\"")
        cleaned = cleaned.replacingOccurrences(of: "'", with: "\\'")
        cleaned = cleaned.replacingOccurrences(of: "\n", with: "\\n")
        return cleaned
    }
    
    /// 包装在回调中
    private func ko_wrapInCallback(_ content: String) -> String {
        var tokens: [String] = []
        tokens.append("onNativeActionResult(")
        tokens.append("\"")
        tokens.append(content)
        tokens.append("\"")
        tokens.append(");")
        return tokens.joined()
    }
    
    /// 构建IAP日志回调的JavaScript脚本
    func ko_buildIapLogScript(json: String) -> String {
        /* 原实现：
        let escapedJsonString = json
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
        
        return "iapLog(" +
            "\"" +
            escapedJsonString +
            "\"" +
            ");"
        */
        
        let escaped = ko_performJSONEscape(json)
        return ko_formatIapLogCall(escaped)
    }
    
    /// 执行JSON转义
    private func ko_performJSONEscape(_ string: String) -> String {
        var result = string
        result = result.replacingOccurrences(of: "\\", with: "\\\\")
        result = result.replacingOccurrences(of: "\"", with: "\\\"")
        return result
    }
    
    /// 格式化IAP日志调用
    private func ko_formatIapLogCall(_ content: String) -> String {
        var components: [String] = []
        components.append("iapLog(")
        components.append("\"")
        components.append(content)
        components.append("\"")
        components.append(");")
        return components.joined()
    }
    
    /// 构建应用生命周期事件的JavaScript脚本
    func ko_buildAppLifecycleScript(state: String) -> String {
        /* 原实现：
        return "window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: " +
            "'" +
            state +
            "'" +
            "}}));"
        */
        
        return ko_generateLifecycleEvent(state)
    }
    
    /// 生成生命周期事件
    private func ko_generateLifecycleEvent(_ state: String) -> String {
        var parts: [String] = []
        parts.append("window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: ")
        parts.append("'")
        parts.append(state)
        parts.append("'")
        parts.append("}}));")
        return parts.joined()
    }
    
    /// 构建截屏事件的JavaScript脚本
    func ko_buildScreenshotScript() -> String {
        return "window.dispatchEvent( new CustomEvent( 'onScreenShot', { detail: JSON.stringify({ data: true }) } ) );"
    }
    
    /// 构建屏幕录制事件的JavaScript脚本
    func ko_buildScreenRecordingScript(isRecording: Bool) -> String {
        /* 原实现：
        return String(format: "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: %@ }) } ) )", String(describing: isRecording))
        */
        
        let stateValue = String(describing: isRecording)
        return ko_composeRecordingEvent(stateValue)
    }
    
    /// 组合录制事件
    private func ko_composeRecordingEvent(_ value: String) -> String {
        return String(format: "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: %@ }) } ) )", value)
    }
    
    /// 构建键盘高度变化的JavaScript脚本
    func ko_buildKeyboardInsetScript(height: CGFloat, duration: Double) -> String {
        /* 原实现：
        return String(format: "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: %@, duration: %@ } }));", String(describing: height), String(describing: height == 0 ? 0 : duration))
        */
        
        let h = String(describing: height)
        let d = ko_computeDuration(height, duration)
        return ko_formatKeyboardEvent(h, d)
    }
    
    /// 计算持续时间
    private func ko_computeDuration(_ height: CGFloat, _ duration: Double) -> String {
        let value = height == 0 ? 0 : duration
        return String(describing: value)
    }
    
    /// 格式化键盘事件
    private func ko_formatKeyboardEvent(_ height: String, _ duration: String) -> String {
        return String(format: "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: %@, duration: %@ } }));", height, duration)
    }
    
    // MARK: - Notifications
    
    /// 发送本地通知
    func ko_sendLocalNotification(title: String, content: String, payload: String, completion: @escaping (Bool, String?) -> Void) {
        /* 原实现：
        let center = UNUserNotificationCenter.current()
        
        center.requestAuthorization(options: [.alert, .sound]) { granted, error in
            if !granted || error != nil {
                completion(false, error?.localizedDescription ?? "Authorization denied")
                return
            }
            
            let contentObj = UNMutableNotificationContent()
            contentObj.title = title
            contentObj.body = content
            contentObj.userInfo = ["payload": payload]
            
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
            let request = UNNotificationRequest(identifier: UUID().uuidString, content: contentObj, trigger: trigger)
            
            center.add(request) { error in
                if let error = error {
                    completion(false, error.localizedDescription)
                } else {
                    completion(true, nil)
                }
            }
        }
        */
        
        let center = UNUserNotificationCenter.current()
        
        ko_requestNotificationAuth(center) { authorized, authError in
            guard authorized else {
                completion(false, authError)
                return
            }
            
            let contentObj = UNMutableNotificationContent()
            contentObj.title = title
            contentObj.body = content
            contentObj.userInfo = ["payload": payload]
            
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
            let request = UNNotificationRequest(identifier: UUID().uuidString, content: contentObj, trigger: trigger)
            
            center.add(request) { error in
                if let error = error {
                    completion(false, error.localizedDescription)
                } else {
                    completion(true, nil)
                }
            }
        }
    }
    
    /// 请求通知授权
    private func ko_requestNotificationAuth(_ center: UNUserNotificationCenter, _ callback: @escaping (Bool, String?) -> Void) {
        center.requestAuthorization(options: [.alert, .sound]) { granted, error in
            if !granted || error != nil {
                callback(false, error?.localizedDescription ?? "Authorization denied")
            } else {
                callback(true, nil)
            }
        }
    }
    
    // MARK: - QR Code Generation
    
    /// 生成并保存二维码图片到相册
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, completion: @escaping (Bool, String?) -> Void) {
        /* 原实现：
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else {
            completion(false, "Failed to create QR code filter")
            return
        }
        
        let data = Data(qrUrl.utf8)
        filter.setValue(data, forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        
        guard let outputImage = filter.outputImage else {
            completion(false, "Failed to generate QR code")
            return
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
            let attrs: [NSAttributedString.Key: Any] = [
                .font: UIFont.boldSystemFont(ofSize: 30),
                .foregroundColor: UIColor.black,
                .paragraphStyle: paragraph
            ]
            let textRect = CGRect(x: margin, y: width + margin + 60, width: width, height: textHeight)
            (text as NSString).draw(in: textRect, withAttributes: attrs)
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
        */
        
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else {
            completion(false, "Failed to create QR code filter")
            return
        }
        
        let data = Data(qrUrl.utf8)
        filter.setValue(data, forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        
        guard let outputImage = filter.outputImage else {
            completion(false, "Failed to generate QR code")
            return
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
            let attrs: [NSAttributedString.Key: Any] = [
                .font: UIFont.boldSystemFont(ofSize: 30),
                .foregroundColor: UIColor.black,
                .paragraphStyle: paragraph
            ]
            let textRect = CGRect(x: margin, y: width + margin + 60, width: width, height: textHeight)
            (text as NSString).draw(in: textRect, withAttributes: attrs)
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
