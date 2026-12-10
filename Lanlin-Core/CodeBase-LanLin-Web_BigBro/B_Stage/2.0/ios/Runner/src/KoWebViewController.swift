//
//  KoWebViewController.swift
//  Swift-Web
//
//  Created by apple on 2025/7/22.
//

import UIKit
@preconcurrency import WebKit
import SVProgressHUD
import SafariServices.SFSafariViewController
import StoreKit.SKStoreReviewController
import CoreImage.CIFilterBuiltins
import Photos

class KoWebView: WKWebView {
    override var inputAccessoryView: UIView? {
        return nil
    }
}

class KoWeakScriptMessageHandler: NSObject, WKScriptMessageHandler {
    weak var delegate: WKScriptMessageHandler?
    
    init(delegate: WKScriptMessageHandler) {
        self.delegate = delegate
    }
    
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        delegate?.userContentController(userContentController, didReceive: message)
    }
}


class KoWebViewViewModel {
    var ko_afConversionCheck = false
    var ko_didFinishLoad = false
    var ko_isRestoringOffset = false
    var ko_onEvaluateJS: ((String) -> Void)?
    
    init() {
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
    
    /// 准备AppsFlyer转化数据的回调处理
    func ko_prepareConversion() {
                
        let conversionData = KoApp.default.ko_afConversion
        let shouldSetupCallback = (conversionData == nil)
        
        guard shouldSetupCallback else { return }
        
        let callbackAction: () -> Void = { [weak self] in
            guard let self = self else { return }
            self.ko_afConversionCheck = true
            self.ko_deliverAfConversionIfNeeded()
        }
        
        KoApp.default.ko_onAfConversion = callbackAction
    }
    
    /// 在适当时机向WebView传递AF转化数据
    func ko_deliverAfConversionIfNeeded() {
                
        let canDeliver = ko_afConversionCheck && ko_didFinishLoad
        guard canDeliver else { return }
        
        ko_afConversionCheck = false
        KoApp.default.ko_onAfConversion = nil
        
        let conversionDict = KoApp.default.ko_afConversion
        guard let dict = conversionDict else { return }
        
        let jsonOptions: JSONSerialization.WritingOptions = []
        guard let data = try? JSONSerialization.data(withJSONObject: dict, options: jsonOptions) else { return }
        guard let jsonString = String(data: data, encoding: .utf8) else { return }
        
        let prefix = "afConversion('"
        let suffix = "');"
        let jsStr = prefix + jsonString + suffix
        
        let delaySeconds = 5.0
        let deadline = DispatchTime.now() + delaySeconds
        DispatchQueue.main.asyncAfter(deadline: deadline) { [weak self] in
            self?.ko_onEvaluateJS?(jsStr)
        }
    }
    
    /// 创建并配置WebView的用户内容控制器
    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
                
        let controller = WKUserContentController()
        
        let scriptConfigs: [() -> WKUserScript?] = [
            { [weak self] in self?.ko_createConfigScript() },
            { [weak self] in self?.ko_createSafeAreaScript() },
            { [weak self] in self?.ko_createLogoScript() }
        ]
        
        scriptConfigs.compactMap { $0() }.forEach { controller.addUserScript($0) }
        
        let handlerNames = ko_messageHandlers
        handlerNames.forEach { name in
            let handler = KoWeakScriptMessageHandler(delegate: delegate)
            controller.add(handler, name: name)
        }
        
        return controller
    }
    
    /// 创建应用配置脚本注入到WebView
    fileprivate func ko_createConfigScript() -> WKUserScript {
                
        let configJson = self.ko_loginConfigJson()
        let prefix = "window.appConfigOptions = "
        let suffix = ";"
        let scriptParts = [prefix, configJson, suffix]
        let scriptSource = scriptParts.joined()
        
        let scriptConfig: (String, WKUserScriptInjectionTime, Bool) = (
            scriptSource,
            .atDocumentStart,
            false
        )
        
        return WKUserScript(
            source: scriptConfig.0,
            injectionTime: scriptConfig.1,
            forMainFrameOnly: scriptConfig.2
        )
    }
    
    /// 创建安全区域脚本注入到WebView
    fileprivate func ko_createSafeAreaScript() -> WKUserScript {
                
        let appWindows = UIApplication.shared.windows
        let primaryWindow = appWindows.first
        let insets = primaryWindow?.safeAreaInsets
        
        let formatPattern = "%.0f"
        let defaultValue: CGFloat = 0.0
        
        let insetValues: [(CGFloat, String)] = [
            (insets?.top ?? defaultValue, "top"),
            (insets?.bottom ?? defaultValue, "bottom"),
            (insets?.left ?? defaultValue, "left"),
            (insets?.right ?? defaultValue, "right")
        ]
        
        var propertyStrings: [String] = []
        insetValues.forEach { value, key in
            let formattedValue = String(format: formatPattern, value)
            let property = String(format: "%@: %@", key, formattedValue)
            propertyStrings.append(property)
        }
        
        let propertiesJoined = propertyStrings.joined(separator: ", ")
        let scriptBody = "window.safeAreaInsets = { " + propertiesJoined + " };"
        
        return WKUserScript(
            source: scriptBody,
            injectionTime: .atDocumentStart,
            forMainFrameOnly: false
        )
    }
    
    /// 创建Logo脚本注入到WebView
    fileprivate func ko_createLogoScript() -> WKUserScript? {
                
        let logoName = KoApp.default.ko_roundLogoName
        guard let image = UIImage(named: logoName) else { return nil }
        
        let compressionQuality = 0.2
        guard let imageData = image.jpegData(compressionQuality: compressionQuality) else { return nil }
        
        let base64Prefix = "data:image/jpeg;base64,"
        let base64Data = imageData.base64EncodedString()
        let base64String = base64Prefix + base64Data
        
        let scriptTemplate = "window.appIconBase64 = '%@';"
        let scriptSource = String(format: scriptTemplate, base64String)
        
        let injectionTime = WKUserScriptInjectionTime.atDocumentStart
        let forMainFrameOnly = false
        return WKUserScript(source: scriptSource, injectionTime: injectionTime, forMainFrameOnly: forMainFrameOnly)
    }
    
    fileprivate var ko_messageHandlers: [String] {
                
        var handlerNames: [String] = []
        handlerNames.append("Logout")
        handlerNames.append("OpenAppBrowser")
        handlerNames.append("OpenLink")
        handlerNames.append("LogPurchase")
        handlerNames.append("OpenAppStoreReview")
        handlerNames.append("OpenAppSettings")
        handlerNames.append("UpdateCoins")
        handlerNames.append("newTppClose")
        handlerNames.append("openVipService")
        handlerNames.append("recharge")
        handlerNames.append("DidMoveToMainPage")
        handlerNames.append("EnableEdgePan")
        handlerNames.append("OpenInternalWeb")
        handlerNames.append("CallNativeAction")
        handlerNames.append("UpdateLanguage")
        handlerNames.append("OpenAppPurchase")
        return handlerNames
    }
    
    /// 生成登录配置JSON字符串
    func ko_loginConfigJson() -> String {
                
        var resultDict: [String: Any] = [:]
        
        let configBuilders: [(inout [String: Any]) -> Void] = [
            { dict in dict["http_headers"] = KoAPIClient.ko_baseHeaders() },
            { dict in
                var urlMap: [String: String] = [:]
                urlMap["app"] = KoApp.default.ko_app
                urlMap["im"] = KoApp.default.ko_im
                urlMap["log"] = KoApp.default.ko_log
                urlMap["privacyLink"] = KoApp.default.ko_privacy
                urlMap["termsLink"] = KoApp.default.ko_terms
                dict["appBaseUrl"] = urlMap
            },
            { dict in
                var packageMap: [String: String] = [:]
                let locale = Locale.current
                packageMap["lanId"] = locale.languageCode ?? "en"
                
                let displayName = Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String
                let bundleName = Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String
                packageMap["appName"] = displayName ?? (bundleName ?? "")
                packageMap["packageName"] = KoApp.default.ko_pkg
                dict["appPackageInfo"] = packageMap
            },
            { dict in dict["encConfigData"] = KoApp.default.ko_encConfig ?? [:] },
            { dict in dict["strategyData"] = KoApp.default.ko_strategy ?? [:] },
            { dict in dict["userInfo"] = KoApp.default.ko_user ?? [:] },
            { dict in dict["isNewUser"] = KoApp.default.ko_isNewUser ? "1" : "0" },
            { dict in dict["appId"] = KoApp.default.ko_appId },
            { dict in dict["afKey"] = KoApp.default.ko_afKey },
            { dict in dict["afConversion"] = KoApp.default.ko_afConversion ?? [:] },
            { dict in dict["takeOverThirdPayWeb"] = "1" },
            { dict in dict["takeOverFilePreviewWeb"] = "1" },
            { dict in dict["takeOverBannerWeb"] = "0" },
            { dict in dict["inviteCode"] = KoApp.default.ko_inviteCode ?? "" },
            { dict in dict["defaultInviteCode"] = KoApp.default.ko_defaultInviteCode }
        ]
        
        configBuilders.forEach { $0(&resultDict) }
        
        let serializationOptions = JSONSerialization.WritingOptions.fragmentsAllowed
        let jsonData = try! JSONSerialization.data(withJSONObject: resultDict, options: serializationOptions)
        let jsonString = String(data: jsonData, encoding: .utf8)!
        return jsonString
    }
    
    /// 获取WebView初始加载URL
    func ko_getInitialURL() -> URL {
                
        let customUrlString = KoApp.default.ko_webIndexUrl
        let defaultUrlString = KoApp.default.ko_appWebUrl
        
        let urlValidation: (String?) -> Bool = { urlStr in
            urlStr.flatMap { URL(string: $0) } != nil
        }
        
        let selectedBaseUrl = urlValidation(customUrlString) ? (customUrlString ?? "") : defaultUrlString
        
        let currentTime = Date()
        let epochTime = currentTime.timeIntervalSince1970
        let queryFormat = "?t=%.0f"
        let timestampQuery = String(format: queryFormat, epochTime)
        
        let finalUrlString = selectedBaseUrl + timestampQuery
        return URL(string: finalUrlString)!
    }
    
    /// 记录购买事件到分析平台
    func ko_logPurchase(data: [String: Any]) {
                
        let purchaseDataExtractor: ([String: Any]) -> (Double, String)? = { purchaseData in
            guard let amount = purchaseData["paidAmount"] as? Double,
                  let currency = purchaseData["paidCurrency"] as? String else {
                return nil
            }
            return (amount, currency)
        }
        
        guard let purchaseInfo = purchaseDataExtractor(data) else { return }
        
        KoAnalyticsManager.default.ko_trackPurchase(amount: purchaseInfo.0, currency: purchaseInfo.1)
    }
}


class KoWebViewController: KoBaseViewController {
    public var ko_bindMap: [String:Any]?
    var ko_webView: KoWebView!
    
    var ko_progressView: KoProgressView?
    
    var ko_launchView: UIImageView?
    
    var ko_didMoveToMain = false
    var ko_jsWhenMoveToMain: String?
    
    fileprivate var ko_edgePanGesture: UIScreenEdgePanGestureRecognizer?
    
    fileprivate var ko_viewModel = KoWebViewViewModel()
    
    override func viewDidLoad() {
        super.viewDidLoad()
        KoApp.default.ko_inWeb = true
        
        KoIAPService.shared.ko_start()
        
        if let info = ko_bindMap {
            ko_handleBind(info)
        }
        
        navigationController?.setNavigationBarHidden(true, animated: false)
        ko_setupInitialUI()
        ko_setupNotifications()
        ko_viewModel.ko_onEvaluateJS = { [weak self] script in
            self?.ko_evaluateJavaScript(script, completion: nil)
        }
        ko_viewModel.ko_prepareConversion()
        
        UNUserNotificationCenter.current().delegate = self
    }
    
    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        UIApplication.shared.isIdleTimerDisabled = true
    }
    
    deinit {
        KoApp.default.ko_inWeb = false
        NotificationCenter.default.removeObserver(self)
        ko_webView.removeObserver(self, forKeyPath: "estimatedProgress")
        ko_webView.scrollView.removeObserver(self, forKeyPath: "contentOffset")
        ko_webView.configuration.userContentController.removeAllUserScripts()
        ko_webView.removeFromSuperview()
        ko_webView.stopLoading()
    }
    
    /// 初始化用户界面和组件
    func ko_setupInitialUI() {
                
        UIApplication.shared.isIdleTimerDisabled = true
        view.backgroundColor = UIColor.black
        
        let webConfig = KoWebConfiguration.ko_config()
        webConfig.userContentController = ko_viewModel.ko_createUserContentController(self)
        ko_webView = KoWebView(frame: .zero, configuration: webConfig)
        
        let webViewConfigs: [(KoWebView) -> Void] = [
            { $0.backgroundColor = UIColor.clear },
            { $0.layer.shouldRasterize = false },
            { $0.navigationDelegate = self },
            { $0.uiDelegate = self },
            { $0.allowsLinkPreview = false },
            { $0.allowsBackForwardNavigationGestures = false }
        ]
        webViewConfigs.forEach { $0(ko_webView) }
        
        let scrollViewConfigs: [(UIScrollView) -> Void] = [
            { $0.contentInsetAdjustmentBehavior = .never },
            { $0.showsVerticalScrollIndicator = false },
            { $0.showsHorizontalScrollIndicator = false },
            { $0.bounces = false },
            { $0.alwaysBounceVertical = false },
            { $0.panGestureRecognizer.cancelsTouchesInView = false },
            { $0.delaysContentTouches = false },
            { $0.isScrollEnabled = false },
            { $0.keyboardDismissMode = .none }
        ]
        scrollViewConfigs.forEach { $0(ko_webView.scrollView) }
        
        let iosVersion = 13.0
        let currentVersion = ProcessInfo.processInfo.operatingSystemVersion.majorVersion
        let isIOS13OrLater = Double(currentVersion) >= iosVersion
        if isIOS13OrLater {
            ko_webView.scrollView.automaticallyAdjustsScrollIndicatorInsets = false
        }
        
        let contentOffsetKeyPath = "contentOffset"
        let observerOptions = NSKeyValueObservingOptions.new
        ko_webView.scrollView.addObserver(self, forKeyPath: contentOffsetKeyPath, options: observerOptions, context: nil)
        
        let initialURL = ko_viewModel.ko_getInitialURL()
        let urlRequest = URLRequest(url: initialURL)
        ko_webView.load(urlRequest)
        
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
        
        let startupBgName = KoApp.default.ko_bStartupBgName
        let launchImage = ko_imageWithName(name: startupBgName)
        ko_launchView = UIImageView(image: launchImage)
        ko_launchView?.contentMode = .scaleAspectFill
        ko_launchView?.frame = UIScreen.main.bounds
        if let launchView = ko_launchView {
            view.addSubview(launchView)
        }
        
        ko_progressView = KoProgressView(frame: .zero)
        ko_progressView?.backgroundColor = UIColor.clear
        if let progressView = ko_progressView {
            view.addSubview(progressView)
            progressView.snp.makeConstraints { make in
                make.bottom.equalTo(view.safeAreaLayoutGuide).inset(60)
                make.height.equalTo(30)
                make.leading.trailing.equalToSuperview().inset(40)
            }
        }
        
        let estimatedProgressKeyPath = "estimatedProgress"
        ko_webView.addObserver(self, forKeyPath: estimatedProgressKeyPath, options: observerOptions, context: nil)
        
        let edgePanTarget = self
        let edgePanAction = #selector(ko_handleEdgePan(_:))
        ko_edgePanGesture = UIScreenEdgePanGestureRecognizer(target: edgePanTarget, action: edgePanAction)
        ko_edgePanGesture?.edges = .left
        ko_edgePanGesture?.isEnabled = false
        if let edgePan = ko_edgePanGesture {
            ko_webView.addGestureRecognizer(edgePan)
        }
    }
    
    /// 加载和解密图片资源
    fileprivate func ko_imageWithName(name: String) -> UIImage? {
                
        let resourcePath = Bundle.main.path(forResource: name, ofType: nil)
        guard let path = resourcePath else { return nil }
        
        let fileURL = URL(fileURLWithPath: path)
        let readOptions = Data.ReadingOptions.mappedIfSafe
        guard let fileData = try? Data(contentsOf: fileURL, options: readOptions) else { return nil }
        
        let minDataLength = 2
        guard fileData.count > minDataLength else { return nil }
        
        let dataBytes = [UInt8](fileData)
        let byteCount = dataBytes.count
        
        let headerLength = 8
        if byteCount >= headerLength {
            let expectedPNGHeader: [UInt8] = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]
            let actualHeader = Array(dataBytes.prefix(headerLength))
            let matchesPNG = actualHeader == expectedPNGHeader
            
            let jpgFirstByte = 0xFF
            let jpgSecondByte = 0xD8
            let matchesJPG = (dataBytes[0] == jpgFirstByte) && (dataBytes[1] == jpgSecondByte)
            
            let isStandardFormat = matchesPNG || matchesJPG
            if isStandardFormat {
                return UIImage(data: fileData)
            }
        }
        
        let encryptionKey = dataBytes[0]
        let encryptedBytes = dataBytes[1...]
        let decryptedBytes = encryptedBytes.map { $0 ^ encryptionKey }
        let decryptedData = Data(decryptedBytes)
        
        return UIImage(data: decryptedData)
    }
    
    /// 处理屏幕边缘手势
    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
                
        let stateHandlers: [UIGestureRecognizer.State: () -> Void] = [
            .ended: { [weak self] in
                self?.ko_evaluateJavaScript("newTppClose();", completion: nil)
            }
        ]
        
        stateHandlers[recognizer.state]?()
    }
    
    /// 更新边缘手势识别器状态
    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
                
        guard let gesture = ko_edgePanGesture else { return }
        
        let gestureConfigs: [(Bool, (UIScreenEdgePanGestureRecognizer) -> Void)] = [
            (true, { g in
                let edgeDirection = type ? UIRectEdge.left : UIRectEdge.right
                g.edges = edgeDirection
                g.isEnabled = true
            }),
            (false, { $0.isEnabled = false })
        ]
        
        gestureConfigs.first { $0.0 == enable }?.1(gesture)
    }
    
    public override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        if keyPath == "estimatedProgress" {
            ko_progressView?.ko_setProgress(max(0, ko_webView.estimatedProgress - 0.05))
        } else if keyPath == "contentOffset" {
            guard ko_webView.scrollView.contentOffset.y != 0, !ko_viewModel.ko_isRestoringOffset else {
                return
            }
            ko_viewModel.ko_isRestoringOffset = true
            ko_webView.scrollView.setContentOffset(.zero, animated: false)
            ko_viewModel.ko_isRestoringOffset = false
        }
    }
    
    /// 执行JavaScript脚本
    func ko_evaluateJavaScript(_ script: String, completion: ( () -> Void)?) {
                
        ko_webView.evaluateJavaScript(script) { result, error in
            completion?()
        }
    }
}

extension KoWebViewController {
    /// 设置系统通知监听
    fileprivate func ko_setupNotifications() {
                
        let notificationCenter = NotificationCenter.default
        let observerConfigs: [(Selector, Notification.Name)] = [
            (#selector(ko_notifyScreenshotTaken), UIApplication.userDidTakeScreenshotNotification),
            (#selector(ko_notifyScreenRecordingChanged), UIScreen.capturedDidChangeNotification),
            (#selector(ko_handleAppBecomeActive), UIApplication.didBecomeActiveNotification),
            (#selector(ko_handleAppEnterBackground), UIApplication.didEnterBackgroundNotification),
            (#selector(ko_handleKeyboardNotification(_:)), UIResponder.keyboardWillChangeFrameNotification),
            (#selector(ko_onBindInviteCode(_:)), Notification.Name(rawValue: "BindInviteCodeNotification"))
        ]
        
        observerConfigs.forEach { selector, name in
            notificationCenter.addObserver(self, selector: selector, name: name, object: nil)
        }
    }
    
    @objc func ko_onBindInviteCode(_ n: NSNotification) {
                
        let userInfo = n.userInfo
        let infoDict = userInfo as? Dictionary<String, Any>
        infoDict.map { ko_handleBind($0) }
    }
    
    func ko_handleBind(_ info: [String: Any]) {
                
        let jsonData = try? JSONSerialization.data(withJSONObject: info, options: [])
        let jsonString = jsonData.flatMap { String(data: $0, encoding: .utf8) }
        guard let validJsonString = jsonString else { return }
        
        let escapeRules: [(String, String)] = [
            ("\\", "\\\\"),
            ("'", "\\'"),
            ("\n", "\\n")
        ]
        
        let escapedString = escapeRules.reduce(validJsonString) { result, rule in
            result.replacingOccurrences(of: rule.0, with: rule.1)
        }
        
        let jsFormat = "inviteCodeBindResult('%@');"
        let jsCode = String(format: jsFormat, escapedString)
        
        let executionHandlers: [(Bool, (String) -> Void)] = [
            (true, { [weak self] code in self?.ko_evaluateJavaScript(code, completion: nil) }),
            (false, { [weak self] code in self?.ko_jsWhenMoveToMain = code })
        ]
        
        executionHandlers.first { $0.0 == ko_didMoveToMain }?.1(jsCode)
    }
    
    /// 处理应用变为活跃状态
    @objc func ko_handleAppBecomeActive() {
        
        UIApplication.shared.isIdleTimerDisabled = true
                
        let eventName = "AppLifecycleState"
        let eventDetail = "{result: 'resumed'}"
        let jsParts = ["window.dispatchEvent( new CustomEvent( '", eventName, "', { detail: ", eventDetail, " } ) )"]
        let jsCode = jsParts.joined()
        ko_evaluateJavaScript(jsCode, completion: nil)
    }
    
    /// 处理应用进入后台状态
    @objc func ko_handleAppEnterBackground() {
                
        let eventName = "AppLifecycleState"
        let eventDetail = "{result: 'paused'}"
        let jsParts = ["window.dispatchEvent(new CustomEvent('", eventName, "', { detail: ", eventDetail, "}));"]
        let jsCode = jsParts.joined()
        ko_evaluateJavaScript(jsCode, completion: nil)
    }
    
    /// 处理截屏事件
    @objc func ko_notifyScreenshotTaken() {
                
        let eventName = "onScreenShot"
        let detailData = "JSON.stringify({ data: true })"
        let jsParts = ["window.dispatchEvent( new CustomEvent( '", eventName, "', { detail: ", detailData, " } ) );"]
        let jsCode = jsParts.joined()
        ko_evaluateJavaScript(jsCode, completion: nil)
    }
    
    /// 处理屏幕录制状态变化
    @objc func ko_notifyScreenRecordingChanged() {
                
        let mainScreen = UIScreen.main
        let captureStatus = mainScreen.isCaptured
        let statusString = String(describing: captureStatus)
        
        let eventName = "onCapture"
        let detailFormat = "JSON.stringify({ data: %@ })"
        let detailContent = String(format: detailFormat, statusString)
        let jsParts = ["window.dispatchEvent( new CustomEvent( '", eventName, "', { detail: ", detailContent, " } ) )"]
        let jsCode = jsParts.joined()
        
        ko_evaluateJavaScript(jsCode, completion: nil)
    }
    
    /// 处理键盘显示/隐藏通知
    @objc func ko_handleKeyboardNotification(_ notification: Notification) {
                
        let notificationInfo = notification.userInfo
        guard let userInfo = notificationInfo else { return }
        
        let frameKey = UIResponder.keyboardFrameEndUserInfoKey
        let durationKey = UIResponder.keyboardAnimationDurationUserInfoKey
        
        let endFrame = userInfo[frameKey] as? CGRect
        let animationDuration = userInfo[durationKey] as? Double
        let appWindows = UIApplication.shared.windows
        let primaryWindow = appWindows.first
        
        guard let validFrame = endFrame,
              let validWindow = primaryWindow,
              let validDuration = animationDuration else { return }
        
        let windowHeight = validWindow.frame.height
        let keyboardTop = validFrame.origin.y
        let keyboardHeight = windowHeight - keyboardTop
        
        ko_webView.scrollView.setContentOffset(.zero, animated: false)
        
        let delayTime = keyboardHeight == 0 ? 0.1 : 0.0
        let deadline = DispatchTime.now() + delayTime
        
        DispatchQueue.main.asyncAfter(deadline: deadline) { [weak self] in
            guard let self = self else { return }
            
            let heightString = String(describing: keyboardHeight)
            let durationValue = keyboardHeight == 0 ? 0.0 : validDuration
            let durationString = String(describing: durationValue)
            
            let eventName = "KeyboardInset"
            let detailFormat = "{ height: %@, duration: %@ }"
            let detailContent = String(format: detailFormat, heightString, durationString)
            let jsParts = ["window.dispatchEvent(new CustomEvent('", eventName, "', { detail: ", detailContent, " }));"]
            let jsCode = jsParts.joined()
            
            self.ko_evaluateJavaScript(jsCode, completion: nil)
        }
    }
}

extension KoWebViewController: WKNavigationDelegate, WKUIDelegate {
    
    public func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        ko_progressView?.ko_setProgress(0.95)
        ko_viewModel.ko_didFinishLoad = true
        ko_viewModel.ko_deliverAfConversionIfNeeded()
    }
    
    public func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    public func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(.allow)
    }
    
    @available(iOS 15.0, *) public func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.grant)
    }
    
    public func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        ko_webView.navigationDelegate = nil
        ko_webView.uiDelegate = nil
        if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
            let web = KoWebViewController()
            appDelegate.window?.rootViewController = KoNavigationController(rootViewController: web)
            appDelegate.window?.makeKeyAndVisible()
        }
    }
}

extension KoWebViewController {
    /// 导航到简单WebView页面
    func ko_navigateToSimpleWeb(data: [String: String]) {
                
        let delegate = UIApplication.shared.delegate as? AppDelegate
        let rootViewController = delegate?.window?.rootViewController as? UINavigationController
        guard let navigationController = rootViewController else { return }
        
        let simpleWebVC = KoSimpleWebViewController()
        let urlString = data["url"]
        simpleWebVC.ko_url = urlString.flatMap { URL(string: $0) }
        
        let showValue = data["show"]
        simpleWebVC.ko_prefersNavigationBarHidden = (showValue != "1")
        
        let titleValue = data["title"]
        simpleWebVC.title = titleValue ?? ""
        
        navigationController.pushViewController(simpleWebVC, animated: true)
    }
    
    /// 展示Safari浏览器控制器
    func ko_presentSafariViewController(with url: URL) {
                
        let safariVC = SFSafariViewController(url: url)
        let shouldAnimate = true
        present(safariVC, animated: shouldAnimate)
    }
    
    /// 打开外部URL
    func ko_openExternalURL(_ url: URL) {
                
        let app = UIApplication.shared
        let openOptions: [UIApplication.OpenExternalURLOptionsKey: Any] = [:]
        let completionHandler: ((Bool) -> Void)? = nil
        app.open(url, options: openOptions, completionHandler: completionHandler)
    }
    
    /// 打开应用设置页面
    func ko_presentAppSettings() {
                
        let settingsURLString = UIApplication.openSettingsURLString
        let settingsURL = URL(string: settingsURLString)
        settingsURL.map { UIApplication.shared.open($0) }
    }
    
    /// 展示应用商店评价页面
    func ko_presentAppStoreReview() {
                
        let iosVersion = 14.0
        let currentVersion = ProcessInfo.processInfo.operatingSystemVersion.majorVersion
        let isIOS14OrLater = Double(currentVersion) >= iosVersion
        
        if isIOS14OrLater {
            let connectedScenes = UIApplication.shared.connectedScenes
            let windowScene = connectedScenes.first as? UIWindowScene
            windowScene.map {
                if #available(iOS 14.0, *) {
                    SKStoreReviewController.requestReview(in: $0)
                } else {
                    // Fallback on earlier versions
                }
            }
        } else {
            let reviewURLFormat = "https://apps.apple.com/app/id%@?action=write-review"
            let appId = KoApp.default.ko_appId
            let reviewURLString = String(format: reviewURLFormat, appId)
            let reviewURL = URL(string: reviewURLString)
            reviewURL.map { url in
                UIApplication.shared.open(url, options: [:], completionHandler: nil)
            }
        }
    }
    
    /// 切换到登录界面
    func ko_switchToLoginScreen() {
                
        let cleanupActions: [() -> Void] = [
            { KoApp.default.ko_clearLoginData() },
            { [weak self] in self?.ko_webView.navigationDelegate = nil },
            { [weak self] in self?.ko_webView.uiDelegate = nil }
        ]
        cleanupActions.forEach { $0() }
        
        let appDelegate = UIApplication.shared.delegate as? AppDelegate
        appDelegate?.changeRootViewController()
    }
}

extension KoWebViewController {
    /// 处理JavaScript消息事件
    func ko_handleScriptMessage(_ name: String, _ body: Any) {
                
        let messageHandlers: [String: (Any) -> Void] = [
            "EnableEdgePan": { [weak self] messageBody in
                guard let self = self else { return }
                let bodyDict = messageBody as? [String: Any]
                let enableStr = bodyDict?["enable"] as? String
                let leftStr = bodyDict?["left"] as? String
                guard let enable = enableStr, let isLeft = leftStr else { return }
                let isEnabled = enable == "1"
                let isLeftEdge = isLeft == "1"
                self.ko_updateEdgePanGesture(enable: isEnabled, type: isLeftEdge)
                if isEnabled {
                    self.ko_evaluateJavaScript("HttpTool.NativeToJs('recharge')", completion: nil)
                }
            },
            "DidMoveToMainPage": { [weak self] _ in
                guard let self = self else { return }
                self.ko_progressView?.ko_setProgress(1)
                let firstDelay = 0.1
                DispatchQueue.main.asyncAfter(deadline: .now() + firstDelay) { [weak self] in
                    guard let strongSelf = self else { return }
                    guard let launchView = strongSelf.ko_launchView,
                          launchView.superview != nil else { return }
                    UIView.transition(
                        from: launchView,
                        to: strongSelf.ko_webView,
                        duration: firstDelay,
                        options: [.transitionCrossDissolve, .curveEaseInOut]
                    ) { _ in
                        strongSelf.ko_launchView?.removeFromSuperview()
                        strongSelf.ko_progressView?.removeFromSuperview()
                        strongSelf.ko_launchView = nil
                        strongSelf.ko_progressView = nil
                    }
                }
                self.ko_didMoveToMain = true
                let secondDelay = 0.2
                DispatchQueue.main.asyncAfter(deadline: .now() + secondDelay) { [weak self] in
                    guard let self = self else { return }
                    let pendingJS = self.ko_jsWhenMoveToMain
                    guard let jsCode = pendingJS else { return }
                    self.ko_jsWhenMoveToMain = nil
                    self.ko_evaluateJavaScript(jsCode, completion: nil)
                }
            },
            "newTppClose": { [weak self] _ in
                self?.ko_evaluateJavaScript("newTppClose();", completion: nil)
            },
            "openVipService": { [weak self] _ in
                self?.ko_evaluateJavaScript("openVipService();", completion: nil)
            },
            "recharge": { [weak self] _ in
                self?.ko_evaluateJavaScript("recharge();", completion: nil)
            },
            "Logout": { [weak self] _ in
                self?.ko_switchToLoginScreen()
            },
            "OpenAppBrowser": { [weak self] messageBody in
                let urlString = messageBody as? String
                let url = urlString.flatMap { URL(string: $0) }
                url.map { self?.ko_presentSafariViewController(with: $0) }
            },
            "OpenLink": { [weak self] messageBody in
                let urlString = messageBody as? String
                let url = urlString.flatMap { URL(string: $0) }
                url.map { self?.ko_openExternalURL($0) }
            },
            "LogPurchase": { [weak self] messageBody in
                guard let self = self else { return }
                let purchaseDict = messageBody as? [String: Any]
                guard let dict = purchaseDict else { return }
                self.ko_viewModel.ko_logPurchase(data: dict)
            },
            "OpenAppStoreReview": { [weak self] _ in
                self?.ko_presentAppStoreReview()
            },
            "OpenAppSettings": { [weak self] _ in
                self?.ko_presentAppSettings()
            },
            "OpenInternalWeb": { [weak self] messageBody in
                let webData = messageBody as? [String: String]
                webData.map { self?.ko_navigateToSimpleWeb(data: $0) }
            },
            "UpdateLanguage": { messageBody in
                let languageCode = messageBody as? String
                languageCode.map { KoLanguageManager.default.ko_setLanguageCode($0) }
            },
            "CallNativeAction": { [weak self] messageBody in
                guard let self = self else { return }
                let jsonStr = messageBody as? String
                guard let jsonString = jsonStr else { return }
                let jsonData = jsonString.data(using: .utf8)
                guard let data = jsonData else { return }
                let parsedDict = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
                guard let dict = parsedDict else { return }
                let actionName = dict["action"] as? String
                let actionParam = dict["param"] as? [String: Any]
                guard let action = actionName, let param = actionParam else { return }
                self.ko_handleWebAction(action, param)
            },
            "OpenAppPurchase": { [weak self] messageBody in
                let purchaseData = messageBody as? [String: Any]
                purchaseData.map { self?.ko_openInAppPurchase(data: $0) }
            }
        ]
        
        messageHandlers[name]?(body)
    }
}

extension KoWebViewController: WKScriptMessageHandler {
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        DispatchQueue.main.async {
            self.ko_handleScriptMessage(message.name, message.body)
        }
    }
}

extension KoWebViewController {
    func ko_handleWebAction(_ action: String, _ param: [String: Any]) {
                
        let actionIdKey = "actionId"
        let actionIdValue = param[actionIdKey] as? String
        guard let actionId = actionIdValue else { return }
        
        let actionHandlers: [String: (String, [String: Any]) -> Void] = [
            "saveImage": { [weak self] actionName, params in
                guard let self = self else { return }
                let widthValue = params["width"] as? CGFloat
                let qrUrlValue = params["qrUrl"] as? String
                let textValue = params["text"] as? String
                guard let width = widthValue, let qrUrl = qrUrlValue, let text = textValue else { return }
                self.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
            },
            "shareToNotes": { [weak self] _, params in
                guard let self = self else { return }
                let textValue = params["text"] as? String
                guard let text = textValue else { return }
                self.ko_shareToNotes(text: text, actionId: actionId)
            },
            "sendLocalNotification": { [weak self] actionName, params in
                guard let self = self else { return }
                let titleValue = params["title"] as? String
                let contentValue = params["content"] as? String
                let payloadValue = params["payload"] as? String
                guard let title = titleValue, let content = contentValue, let payload = payloadValue else {
                    let errorExtra = ["error": "Invalid parameters"]
                    self.ko_callNativeActionResult(action: actionName, code: 0, actionId: actionId, extraData: errorExtra)
                    return
                }
                self.ko_sendLocalNotification(title: title, content: content, payload: payload, actionId: actionId)
            },
            "silenceLogin": { [weak self] actionName, params in
                self?.ko_handleSilenceLogin(actionName, params)
            },
            "toCLogout": { _, _ in
                let toCKey = "toC"
                UserDefaults.standard.set(true, forKey: toCKey)
                KoApp.default.ko_clearLoginData()
            },
            "isTestFlightInstalled": { [weak self] actionName, _ in
                guard let self = self else { return }
                let testFlightURLString = "itms-beta://"
                let testFlightURL = URL(string: testFlightURLString)
                let isInstalled = testFlightURL.map { UIApplication.shared.canOpenURL($0) } ?? false
                let resultCode = isInstalled ? 1 : 0
                self.ko_callNativeActionResult(action: actionName, code: resultCode, actionId: actionId, extraData: nil)
            },
            "onPurchase": { [weak self] actionName, _ in
                self?.ko_callNativeActionResult(action: actionName, code: 1, actionId: actionId, extraData: nil)
            },
            "onCreateOrder": { [weak self] actionName, _ in
                guard let self = self else { return }
                KoAnalyticsManager.default.ko_ajCreateOrderEvent()
                self.ko_callNativeActionResult(action: actionName, code: 1, actionId: actionId, extraData: nil)
            }
        ]
        
        actionHandlers[action]?(action, param)
    }
    
    private func ko_showLoginMessage(_ message: String?) {
                
        let validationSteps: [(String?) -> Bool] = [
            { $0 != nil },
            { ($0?.isEmpty ?? true) == false }
        ]
        let isValid = validationSteps.allSatisfy { $0(message) }
        guard isValid, let validMsg = message else { return }
        
        let alertBuilder: (String) -> UIAlertController = { msgText in
            let controller = UIAlertController(title: nil, message: msgText, preferredStyle: .alert)
            let actionConfigs: [(String, UIAlertAction.Style)] = [
                ("OK".ko_localized, .default)
            ]
            actionConfigs
                .map { UIAlertAction(title: $0.0, style: $0.1) }
                .forEach { controller.addAction($0) }
            return controller
        }
        
        let alert = alertBuilder(validMsg)
        present(alert, animated: true)
    }
    
    /// 启动应用内购买流程
    private func ko_openInAppPurchase(data: [String: Any]) {
                
        let goodsCodeKey = "goodsCode"
        let goodsCodeValue = data[goodsCodeKey] as? String
        guard let goodsCode = goodsCodeValue else { return }
        
        KoOrderRepository.shared.ko_addLog = { [weak self] jsonString in
            guard let self = self else { return }
            
            let escapeRules: [(String, String)] = [
                ("\\", "\\\\"),
                ("\"", "\\\"")
            ]
            let escapedJson = escapeRules.reduce(jsonString) { result, rule in
                result.replacingOccurrences(of: rule.0, with: rule.1)
            }
            
            let scriptParts = [
                "iapLog(",
                "\"",
                escapedJson,
                "\"",
                ");"
            ]
            let scriptCode = scriptParts.joined()
            
            DispatchQueue.main.async {
                self.ko_evaluateJavaScript(scriptCode, completion: nil)
            }
        }
        
        var purchaseParams: [String: String] = [:]
        purchaseParams["goodsCode"] = goodsCode
        purchaseParams["payChannel"] = "IAP"
        let paySourceValue = data["paySource"] as? String
        purchaseParams["entry"] = paySourceValue ?? ""
        let invitationIdValue = data["invitationId"] as? String
        purchaseParams["source"] = invitationIdValue ?? ""
        
        SVProgressHUD.show()
        
        KoIAPService.shared.ko_startPurchase(data: purchaseParams) { [weak self] purchaseStatus, purchaseData in
            guard let self = self else { return }
            
            let statusHandlers: [String: (Any?) -> Void] = [
                "success": { dataValue in
                    SVProgressHUD.dismiss()
                    let orderDict = dataValue as? [String: Any]
                    orderDict.map { order in
                        self.ko_callNativeActionResult(
                            action: "iapSuccess",
                            code: 1,
                            actionId: "0",
                            extraData: order
                        )
                    }
                },
                "failed": { dataValue in
                    let errorMessage = dataValue as? String
                    let failureText = "Purchase failed"
                    let displayMessage = errorMessage.map { failureText + ": " + $0 } ?? failureText
                    SVProgressHUD.showInfo(withStatus: displayMessage)
                }
            ]
            
            statusHandlers[purchaseStatus]?(purchaseData)
            
            if statusHandlers[purchaseStatus] == nil {
                SVProgressHUD.dismiss()
            }
        }
    }
    
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any], action: String, param: [String: Any]) {
                
        let resultValue = data["result"] as? Bool
        let loginSuccess = (resultValue == true)
        
        if loginSuccess {
            let configJson = self.ko_viewModel.ko_loginConfigJson()
            let escapeRules: [(String, String)] = [
                ("\\", "\\\\"),
                ("\"", "\\\"")
            ]
            let escapedJson = escapeRules.reduce(configJson) { result, rule in
                result.replacingOccurrences(of: rule.0, with: rule.1)
            }
            
            let scriptParts = ["backgroundLoginSuccess(", "\"", escapedJson, "\"", ");"]
            let scriptCode = scriptParts.joined()
            self.ko_evaluateJavaScript(scriptCode, completion: nil)
            
            let toCKey = "toC"
            UserDefaults.standard.removeObject(forKey: toCKey)
            
            let delaySeconds = 1.0
            DispatchQueue.main.asyncAfter(deadline: .now() + delaySeconds) { [weak self] in
                guard let self = self else { return }
                let actionIdKey = "actionId"
                let actionIdValue = param[actionIdKey] as? String
                let actionId = actionIdValue ?? ""
                self.ko_callNativeActionResult(action: action, code: 1, actionId: actionId)
            }
        } else {
            ko_isNetworkAvailable { [weak self] networkAvailable in
                guard let self = self else { return }
                
                if networkAvailable {
                    let messageText = data["msg"] as? String
                    let hasMessage = (messageText?.count ?? 0) > 0
                    if hasMessage, let msg = messageText {
                        self.ko_showLoginMessage(msg)
                    } else {
                        let noConnectionText = "No Internet Connection".ko_localized
                        self.ko_showLoginMessage(noConnectionText)
                    }
                } else {
                    self.ko_showNetworkAlert()
                }
                
                DispatchQueue.main.async { [weak self] in
                    guard let self = self else { return }
                    let actionIdKey = "actionId"
                    let actionIdValue = param[actionIdKey] as? String
                    let actionId = actionIdValue ?? ""
                    self.ko_callNativeActionResult(action: action, code: 0, actionId: actionId)
                }
            }
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
                
        let alertTitle = "No Network Connection".ko_localized
        let alertMessage = "No network connection. Please check your internet settings.".ko_localized
        let alertController = UIAlertController(
            title: alertTitle,
            message: alertMessage,
            preferredStyle: .alert
        )
        
        let actionConfigs: [(String, UIAlertAction.Style, ((UIAlertAction) -> Void)?)] = [
            ("Cancel".ko_localized, .cancel, nil),
            ("Open Settings".ko_localized, .default, { _ in
                let settingsURLString = UIApplication.openSettingsURLString
                let settingsURL = URL(string: settingsURLString)
                settingsURL.map { UIApplication.shared.open($0) }
            })
        ]
        
        actionConfigs
            .map { UIAlertAction(title: $0.0, style: $0.1, handler: $0.2) }
            .forEach { alertController.addAction($0) }
        
        present(alertController, animated: true)
    }
    
    /// 检查网络可用性
    func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
                
        let monitor = NWPathMonitor()
        let queueLabel = ""
        let workQueue = DispatchQueue(label: queueLabel)
        
        let statusMappings: [NWPath.Status: Bool] = [
            .satisfied: true,
            .requiresConnection: false,
            .unsatisfied: false
        ]
        
        let pathHandler: (NWPath) -> Void = { path in
            let pathStatus = path.status
            let isAvailable = statusMappings[pathStatus] ?? false
            
            let asyncCompletion: () -> Void = {
                completion(isAvailable)
            }
            DispatchQueue.main.async(execute: asyncCompletion)
            
            monitor.cancel()
        }
        
        monitor.pathUpdateHandler = pathHandler
        monitor.start(queue: workQueue)
    }
    
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
                
        let loginValue: String? = nil
        
        let responseProcessor: ([String: Any]) -> Void = { [weak self] responseData in
            guard let self = self else { return }
            self.ko_handleLoginResp(responseData, action: action, param: param)
        }
        
        KoAPIClient.ko_manualLogin(value: loginValue) { responseProcessor($0) }
    }
    
    // 通知发送
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
                
        let notificationCenter = UNUserNotificationCenter.current()
        let authOptions: UNAuthorizationOptions = [.alert, .sound]
        
        notificationCenter.requestAuthorization(options: authOptions) { [weak self] isGranted, authError in
            guard let self = self else { return }
            
            let hasError = (authError != nil)
            let authorizationFailed = !isGranted || hasError
            if authorizationFailed {
                self.ko_callNativeActionResult(action: "sendLocalNotification", code: 0, actionId: actionId)
                return
            }
            
            let notificationContent = UNMutableNotificationContent()
            notificationContent.title = title
            notificationContent.body = content
            let payloadKey = "payload"
            notificationContent.userInfo = [payloadKey: payload]
            
            let triggerInterval = 1.0
            let notificationTrigger = UNTimeIntervalNotificationTrigger(
                timeInterval: triggerInterval,
                repeats: false
            )
            let requestIdentifier = UUID().uuidString
            let notificationRequest = UNNotificationRequest(
                identifier: requestIdentifier,
                content: notificationContent,
                trigger: notificationTrigger
            )
            
            notificationCenter.add(notificationRequest) { [weak self] addError in
                guard let self = self else { return }
                var extraData: [String: Any]? = nil
                if let error = addError {
                    let errorKey = "error"
                    extraData = [errorKey: error.localizedDescription]
                }
                let resultCode = (addError == nil) ? 1 : 0
                self.ko_callNativeActionResult(
                    action: "sendLocalNotification",
                    code: resultCode,
                    actionId: actionId,
                    extraData: extraData
                )
            }
        }
    }
    
    func ko_getKeyWindowRootViewController() -> UIViewController? {
                
        let ios13Version = 13.0
        let currentVersion = ProcessInfo.processInfo.operatingSystemVersion.majorVersion
        let supportsScenes = currentVersion >= Int(ios13Version)
        
        if supportsScenes {
            let connectedScenes = UIApplication.shared.connectedScenes
            let windowScenes = connectedScenes.compactMap { $0 as? UIWindowScene }
            let allWindows = windowScenes.flatMap { $0.windows }
            let keyWindow = allWindows.first(where: { $0.isKeyWindow })
            let rootVC = keyWindow?.rootViewController
            if let viewController = rootVC {
                return viewController
            }
        }
        
        let legacyKeyWindow = UIApplication.shared.keyWindow
        return legacyKeyWindow?.rootViewController
    }
    
    /// 通用保存到备忘录
    func ko_shareToNotes(text: String, actionId: String) {
                
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            
            let shareItems = [text]
            let activityController = UIActivityViewController(
                activityItems: shareItems,
                applicationActivities: nil
            )
            
            activityController.completionWithItemsHandler = { [weak self] activityType, isCompleted, _, shareError in
                guard let self = self else { return }
                
                var resultCode = 0
                var extraData: [String: Any]? = nil
                
                let notesExtensionID = "com.apple.mobilenotes.SharingExtension"
                let isNotesShare = isCompleted && (activityType?.rawValue == notesExtensionID)
                if isNotesShare {
                    resultCode = 1
                } else if let error = shareError {
                    let errorKey = "error"
                    extraData = [errorKey: error.localizedDescription]
                }
                
                self.ko_callNativeActionResult(
                    action: "shareToNotes",
                    code: resultCode,
                    actionId: actionId,
                    extraData: extraData
                )
            }
            
            let topViewController = self.ko_getKeyWindowRootViewController()
            topViewController.map { $0.present(activityController, animated: true, completion: nil) }
        }
    }

    /// 通用回调 Flutter Web 方法
    func ko_callNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) {
                
        var resultDictionary: [String: Any] = [:]
        resultDictionary["code"] = code
        resultDictionary["actionId"] = actionId
        
        extraData.map { data in
            data.forEach { key, value in
                resultDictionary[key] = value
            }
        }
        
        var callbackDictionary: [String: Any] = [:]
        callbackDictionary["action"] = action
        callbackDictionary["result"] = resultDictionary
        
        let serializedData = try? JSONSerialization.data(withJSONObject: callbackDictionary)
        let jsonStringValue = serializedData.flatMap { String(data: $0, encoding: .utf8) }
        guard let jsonString = jsonStringValue else { return }
        
        let escapeMappings: [(String, String)] = [
            ("\\", "\\\\"),
            ("\"", "\\\""),
            ("'", "\\'"),
            ("\n", "\\n")
        ]
        let escapedString = escapeMappings.reduce(jsonString) { result, mapping in
            result.replacingOccurrences(of: mapping.0, with: mapping.1)
        }
        
        let jsParts = [
            "onNativeActionResult(",
            "\"",
            escapedString,
            "\"",
            ");"
        ]
        let jsCode = jsParts.joined()
        
        DispatchQueue.main.async { [weak self] in
            self?.ko_evaluateJavaScript(jsCode, completion: nil)
        }
    }

    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
                
        let filterName = "CIQRCodeGenerator"
        let qrFilter = CIFilter(name: filterName)
        guard let filter = qrFilter else {
            ko_callNativeActionResult(action: "saveImage", code: 0, actionId: actionId)
            return
        }
        
        let urlData = Data(qrUrl.utf8)
        let inputMessageKey = "inputMessage"
        filter.setValue(urlData, forKey: inputMessageKey)
        let correctionLevel = "M"
        let correctionLevelKey = "inputCorrectionLevel"
        filter.setValue(correctionLevel, forKey: correctionLevelKey)
        
        let generatedImage = filter.outputImage
        guard let outputImage = generatedImage else {
            ko_callNativeActionResult(action: "saveImage", code: 0, actionId: actionId)
            return
        }
        
        let imageWidth = outputImage.extent.size.width
        let imageHeight = outputImage.extent.size.height
        let scaleFactorX = width / imageWidth
        let scaleFactorY = width / imageHeight
        let scaleTransform = CGAffineTransform(scaleX: scaleFactorX, y: scaleFactorY)
        let scaledImage = outputImage.transformed(by: scaleTransform)
        let qrImage = UIImage(ciImage: scaledImage)
        
        let marginRatio = 0.3
        let margin = width * CGFloat(marginRatio)
        let textHeight: CGFloat = 50
        let marginCount = 3
        let totalHeight = width + textHeight + margin * CGFloat(marginCount)
        let canvasWidth = width + margin * 2
        let canvasSize = CGSize(width: canvasWidth, height: totalHeight)
        
        let imageRenderer = UIGraphicsImageRenderer(size: canvasSize)
        let composedImage = imageRenderer.image { rendererContext in
            let context = rendererContext.cgContext
            UIColor.white.setFill()
            let fullRect = CGRect(origin: .zero, size: canvasSize)
            context.fill(fullRect)
            
            let qrRect = CGRect(x: margin, y: margin, width: width, height: width)
            qrImage.draw(in: qrRect)
            
            let textParagraph = NSMutableParagraphStyle()
            textParagraph.alignment = .center
            let fontSize: CGFloat = 30
            let textAttributes: [NSAttributedString.Key: Any] = [
                .font: UIFont.boldSystemFont(ofSize: fontSize),
                .foregroundColor: UIColor.black,
                .paragraphStyle: textParagraph
            ]
            let textOffset: CGFloat = 60
            let textY = width + margin + textOffset
            let textRect = CGRect(x: margin, y: textY, width: width, height: textHeight)
            (text as NSString).draw(in: textRect, withAttributes: textAttributes)
        }
        
        let bundleInfo = Bundle.main.infoDictionary
        let displayNameKey = "CFBundleDisplayName"
        let albumNameValue = bundleInfo?[displayNameKey] as? String
        let albumName = albumNameValue ?? ""
        
        PHPhotoLibrary.requestAuthorization { [weak self] authStatus in
            guard let self = self else { return }
            
            let ios14Version = 14.0
            let currentVersion = ProcessInfo.processInfo.operatingSystemVersion.majorVersion
            let supportsLimited = currentVersion >= Int(ios14Version)
            
            let isAuthorized = (authStatus == .authorized)
            var isLimited = false
            if #available(iOS 14, *) {
                isLimited = supportsLimited && (authStatus == .limited)
            } else {
                // Fallback on earlier versions
            }
            let hasPermission = isAuthorized || isLimited
            
            guard hasPermission else {
                let errorKey = "error"
                let errorMessage = "Album access denied"
                let errorExtra: [String: Any] = [errorKey: errorMessage]
                self.ko_callNativeActionResult(
                    action: "saveImage",
                    code: 0,
                    actionId: actionId,
                    extraData: errorExtra
                )
                return
            }
            
            var targetAlbum: PHAssetCollection? = nil
            
            let fetchOptions: PHFetchOptions? = nil
            let albumCollections = PHAssetCollection.fetchAssetCollections(
                with: .album,
                subtype: .albumRegular,
                options: fetchOptions
            )
            albumCollections.enumerateObjects { collection, _, stopPointer in
                let collectionTitle = collection.localizedTitle
                if collectionTitle == albumName {
                    targetAlbum = collection
                    stopPointer.pointee = true
                }
            }
            
            if targetAlbum == nil {
                var createdPlaceholder: PHObjectPlaceholder?
                do {
                    try PHPhotoLibrary.shared().performChangesAndWait {
                        let createRequest = PHAssetCollectionChangeRequest.creationRequestForAssetCollection(withTitle: albumName)
                        createdPlaceholder = createRequest.placeholderForCreatedAssetCollection
                    }
                } catch {
                }
                if let placeholder = createdPlaceholder {
                    let identifier = placeholder.localIdentifier
                    let identifiers = [identifier]
                    let fetchOptions: PHFetchOptions? = nil
                    let fetchedCollections = PHAssetCollection.fetchAssetCollections(
                        withLocalIdentifiers: identifiers,
                        options: fetchOptions
                    )
                    targetAlbum = fetchedCollections.firstObject
                }
            }
            
            PHPhotoLibrary.shared().performChanges({
                let assetRequest = PHAssetChangeRequest.creationRequestForAsset(from: composedImage)
                if let album = targetAlbum,
                   let albumRequest = PHAssetCollectionChangeRequest(for: album),
                   let assetPlaceholder = assetRequest.placeholderForCreatedAsset {
                    albumRequest.addAssets([assetPlaceholder] as NSArray)
                }
            }) { [weak self] isSuccess, saveError in
                guard let self = self else { return }
                var extraData: [String: Any]? = nil
                if let error = saveError {
                    let errorKey = "error"
                    extraData = [errorKey: error.localizedDescription]
                }
                let resultCode = isSuccess ? 1 : 0
                self.ko_callNativeActionResult(
                    action: "saveImage",
                    code: resultCode,
                    actionId: actionId,
                    extraData: extraData
                )
            }
        }
    }
}

extension KoWebViewController: UNUserNotificationCenterDelegate {

    func userNotificationCenter(_ center: UNUserNotificationCenter,
                                didReceive response: UNNotificationResponse,
                                withCompletionHandler completionHandler: @escaping () -> Void) {
        let userInfo = response.notification.request.content.userInfo as? [String: Any]
        ko_callNativeActionResult(
            action: "clickLocalNotification",
            code: 1,
            actionId: "0",
            extraData: userInfo
        )
        completionHandler()
    }
}

