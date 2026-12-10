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
    }
    
    /// 创建并配置WebView的用户内容控制器
    func ko_createUserContentController(_ delegate: WKScriptMessageHandler) -> WKUserContentController {
        let userContentController = WKUserContentController()
        // 添加初始配置脚本
        let configScript = self.ko_createConfigScript()
        userContentController.addUserScript(configScript)
        // 添加安全区脚本
        let safeAreaScript = self.ko_createSafeAreaScript()
        userContentController.addUserScript(safeAreaScript)
        // 添加logo脚本
        if let logoScript = self.ko_createLogoScript() {
            userContentController.addUserScript(logoScript)
        }
        // 添加消息处理器
        ko_messageHandlers.forEach {
            userContentController.add(KoWeakScriptMessageHandler(delegate: delegate), name: $0)
        }
        return userContentController
    }
    
    /// 创建应用配置脚本注入到WebView
    fileprivate func ko_createConfigScript() -> WKUserScript {
        let jsonString = self.ko_loginConfigJson()
        let script = String(format: "window.appConfigOptions = %@;", jsonString)
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    /// 创建安全区域脚本注入到WebView
    fileprivate func ko_createSafeAreaScript() -> WKUserScript {
        let safeAreaInsets = UIApplication.shared.windows.first?.safeAreaInsets
        var source = "window.safeAreaInsets = { ";
        source = source + String(format: "top: %@, ", String(format: "%.0f", safeAreaInsets?.top ?? 0))
        source = source + String(format: "bottom: %@, ", String(format: "%.0f", safeAreaInsets?.bottom ?? 0))
        source = source + String(format: "left: %@, ", String(format: "%.0f", safeAreaInsets?.left ?? 0))
        source = source + String(format: "right: %@ ", String(format: "%.0f", safeAreaInsets?.right ?? 0))
        source += "};"
        return WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    /// 创建Logo脚本注入到WebView
    fileprivate func ko_createLogoScript() -> WKUserScript? {
        guard let image = UIImage(named: KoApp.default.ko_roundLogoName),
              let imageData = image.jpegData(compressionQuality: 0.2) else {
            return nil
        }
        
        let base64String = "data:image/jpeg;base64," + imageData.base64EncodedString()
        let script = String(format: "window.appIconBase64 = '%@';", base64String)
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    fileprivate var ko_messageHandlers: [String] {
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
    
    /// 生成登录配置JSON字符串
    func ko_loginConfigJson() -> String {
        var data: [String: Any] = [:]
        data["http_headers"] = KoAPIClient.ko_baseHeaders()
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
    }
    
    /// 获取WebView初始加载URL
    func ko_getInitialURL() -> URL {
        var url: String
        if let u = KoApp.default.ko_webIndexUrl, let _ = URL(string: u) { // 策略自定义web url
            url = u
        } else {
            url = KoApp.default.ko_appWebUrl
        }
        url = url + String(format: "?t=%.0f", Date().timeIntervalSince1970)
        return URL(string: url)!
    }
    
    /// 记录购买事件到分析平台
    func ko_logPurchase(data: [String: Any]) {
        guard let paidAmount = data["paidAmount"] as? Double, let paidCurrency = data["paidCurrency"] as? String else {
            return
        }
        KoAnalyticsManager.default.ko_trackPurchase(amount: paidAmount, currency: paidCurrency)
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
        UIApplication.shared.isIdleTimerDisabled = true;
        view.backgroundColor = .black
        
        let config = KoWebConfiguration.ko_config()
        config.userContentController = ko_viewModel.ko_createUserContentController(self)
        ko_webView = KoWebView(frame: .zero, configuration: config)
        ko_webView.backgroundColor = .clear
        ko_webView.layer.shouldRasterize = false
        ko_webView.navigationDelegate = self
        ko_webView.uiDelegate = self
        if #available(iOS 13.0, *) {
            ko_webView.scrollView.automaticallyAdjustsScrollIndicatorInsets = false
        } else {
            // Fallback on earlier versions
        }
        ko_webView.scrollView.contentInsetAdjustmentBehavior = .never
        ko_webView.scrollView.showsVerticalScrollIndicator = false
        ko_webView.scrollView.showsHorizontalScrollIndicator = false
        ko_webView.scrollView.bounces = false
        ko_webView.scrollView.alwaysBounceVertical = false
        ko_webView.scrollView.panGestureRecognizer.cancelsTouchesInView = false
        ko_webView.scrollView.delaysContentTouches = false
        ko_webView.scrollView.isScrollEnabled = false
        ko_webView.scrollView.keyboardDismissMode = .none
        ko_webView.scrollView.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
        ko_webView.allowsLinkPreview = false
        ko_webView.allowsBackForwardNavigationGestures = false
        ko_webView.load(URLRequest(url: ko_viewModel.ko_getInitialURL()))
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
        
        ko_launchView = UIImageView(image: ko_imageWithName(name: KoApp.default.ko_bStartupBgName))
        ko_launchView!.contentMode = .scaleAspectFill
        ko_launchView!.frame = UIScreen.main.bounds
        view.addSubview(ko_launchView!)
        
        ko_progressView = KoProgressView(frame: .zero)
        ko_progressView?.backgroundColor = .clear
        view.addSubview(ko_progressView!)
        ko_progressView!.snp.makeConstraints { make in
            make.bottom.equalTo(view.safeAreaLayoutGuide).inset(60)
            make.height.equalTo(30)
            make.leading.trailing.equalToSuperview().inset(40)
        }
        
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)
        
        ko_edgePanGesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        ko_edgePanGesture!.edges = .left
        ko_edgePanGesture!.isEnabled = false
        ko_webView.addGestureRecognizer(ko_edgePanGesture!)
    }
    
    /// 加载和解密图片资源
    fileprivate func ko_imageWithName(name: String) -> UIImage? {
        let imageName = name
        guard let path = Bundle.main.path(forResource: imageName, ofType: nil),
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
    }
    
    /// 处理屏幕边缘手势
    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        if recognizer.state == .ended {
            ko_evaluateJavaScript("newTppClose();", completion: nil)
        }
    }
    
    /// 更新边缘手势识别器状态
    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        if enable {
            ko_edgePanGesture?.edges = type ? .left : .right
            ko_edgePanGesture?.isEnabled = true
        } else {
            ko_edgePanGesture?.isEnabled = false
        }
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
        let selectorString = "evaluateJavaScript:completionHandler:"
        let selector = NSSelectorFromString(selectorString)
        if ko_webView.responds(to: selector), let imp = ko_webView.method(for: selector) {
            typealias FuncType = @convention(c) (AnyObject, Selector, String, @escaping (Any?, Error?) -> Void) -> Void
            let function = unsafeBitCast(imp, to: FuncType.self)
            function(ko_webView, selector, script) { result, error in
                if let c = completion {
                    c()
                }
            }
        }
    }
}

extension KoWebViewController {
    /// 设置系统通知监听
    fileprivate func ko_setupNotifications() {
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_notifyScreenshotTaken),
            name: UIApplication.userDidTakeScreenshotNotification,
            object: nil
        )
        
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_notifyScreenRecordingChanged),
            name: UIScreen.capturedDidChangeNotification,
            object: nil
        )
        
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_handleAppBecomeActive),
            name: UIApplication.didBecomeActiveNotification,
            object: nil
        )
        
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_handleAppEnterBackground),
            name: UIApplication.didEnterBackgroundNotification,
            object: nil
        )
        
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_handleKeyboardNotification(_:)),
            name: UIResponder.keyboardWillChangeFrameNotification,
            object: nil
        )
        
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(ko_onBindInviteCode(_:)),
            name: Notification.Name(rawValue: "BindInviteCodeNotification"),
            object: nil
        )
    }
    
    @objc func ko_onBindInviteCode(_ n: NSNotification) {
        if let info = n.userInfo as? Dictionary<String, Any> {
            ko_handleBind(info)
        }
    }
    
    func ko_handleBind(_ info: [String: Any]) {
        if let data = try? JSONSerialization.data(withJSONObject: info, options: []), let jsonString = String(data: data, encoding: .utf8) {
            let safeString = jsonString
                    .replacingOccurrences(of: "\\", with: "\\\\")
                    .replacingOccurrences(of: "'", with: "\\'")
                    .replacingOccurrences(of: "\n", with: "\\n")
            let js = String(format: "inviteCodeBindResult('%@');", safeString)
            if ko_didMoveToMain {
                ko_evaluateJavaScript(js, completion: nil)
            } else {
                ko_jsWhenMoveToMain = js
            }
        }
    }
    
    /// 处理应用变为活跃状态
    @objc func ko_handleAppBecomeActive() {
        UIApplication.shared.isIdleTimerDisabled = true
        ko_evaluateJavaScript("window.dispatchEvent( new CustomEvent( 'AppLifecycleState', { detail: {result: 'resumed'}} ) )", completion: nil)
    }
    
    /// 处理应用进入后台状态
    @objc func ko_handleAppEnterBackground() {
        ko_evaluateJavaScript("window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: 'paused'}}));", completion: nil)
    }
    
    /// 处理截屏事件
    @objc func ko_notifyScreenshotTaken() {
        ko_evaluateJavaScript("window.dispatchEvent( new CustomEvent( 'onScreenShot', { detail: JSON.stringify({ data: true }) } ) );", completion: nil)
    }
    
    /// 处理屏幕录制状态变化
    @objc func ko_notifyScreenRecordingChanged() {
        let isRecording = UIScreen.main.isCaptured
        ko_evaluateJavaScript(String(format: "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: %@ }) } ) )", String(describing: isRecording)), completion: nil)
    }
    
    /// 处理键盘显示/隐藏通知
    @objc func ko_handleKeyboardNotification(_ notification: Notification) {
        guard
            let userInfo = notification.userInfo,
            let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
            let window = UIApplication.shared.windows.first,
            let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double
        else { return }
        let height = window.frame.height - endFrame.origin.y
        ko_webView.scrollView.setContentOffset(.zero, animated: false)
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + (height == 0 ? 0.1 : 0)) { [weak self] in
            guard let self = self else {
                return
            }
            let js = String(format: "window.dispatchEvent(new CustomEvent('KeyboardInset', { detail: { height: %@, duration: %@ } }));", String(describing: height), String(describing: height == 0 ? 0 : duration))
            self.ko_evaluateJavaScript(js, completion: nil)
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
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate, let rootVC = appDelegate.window?.rootViewController as? UINavigationController else {
            return
        }
        let vc = KoSimpleWebViewController()
        vc.ko_url = data["url"] != nil ? URL(string: data["url"]!) : nil
        vc.ko_prefersNavigationBarHidden = data["show"] != "1"
        vc.title = data["title"] ?? ""
        rootVC.pushViewController(vc, animated: true)
    }
    
    /// 展示Safari浏览器控制器
    func ko_presentSafariViewController(with url: URL) {
        present(SFSafariViewController(url: url), animated: true)
    }
    
    /// 打开外部URL
    func ko_openExternalURL(_ url: URL) {
        UIApplication.shared.open(url, options: [:], completionHandler: nil)
    }
    
    /// 打开应用设置页面
    func ko_presentAppSettings() {
        if let url = URL(string: UIApplication.openSettingsURLString) {
            UIApplication.shared.open(url)
        }
    }
    
    /// 展示应用商店评价页面
    func ko_presentAppStoreReview() {
        if #available(iOS 14.0, *) {
            if let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene {
                SKStoreReviewController.requestReview(in: scene)
            }
        } else {
            if let url = URL(string: String(format: "https://apps.apple.com/app/id%@?action=write-review", KoApp.default.ko_appId)) {
                UIApplication.shared.open(url, options: [:], completionHandler: nil)
            }
        }
    }
    
    /// 切换到登录界面
    func ko_switchToLoginScreen() {
        KoApp.default.ko_clearLoginData()
        ko_webView.navigationDelegate = nil
        ko_webView.uiDelegate = nil
        if let appdelegate = UIApplication.shared.delegate as? AppDelegate {
            appdelegate.changeRootViewController()
        }
    }
}

extension KoWebViewController {
    /// 处理JavaScript消息事件
    func ko_handleScriptMessage(_ name: String, _ body: Any) {
        switch name {
        case "EnableEdgePan":
            guard let dict = body as? [String: Any],
                  let enable = dict["enable"] as? String,
                  let isLeftEdge = dict["left"] as? String else {
                return
            }
            ko_updateEdgePanGesture(enable: enable == "1", type: isLeftEdge == "1")
            if enable == "1" {
                self.ko_evaluateJavaScript("HttpTool.NativeToJs('recharge')", completion: nil)
            }
        case "DidMoveToMainPage":
            ko_progressView?.ko_setProgress(1)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
                guard let self = self, let launch = ko_launchView, ko_launchView?.superview != nil else {
                    return
                }
                UIView.transition(
                    from: launch,
                    to: self.ko_webView,
                    duration: 0.1,
                    options: [.transitionCrossDissolve, .curveEaseInOut]) { _ in
                    self.ko_launchView?.removeFromSuperview()
                    self.ko_progressView?.removeFromSuperview()
                    self.ko_launchView = nil
                    self.ko_progressView = nil
                }
            }
            ko_didMoveToMain = true
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
                if self == nil {
                    return
                }
                if let js = self?.ko_jsWhenMoveToMain {
                    self?.ko_jsWhenMoveToMain = nil
                    self?.ko_evaluateJavaScript(js, completion: nil)
                }
            }
        case "newTppClose":
            ko_evaluateJavaScript("newTppClose();", completion: nil)
        case "openVipService":
            ko_evaluateJavaScript("openVipService();", completion: nil)
        case "recharge":
            ko_evaluateJavaScript("recharge();", completion: nil)
        case "Logout":
            ko_switchToLoginScreen()
        case "OpenAppBrowser":
            if let urlStr = body as? String, let url = URL(string: urlStr) {
                ko_presentSafariViewController(with: url)
            }
        case "OpenLink":
            if let urlStr = body as? String, let url = URL(string: urlStr) {
                ko_openExternalURL(url)
            }
        case "LogPurchase":
            guard let dictionary = body as? [String: Any] else {
                return
            }
            ko_viewModel.ko_logPurchase(data: dictionary)
        case "OpenAppStoreReview":
            ko_presentAppStoreReview()
        case "OpenAppSettings":
            ko_presentAppSettings()
        case "OpenInternalWeb":
            if let dictionary = body as? [String: String] {
                ko_navigateToSimpleWeb(data: dictionary)
            }
        case "UpdateLanguage":
            if let lang = body as? String {
                KoLanguageManager.default.ko_setLanguageCode(lang)
            }
        case "CallNativeAction":
            guard let jsonString = body as? String,
                  let data = jsonString.data(using: .utf8),
                  let dict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let action = dict["action"] as? String,
                  let param = dict["param"] as? [String: Any]
            else {
                break
            }
            ko_handleWebAction(action, param)
        case "OpenAppPurchase":
            if let dictionary = body as? [String: Any] {
                ko_openInAppPurchase(data: dictionary)
            }
        default:
            break
        }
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
        guard let actionId = param["actionId"] as? String else {
            return
        }
        switch action {
        case "saveImage":
            guard let width = param["width"] as? CGFloat,
                  let qrUrl = param["qrUrl"] as? String,
                  let text = param["text"] as? String
            else { break }
            ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
            
        case "shareToNotes":
            guard let text = param["text"] as? String else {
                break
            }
            ko_shareToNotes(text: text, actionId: actionId)
        case "sendLocalNotification":
            guard let title = param["title"] as? String,
                  let content = param["content"] as? String,
                  let payload = param["payload"] as? String else {
                ko_callNativeActionResult(action: action, code: 0, actionId: actionId, extraData: ["error": "Invalid parameters"])
                return
            }
            ko_sendLocalNotification(title: title, content: content, payload: payload, actionId: actionId)
        case "silenceLogin":
            ko_handleSilenceLogin(action, param)
        case "toCLogout":
            UserDefaults.standard.set(true, forKey: "toC")
            KoApp.default.ko_clearLoginData()
        case "isTestFlightInstalled":
            var installed = false
            if let url = URL(string: "itms-beta://") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            ko_callNativeActionResult(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
        case "onPurchase":
            ko_callNativeActionResult(action: action, code: 1, actionId: actionId, extraData: nil)
        case "onCreateOrder":
            KoAnalyticsManager.default.ko_ajCreateOrderEvent()
            ko_callNativeActionResult(action: action, code: 1, actionId: actionId, extraData: nil)
        default:
            break
        }
    }
    
    private func ko_showLoginMessage(_ message: String?) {
        guard let msg = message, !msg.isEmpty else { return }
        
        let alert = UIAlertController(title: nil, message: msg, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK".ko_localized, style: .default))
        present(alert, animated: true)
    }
    
    /// 启动应用内购买流程
    private func ko_openInAppPurchase(data: [String: Any]) {
        guard let goodsCode = data["goodsCode"] as? String else {
            return
        }
        
        KoOrderRepository.shared.ko_addLog = { [weak self] json in
            guard let self = self else {
                return
            }
            let escapedJsonString = json.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\"")
            let successScript = String(
                format: "iapLog(" +
                "\"%@\"" + ");",
                escapedJsonString
            )
            DispatchQueue.main.async {
                self.ko_evaluateJavaScript(successScript, completion: nil)
            }
        }
        
        var param: [String: String] = [:]
        param["goodsCode"] = goodsCode
        param["payChannel"] = "IAP"
        param["entry"] = (data["paySource"] as? String ?? "")
        param["source"] = (data["invitationId"] as? String ?? "")
        SVProgressHUD.show()
        KoIAPService.shared.ko_startPurchase(data: param) { [weak self] status, data in
            guard let self = self else {
                return
            }
            switch status {
            case "success":
                SVProgressHUD.dismiss()
                if let order = data as? [String: Any] {
                    self.ko_callNativeActionResult(
                        action: "iapSuccess",
                        code: 1,
                        actionId: "0",
                        extraData: order
                    )
                }
            case "failed":
                if let message = data as? String {
                    SVProgressHUD.showInfo(withStatus: "Purchase failed: " + message)
                } else {
                    SVProgressHUD.showInfo(withStatus: "Purchase failed".ko_localized)
                }
            default:
                SVProgressHUD.dismiss()
            }
        }
    }
    
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any], action: String, param: [String: Any]) {
        if let res = data["result"] as? Bool, res == true {
            let json = self.ko_viewModel.ko_loginConfigJson()
            let escapedJsonString = json.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\"")
            let successScript = String(
                format: "backgroundLoginSuccess(" +
                "\"%@\""
                + ");",
                escapedJsonString
            )
            self.ko_evaluateJavaScript(successScript, completion: nil)
            UserDefaults.standard.removeObject(forKey: "toC")
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                self.ko_callNativeActionResult(action: action, code: 1, actionId: (param["actionId"] as? String) ?? "")
            }
        } else {
            ko_isNetworkAvailable { [weak self] available in
                guard let self = self else {
                    return
                }
                if available {
                    if let msg = data["msg"] as? String, msg.count > 0 {
                        if msg.count > 0 {
                            self.ko_showLoginMessage(msg)
                        } else {
                            self.ko_showLoginMessage("No Internet Connection".ko_localized)
                        }
                    }
                } else {
                    self.ko_showNetworkAlert()
                }
                DispatchQueue.main.async {
                    self.ko_callNativeActionResult(action: action, code: 0, actionId: (param["actionId"] as? String) ?? "")
                }
            }
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        let alert = UIAlertController(title: "No Network Connection".ko_localized,
                                      message: "No network connection. Please check your internet settings.".ko_localized,
                                      preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "Cancel".ko_localized, style: .cancel))
        alert.addAction(UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            if let settingsURL = URL(string: UIApplication.openSettingsURLString) {
                UIApplication.shared.open(settingsURL)
            }
        })
        present(alert, animated: true)
    }
    
    /// 检查网络可用性
    func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        let monitor = NWPathMonitor()
        let queue = DispatchQueue(label: "")
        
        monitor.pathUpdateHandler = { path in
            DispatchQueue.main.async {
                if path.status == .satisfied {
                    completion(true)
                } else {
                    completion(false)
                }
            }
            monitor.cancel()
        }
        
        monitor.start(queue: queue)
    }
    
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
        KoAPIClient.ko_manualLogin(value: nil) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data, action: action, param: param)
        }
    }
    
    // 通知发送
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { granted, error in
            if !granted || error != nil {
                self.ko_callNativeActionResult(action: "sendLocalNotification", code: 0, actionId: actionId)
                return
            }
            
            let contentObj = UNMutableNotificationContent()
            contentObj.title = title
            contentObj.body = content
            contentObj.userInfo = ["payload": payload]
            
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)
            let request = UNNotificationRequest(identifier: UUID().uuidString, content: contentObj, trigger: trigger)
            
            center.add(request) { error in
                var extra: [String: Any]? = nil
                if let error = error {
                    extra = ["error": error.localizedDescription]
                }
                self.ko_callNativeActionResult(
                    action: "sendLocalNotification",
                    code: error == nil ? 1 : 0,
                    actionId: actionId,
                    extraData: extra
                )
            }
        }
    }
    
    func ko_getKeyWindowRootViewController() -> UIViewController? {
        if #available(iOS 13.0, *) {
            if let sceneRoot = UIApplication.shared.connectedScenes
                .compactMap({ $0 as? UIWindowScene })
                .flatMap({ $0.windows })
                .first(where: { $0.isKeyWindow })?.rootViewController {
                return sceneRoot
            }
        }
        return UIApplication.shared.keyWindow?.rootViewController
    }
    
    /// 通用保存到备忘录
    func ko_shareToNotes(text: String, actionId: String) {
        DispatchQueue.main.async {
            let activityVC = UIActivityViewController(activityItems: [text], applicationActivities: nil)
            activityVC.completionWithItemsHandler = { activityType, completed, items, error in
                var code = 0
                var extra: [String: Any]? = nil
                if completed && activityType?.rawValue == "com.apple.mobilenotes.SharingExtension" {
                    code = 1
                } else if let error = error {
                    extra = ["error": error.localizedDescription]
                }

                self.ko_callNativeActionResult(action: "shareToNotes", code: code, actionId: actionId, extraData: extra)
            }

            if let topVC = self.ko_getKeyWindowRootViewController() {
                topVC.present(activityVC, animated: true, completion: nil)
            }
        }
    }

    /// 通用回调 Flutter Web 方法
    func ko_callNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) {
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
            return
        }
        
        let safeString = jsonString
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
            .replacingOccurrences(of: "'", with: "\\'")
            .replacingOccurrences(of: "\n", with: "\\n")
        
        let jsString = "onNativeActionResult("
        + "\""
        + safeString
        + "\""
        + ");"
        
        DispatchQueue.main.async {
            self.ko_evaluateJavaScript(jsString, completion: nil)
        }
    }

    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else {
            ko_callNativeActionResult(action: "saveImage", code: 0, actionId: actionId)
            return
        }
        
        let data = Data(qrUrl.utf8)
        filter.setValue(data, forKey: "inputMessage")
        filter.setValue(
            "M",
            forKey: "inputCorrectionLevel"
        )
        
        guard let outputImage = filter.outputImage else {
            ko_callNativeActionResult(action: "saveImage", code: 0, actionId: actionId)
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
            let textRect = CGRect(
                x: margin,
                y: width + margin + 60,
                width: width,
                height: textHeight
            )
            (text as NSString).draw(in: textRect, withAttributes: attrs)
        }
        
        let albumName: String = Bundle.main.infoDictionary?["CFBundleDisplayName"] as? String
        ?? ""

        PHPhotoLibrary.requestAuthorization { status in
            var authorized = false

            if #available(iOS 14, *) {
                authorized = (status == .authorized || status == .limited)
            } else {
                authorized = (status == .authorized)
            }
            guard authorized else {
                self.ko_callNativeActionResult(
                    action: "saveImage",
                    code: 0,
                    actionId: actionId,
                    extraData: [
                        "error":
                        "Album access denied"
                    ]
                )
                return
            }
            
            var album: PHAssetCollection? = nil
            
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
                var extra: [String: Any]? = nil
                if let error = error {
                    extra = ["error": error.localizedDescription]
                }
                self.ko_callNativeActionResult(
                    action: "saveImage",
                    code: success ? 1 : 0,
                    actionId: actionId,
                    extraData: extra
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

