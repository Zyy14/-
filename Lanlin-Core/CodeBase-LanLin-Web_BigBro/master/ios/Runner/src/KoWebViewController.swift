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
        KoIAPViewModel.default.ko_start()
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
    /// 功能：设置AF转化数据回调，当AF数据到达时触发转化检查
    /// 重构检查重点：回调时机和内存管理，是否可以简化状态管理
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
    /// 功能：当AF转化检查标志和页面加载都完成时，将AF数据序列化后传递给JavaScript
    /// 重构检查重点：5秒延迟的合理性，错误处理，状态重置逻辑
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
    /// 功能：注入配置脚本、安全区脚本、logo脚本，并设置消息处理器
    /// 重构检查重点：脚本注入顺序，消息处理器注册，是否可以模块化各个脚本创建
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
        // 拦截js的console.log
//#if DEBUG
//        let scriptSource = "(function() { var oldLog = console.log; console.log = function(message) { window.webkit.messageHandlers.consoleLog.postMessage(message); oldLog.apply(console, arguments); }; })();"
//        let userScript = WKUserScript(source: scriptSource, injectionTime: .atDocumentStart, forMainFrameOnly: false)
//        userContentController.addUserScript(userScript)
//        userContentController.add(KoWeakScriptMessageHandler(delegate: self), name: "consoleLog")
//#endif
        return userContentController
    }
    
    /// 创建应用配置脚本注入到WebView
    /// 功能：将登录配置数据序列化为JavaScript对象注入到window.appConfigOptions
    /// 重构检查重点：配置数据的组织方式，是否可以分离不同类型的配置
    fileprivate func ko_createConfigScript() -> WKUserScript {
        let jsonString = self.ko_loginConfigJson()
        let script = String(format: "window.appConfigOptions = %@;", jsonString)
        return WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }
    
    /// 创建安全区域脚本注入到WebView
    /// 功能：将设备安全区域信息注入到window.safeAreaInsets供JavaScript使用
    /// 重构检查重点：字符串拼接方式，获取安全区域的方法，是否需要动态更新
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
    /// 功能：将应用Logo转换为base64格式注入到window.appIconBase64供JavaScript使用
    /// 重构检查重点：图片压缩质量设置，base64编码性能，错误处理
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
        return [
            "Logout", "OpenAppBrowser", "OpenLink", "LogPurchase", "OpenAppPurchase",
            "OpenAppStoreReview", "OpenAppSettings", "UpdateCoins", "newTppClose",
            "openVipService", "recharge", "BackgroundLogin",
            "DidMoveToMainPage", "EnableEdgePan", "OpenInternalWeb"
        ]
    }
    
    /// 生成登录配置JSON字符串
    /// 功能：整合应用配置、用户信息、策略数据等为JavaScript可用的配置对象
    /// 重构检查重点：配置项的组织结构，强制解包的安全性，数据来源的合理性
    func ko_loginConfigJson() -> String {
        let data: [String: Any] = [
            "http_headers": KoAPIClient.ko_baseHeaders(),
            "appBaseUrl": [
                "app": KoApp.default.ko_app,
                "im": KoApp.default.ko_im,
                "log": KoApp.default.ko_log,
                "privacyLink": KoApp.default.ko_privacy,
                "termsLink": KoApp.default.ko_terms
            ],
            "appPackageInfo": [
                "lanId": Locale.current.languageCode ?? "en",
                "appName": ((Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String) ?? ((Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String) ?? "")),
                "packageName": KoApp.default.ko_pkg,
            ],
            "encConfigData": KoApp.default.ko_encConfig ?? [:],
            "strategyData": KoApp.default.ko_strategy ?? [:],
            "userInfo": KoApp.default.ko_user ?? [:],
            
            "appId": KoApp.default.ko_appId,
            "afKey": KoApp.default.ko_afKey,
            "reportSubheading": KoApp.default.ko_reportSubheading,
            "reportDescription": KoApp.default.ko_reportDescription,
            "afConversion": KoApp.default.ko_afConversion ?? [:], // af归因数据
            "takeOverThirdPayWeb": "1",
            "takeOverFilePreviewWeb": "1",
            "takeOverBannerWeb": "0"
        ]
        let jsonData = try! JSONSerialization.data(withJSONObject: data, options: .fragmentsAllowed)
        let jsonString = String(data: jsonData, encoding: .utf8)!
        return jsonString
    }
    
    /// 获取WebView初始加载URL
    /// 功能：根据策略配置选择自定义URL或默认URL，并添加时间戳参数
    /// 重构检查重点：URL选择逻辑，时间戳添加的必要性，强制解包的安全性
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
    
    /// 执行用户登出操作
    /// 功能：清除本地存储的登录数据
    /// 重构检查重点：是否需要额外的清理工作，UI状态重置
    func ko_logout() {
        KoApp.default.ko_clearLoginData()
    }
    
    /// 记录购买事件到分析平台
    /// 功能：从数据中提取购买金额和货币，发送到分析管理器
    /// 重构检查重点：数据验证，错误处理，分析事件的统一管理
    func ko_logPurchase(data: [String: Any]) {
        guard let paidAmount = data["paidAmount"] as? Double, let paidCurrency = data["paidCurrency"] as? String else {
            return
        }
        KoAnalyticsManager.default.ko_trackPurchase(amount: paidAmount, currency: paidCurrency)
    }
    
    /// 启动应用内购买流程
    /// 功能：解析购买参数，调用IAP管理器执行购买，处理购买结果反馈
    /// 重构检查重点：参数映射逻辑，购买状态处理，用户反馈方式
    func ko_openInAppPurchase(data: [String: Any]) {
        guard let goodsCode = data["goodsCode"] as? String else {
            return
        }
        let param = ["goodsCode": goodsCode,
                     "payChannel": "IAP",
                     "entry": (data["paySource"] as? String ?? ""),
                     "source": (data["invitationId"] as? String ?? "")]
        SVProgressHUD.show()
        KoIAPViewModel.default.ko_startPurchase(data: param) { status, data in
            switch status {
            case "started":
                break
            case "success":
                SVProgressHUD.showInfo(withStatus: "Purchase success")
            case "failed":
                if let message = data as? String {
                    SVProgressHUD.showInfo(withStatus: "Purchase failed: " + message)
                } else {
                    SVProgressHUD.showInfo(withStatus: "Purchase failed")
                }
            case "cancelled":
                SVProgressHUD.show()
            default:
                SVProgressHUD.show()
            }
        }
    }
    
    /// 执行后台登录操作
    /// 功能：调用手动登录接口，成功后向JavaScript传递更新的配置信息
    /// 重构检查重点：JSON转义处理，异步回调管理，错误传递
    func ko_backLogin(completion: @escaping (String?) -> Void) {
        KoAPIClient.ko_manualLogin { [weak self] data in
            guard let self = self else { return }
            if let res = data["result"] as? Bool, res == true {
                let json = ko_loginConfigJson()
                let escapedJsonString = json.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\"")
                let successScript = String(format: "backgroundLoginSuccess(\"%@\");", escapedJsonString)
                self.ko_onEvaluateJS?(successScript)
                completion(nil)
            } else {
                completion(data["msg"] as? String)
            }
        }
    }
}


class KoWebViewController: KoBaseViewController {
    var ko_webView: KoWebView!
    
    var ko_progressView: KoProgressView?
    
    var ko_launchView: UIImageView?
    
    fileprivate var ko_edgePanGesture: UIScreenEdgePanGestureRecognizer?
    
    fileprivate var ko_viewModel = KoWebViewViewModel()
    
    override func viewDidLoad() {
        super.viewDidLoad()
        
        navigationController?.setNavigationBarHidden(true, animated: false)
        ko_setupInitialUI()
        ko_setupNotifications()
        ko_viewModel.ko_onEvaluateJS = { [weak self] script in
            self?.ko_evaluateJavaScript(script, completion: nil)
        }
        ko_viewModel.ko_prepareConversion()
    }
    
    deinit {
        NotificationCenter.default.removeObserver(self)
        ko_webView.removeObserver(self, forKeyPath: "estimatedProgress")
        ko_webView.scrollView.removeObserver(self, forKeyPath: "contentOffset")
        ko_webView.configuration.userContentController.removeAllUserScripts()
        ko_webView.removeFromSuperview()
        ko_webView.stopLoading()
    }
    
    /// 初始化用户界面和组件
    /// 功能：设置WebView配置、启动页、进度条、手势识别等UI组件
    /// 重构检查重点：UI组件创建顺序，WebView配置项，KVO监听管理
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
//        #if DEBUG
//        if #available(iOS 16.4, *) {
//            ko_webView.isInspectable = true
//        }
//        #endif
        ko_webView.scrollView.automaticallyAdjustsScrollIndicatorInsets = false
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
    /// 功能：从包中加载图片，支持普通格式和简单加密的图片
    /// 重构检查重点：加密算法的安全性，文件格式检测，错误处理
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
    /// 功能：当边缘手势结束时，向JavaScript发送关闭第三方支付页面的指令
    /// 重构检查重点：手势状态判断，JavaScript交互的统一管理
    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        if recognizer.state == .ended {
            ko_evaluateJavaScript("newTppClose();", completion: nil)
        }
    }
    
    /// 更新边缘手势识别器状态
    /// 功能：根据参数启用/禁用边缘手势，设置手势边缘方向
    /// 重构检查重点：参数命名的清晰性，手势状态管理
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
    /// 功能：通过反射调用WebView的evaluateJavaScript方法执行脚本
    /// 重构检查重点：反射调用的必要性，错误处理，异步回调管理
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
    /// 功能：监听截屏、录屏、应用生命周期、键盘变化等系统事件
    /// 重构检查重点：通知的必要性，内存泄漏风险，事件处理的统一管理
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
    }
    
    /// 处理应用变为活跃状态
    /// 功能：向JavaScript发送应用生命周期事件，通知页面应用恢复活跃
    /// 重构检查重点：事件名称的统一性，数据格式的标准化
    @objc func ko_handleAppBecomeActive() {
        ko_evaluateJavaScript("window.dispatchEvent( new CustomEvent( 'AppLifecycleState', { detail: {result: 'resumed'}} ) )", completion: nil)
    }
    
    /// 处理应用进入后台状态
    /// 功能：向JavaScript发送应用生命周期事件，通知页面应用暂停
    /// 重构检查重点：事件名称的统一性，数据格式的标准化
    @objc func ko_handleAppEnterBackground() {
        ko_evaluateJavaScript("window.dispatchEvent(new CustomEvent('AppLifecycleState', { detail: {result: 'paused'}}));", completion: nil)
    }
    
    /// 处理截屏事件
    /// 功能：向JavaScript发送截屏事件，用于安全监控或用户行为跟踪
    /// 重构检查重点：事件名称的统一性，数据格式的标准化
    @objc func ko_notifyScreenshotTaken() {
        ko_evaluateJavaScript("window.dispatchEvent( new CustomEvent( 'onScreenShot', { detail: JSON.stringify({ data: true }) } ) );", completion: nil)
    }
    
    /// 处理屏幕录制状态变化
    /// 功能：监测屏幕录制状态变化，向JavaScript发送录制事件
    /// 重构检查重点：事件名称的统一性，数据格式的标准化
    @objc func ko_notifyScreenRecordingChanged() {
        let isRecording = UIScreen.main.isCaptured
        ko_evaluateJavaScript(String(format: "window.dispatchEvent( new CustomEvent( 'onCapture', { detail: JSON.stringify({ data: %@ }) } ) )", String(describing: isRecording)), completion: nil)
    }
    
    /// 处理键盘显示/隐藏通知
    /// 功能：监测键盘高度变化，重置滚动位置，向JavaScript发送键盘事件
    /// 重构检查重点：键盘高度计算，延迟时间的合理性，滚动位置重置的必要性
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
    
    @available(iOS 15.0, *)
    public func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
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
    /// 功能：创建并推入简单WebView控制器，用于显示内部网页
    /// 重构检查重点：导航控制器获取方式，参数解析逻辑，错误处理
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
    /// 功能：使用系统内置的Safari浏览器打开URL
    /// 重构检查重点：错误处理，用户体验优化
    func ko_presentSafariViewController(with url: URL) {
        present(SFSafariViewController(url: url), animated: true)
    }
    
    /// 打开外部URL
    /// 功能：使用系统默认应用打开URL
    /// 重构检查重点：错误处理，用户反馈
    func ko_openExternalURL(_ url: URL) {
        UIApplication.shared.open(url, options: [:], completionHandler: nil)
    }
    
    /// 打开应用设置页面
    /// 功能：跳转到系统设置中的应用设置页面
    /// 重构检查重点：错误处理，用户反馈
    func ko_presentAppSettings() {
        if let url = URL(string: UIApplication.openSettingsURLString) {
            UIApplication.shared.open(url)
        }
    }
    
    /// 展示应用商店评价页面
    /// 功能：根据系统版本使用内置评价或跳转到App Store评价页
    /// 重构检查重点：版本兼容性处理，错误处理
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
    /// 功能：将根视图控制器更换为登录界面
    /// 重构检查重点：AppDelegate获取方式，界面切换的安全性
    func ko_switchToLoginScreen() {
        if let appDelegate = UIApplication.shared.delegate as? AppDelegate {
            appDelegate.window?.rootViewController = KoLoginViewController()
        }
    }
}

extension KoWebViewController {
    /// 处理JavaScript消息事件
    /// 功能：根据消息名称分发处理不同的JavaScript调用请求
    /// 重构检查重点：消息分发逻辑，参数验证，错误处理，可考虑使用策略模式
    func ko_handleScriptMessage(_ name: String, _ body: Any) {
        switch name {
        case "EnableEdgePan":
            guard let dict = body as? [String: Any],
                  let enable = dict["enable"] as? Bool,
                  let isLeftEdge = dict["left"] as? Bool else {
                return
            }
            ko_updateEdgePanGesture(enable: enable, type: isLeftEdge)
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
        case "newTppClose":
            ko_evaluateJavaScript("newTppClose();", completion: nil)
        case "openVipService":
            ko_evaluateJavaScript("openVipService();", completion: nil)
        case "recharge":
            ko_evaluateJavaScript("recharge();", completion: nil)
        case "BackgroundLogin":
            SVProgressHUD.show()
            ko_viewModel.ko_backLogin { message in
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) {
                    SVProgressHUD.dismiss()
                    if let m = message {
                        SVProgressHUD.showInfo(withStatus: m)
                    }
                }
            }
        case "Logout":
            ko_viewModel.ko_logout()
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
        case "OpenAppPurchase":
            if let dictionary = body as? [String: Any] {
                ko_viewModel.ko_openInAppPurchase(data: dictionary)
            }
        case "OpenAppStoreReview":
            ko_presentAppStoreReview()
        case "OpenAppSettings":
            ko_presentAppSettings()
        case "OpenInternalWeb":
            if let dictionary = body as? [String: String] {
                ko_navigateToSimpleWeb(data: dictionary)
            }
 //#if DEBUG
 //        case "consoleLog":
 //            if let logMessage = message.ko_body as? String {
 //                print("JS Console:\n" + logMessage + "\n")
 //            }
 //            break
 //        case "NativeLog":
 //            print("test js log " + String(describing: message.ko_body))
 //            break
 //#endif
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
