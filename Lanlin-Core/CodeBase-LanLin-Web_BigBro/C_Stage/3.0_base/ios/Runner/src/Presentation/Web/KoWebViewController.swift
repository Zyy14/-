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

class KoWebViewController: KoBaseViewController {
    private let ko_container = KoDependencyContainer.default
    public var ko_bindMap: [String:Any]?
    var ko_webView: KoWebView!
    
    var ko_progressView: KoProgressView?
    
    var ko_launchView: UIImageView?
    
    var ko_didMoveToMain = false
    var ko_jsWhenMoveToMain: String?
    
    fileprivate var ko_edgePanGesture: UIScreenEdgePanGestureRecognizer?
    
    fileprivate var ko_viewModel = KoWebViewModel()
    
    override func viewDidLoad() {
        super.viewDidLoad()
        KoApp.default.ko_inWeb = true
        
        ko_container.ko_iapService.ko_start()
        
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
        
        ko_launchView = UIImageView(image: ko_viewModel.ko_imageWithName(name: KoApp.default.ko_bStartupBgName))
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
            ko_progressView?.ko_setProgress(progress:max(0, ko_webView.estimatedProgress - 0.05), animated: true)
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
        if let js = ko_viewModel.ko_handleBind(info) {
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
        let jsScript = ko_viewModel.ko_buildAppLifecycleScript(state: "resumed")
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    /// 处理应用进入后台状态
    @objc func ko_handleAppEnterBackground() {
        let jsScript = ko_viewModel.ko_buildAppLifecycleScript(state: "paused")
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    /// 处理截屏事件
    @objc func ko_notifyScreenshotTaken() {
        let jsScript = ko_viewModel.ko_buildScreenshotScript()
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    /// 处理屏幕录制状态变化
    @objc func ko_notifyScreenRecordingChanged() {
        let isRecording = UIScreen.main.isCaptured
        let jsScript = ko_viewModel.ko_buildScreenRecordingScript(isRecording: isRecording)
        ko_evaluateJavaScript(jsScript, completion: nil)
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
            guard let self = self else { return }
            
            let jsScript = self.ko_viewModel.ko_buildKeyboardInsetScript(height: height, duration: height == 0 ? 0 : duration)
            self.ko_evaluateJavaScript(jsScript, completion: nil)
        }
    }
}

extension KoWebViewController: WKNavigationDelegate, WKUIDelegate {
    
    public func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        ko_progressView?.ko_setProgress(progress: 0.95)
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
            appDelegate.window?.rootViewController = KoBaseNavigationController(rootViewController: web)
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
        KoDependencyContainer.default.ko_userRepository.ko_clearUser()
        KoRemotePushService.ko_shared.ko_finish(nil)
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
            ko_progressView?.ko_setProgress(progress: 1)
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
            KoRemotePushService.ko_shared.ko_evaluateJs = { [weak self] js in
                guard let self = self else {
                    return
                }
                self.ko_evaluateJavaScript(js, completion: nil)
            }
            KoRemotePushService.ko_shared.ko_onLocalPush = { [weak self] userInfo in
                guard let self = self else {
                    return
                }
                self.ko_callNativeActionResult(
                    action: "clickLocalNotification",
                    code: 1,
                    actionId: "0",
                    extraData: userInfo
                )
            }
            KoRemotePushService.ko_shared.ko_onWebJsReady()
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
                ko_container.ko_languageService.ko_setLanguageCode(lang)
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
            KoDependencyContainer.default.ko_userRepository.ko_clearUser()
        case "isTestFlightInstalled":
            var installed = false
            if let url = URL(string: "itms-beta://") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            ko_callNativeActionResult(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
        case "onPurchase":
            ko_callNativeActionResult(action: action, code: 1, actionId: actionId, extraData: nil)
        case "onCreateOrder":
            ko_container.ko_analyticsService.ko_ajCreateOrderEvent()
            ko_callNativeActionResult(action: action, code: 1, actionId: actionId, extraData: nil)
        case "isWhatsAppInstalled":
            var installed = false
            if let url = URL(string: "whatsapp://send") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            ko_callNativeActionResult(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
        case "isTelegramInstalled":
            var installed = false
            if let url = URL(string: "tg://resolve") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            ko_callNativeActionResult(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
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
        
        ko_container.ko_orderRepository.ko_addLog = { [weak self] json in
            guard let self = self else { return }
            
            let jsScript = self.ko_viewModel.ko_buildIapLogScript(json: json)
            DispatchQueue.main.async {
                self.ko_evaluateJavaScript(jsScript, completion: nil)
            }
        }
        
        var param: [String: String] = [:]
        param["goodsCode"] = goodsCode
        param["payChannel"] = "IAP"
        param["entry"] = (data["paySource"] as? String ?? "")
        param["source"] = (data["invitationId"] as? String ?? "")
        SVProgressHUD.show()
        ko_container.ko_iapService.ko_startPurchase(data: param) { [weak self] status, data in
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
        let result = ko_viewModel.ko_handleLoginResponse(data: data)
        
        if result.success {
            if let jsScript = result.jsScript {
                ko_evaluateJavaScript(jsScript, completion: nil)
            }
            UserDefaults.standard.removeObject(forKey: "toC")
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
                guard let self = self else { return }
                self.ko_callNativeActionResult(action: action, code: 1, actionId: (param["actionId"] as? String) ?? "")
            }
        } else {
            ko_viewModel.ko_isNetworkAvailable { [weak self] available in
                guard let self = self else { return }
                
                if available {
                    if let msg = result.message, !msg.isEmpty {
                        self.ko_showLoginMessage(msg)
                    } else {
                        self.ko_showLoginMessage("No Internet Connection".ko_localized)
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
    
    
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
        KoDependencyContainer.default.ko_authService.ko_manualLogin(inviteCode: nil) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data, action: action, param: param)
        }
    }
    
    // 通知发送
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
        ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload) { [weak self] success, error in
            guard let self = self else { return }
            
            var extra: [String: Any]?
            if let error = error {
                extra = ["error": error]
            }
            
            self.ko_callNativeActionResult(
                action: "sendLocalNotification",
                code: success ? 1 : 0,
                actionId: actionId,
                extraData: extra
            )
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
        guard let jsString = ko_viewModel.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData) else {
            return
        }
        
        DispatchQueue.main.async { [weak self] in
            self?.ko_evaluateJavaScript(jsString, completion: nil)
        }
    }

    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        ko_viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text) { [weak self] success, error in
            guard let self = self else { return }
            
            var extra: [String: Any]?
            if let error = error {
                extra = ["error": error]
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
