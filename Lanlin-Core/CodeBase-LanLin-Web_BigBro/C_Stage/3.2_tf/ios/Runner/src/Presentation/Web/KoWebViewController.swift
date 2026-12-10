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
        ko_webView = ko_buildAndConfigureWebView()
        ko_applyScrollAndBehaviorToWebView()
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
        ko_attachLaunchAndProgressOverlay()
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)
        ko_attachEdgePanGesture()
    }

    /// 构建并配置 WKWebView 实例
    fileprivate func ko_buildAndConfigureWebView() -> KoWebView {
        let config = KoWebConfiguration.ko_config()
        config.userContentController = ko_viewModel.ko_createUserContentController(self)
        let wv = KoWebView(frame: .zero, configuration: config)
        wv.backgroundColor = .clear
        wv.layer.shouldRasterize = false
        wv.navigationDelegate = self
        wv.uiDelegate = self
        if #available(iOS 13.0, *) {
            wv.scrollView.automaticallyAdjustsScrollIndicatorInsets = false
        } else {
            // Fallback on earlier versions
        }
        wv.allowsLinkPreview = false
        wv.allowsBackForwardNavigationGestures = false
        wv.load(URLRequest(url: ko_viewModel.ko_getInitialURL()))
        return wv
    }

    /// 对 webView 的 scrollView 应用滚动与行为配置
    fileprivate func ko_applyScrollAndBehaviorToWebView() {
        let sv = ko_webView.scrollView
        sv.contentInsetAdjustmentBehavior = .never
        sv.showsVerticalScrollIndicator = false
        sv.showsHorizontalScrollIndicator = false
        sv.bounces = false
        sv.alwaysBounceVertical = false
        sv.panGestureRecognizer.cancelsTouchesInView = false
        sv.delaysContentTouches = false
        sv.isScrollEnabled = false
        sv.keyboardDismissMode = .none
        sv.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
    }

    /// 附加启动图与进度条覆盖层
    fileprivate func ko_attachLaunchAndProgressOverlay() {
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
    }

    /// 附加边缘滑动手势识别器
    fileprivate func ko_attachEdgePanGesture() {
        ko_edgePanGesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        ko_edgePanGesture!.edges = .left
        ko_edgePanGesture!.isEnabled = false
        ko_webView.addGestureRecognizer(ko_edgePanGesture!)
    }
    
    
    /// 处理屏幕边缘手势
    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        let stateValue = recognizer.state.rawValue
        if stateValue == 3 {
            ko_evaluateJavaScript("newTppClose();", completion: nil)
        }
    }
    
    /// 更新边缘手势识别器状态
    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        guard let g = ko_edgePanGesture else { return }
        if enable {
            g.edges = type ? .left : .right
        }
        g.isEnabled = enable
    }
    
    public override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        ko_handleObservedKeyPathChange(keyPath: keyPath)
    }

    /// 处理 KVO 键路径变更（进度与 contentOffset）
    fileprivate func ko_handleObservedKeyPathChange(keyPath: String?) {
        if keyPath == nil { return }
        if keyPath == "estimatedProgress" {
            let raw = ko_webView.estimatedProgress - 0.05
            ko_progressView?.ko_setProgress(progress: raw < 0 ? 0 : raw, animated: true)
            return
        }
        if keyPath != "contentOffset" { return }
        if ko_webView.scrollView.contentOffset.y == 0 { return }
        if ko_viewModel.ko_isRestoringOffset { return }
        ko_viewModel.ko_isRestoringOffset = true
        ko_webView.scrollView.setContentOffset(.zero, animated: false)
        ko_viewModel.ko_isRestoringOffset = false
    }
    
    /// 执行JavaScript脚本
    func ko_evaluateJavaScript(_ script: String, completion: ( () -> Void)?) {
        ko_webView.evaluateJavaScript(script) { [weak self] _, _ in
            guard self != nil else { return }
            if let c = completion {
                c()
            }
        }
    }
}

extension KoWebViewController {
    /// 设置系统通知监听
    fileprivate func ko_setupNotifications() {
        ko_registerNotificationObserver(name: UIApplication.userDidTakeScreenshotNotification, selector: #selector(ko_notifyScreenshotTaken))
        ko_registerNotificationObserver(name: UIScreen.capturedDidChangeNotification, selector: #selector(ko_notifyScreenRecordingChanged))
        ko_registerNotificationObserver(name: UIApplication.didBecomeActiveNotification, selector: #selector(ko_handleAppBecomeActive))
        ko_registerNotificationObserver(name: UIApplication.didEnterBackgroundNotification, selector: #selector(ko_handleAppEnterBackground))
        ko_registerNotificationObserver(name: UIResponder.keyboardWillChangeFrameNotification, selector: #selector(ko_handleKeyboardNotification(_:)))
        ko_registerNotificationObserver(name: Notification.Name(rawValue: "BindInviteCodeNotification"), selector: #selector(ko_onBindInviteCode(_:)))
    }

    /// 注册单个通知观察者
    fileprivate func ko_registerNotificationObserver(name: Notification.Name, selector: Selector) {
        NotificationCenter.default.addObserver(self, selector: selector, name: name, object: nil)
    }
    
    @objc func ko_onBindInviteCode(_ n: NSNotification) {
        let userInfo = n.userInfo
        guard let info = userInfo as? Dictionary<String, Any> else { return }
        ko_handleBind(info)
    }
    
    func ko_handleBind(_ info: [String: Any]) {
        let js = ko_viewModel.ko_handleBind(info)
        if js == nil { return }
        if ko_didMoveToMain {
            ko_evaluateJavaScript(js!, completion: nil)
        } else {
            ko_jsWhenMoveToMain = js
        }
    }
    
    /// 处理应用变为活跃状态
    @objc func ko_handleAppBecomeActive() {
        UIApplication.shared.isIdleTimerDisabled = true
        ko_applyAppLifecycleState(state: "resumed")
    }
    
    /// 处理应用进入后台状态
    @objc func ko_handleAppEnterBackground() {
        ko_applyAppLifecycleState(state: "paused")
    }

    /// 应用生命周期状态变更时注入 JS
    fileprivate func ko_applyAppLifecycleState(state: String) {
        let jsScript = ko_viewModel.ko_buildAppLifecycleScript(state: state)
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    /// 处理截屏事件
    @objc func ko_notifyScreenshotTaken() {
        ko_evaluateCaptureScript(recording: nil)
    }
    
    /// 处理屏幕录制状态变化
    @objc func ko_notifyScreenRecordingChanged() {
        ko_evaluateCaptureScript(recording: UIScreen.main.isCaptured)
    }

    /// 截屏或录屏状态变化时注入对应 JS（recording 为 nil 表示截屏）
    fileprivate func ko_evaluateCaptureScript(recording: Bool?) {
        let jsScript: String
        if let r = recording {
            jsScript = ko_viewModel.ko_buildScreenRecordingScript(isRecording: r)
        } else {
            jsScript = ko_viewModel.ko_buildScreenshotScript()
        }
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    /// 处理键盘显示/隐藏通知
    @objc func ko_handleKeyboardNotification(_ notification: Notification) {
        guard let userInfo = notification.userInfo else { return }
        guard let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect else { return }
        guard let window = UIApplication.shared.windows.first else { return }
        let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double ?? 0
        let height = window.frame.height - endFrame.origin.y
        ko_applyKeyboardInset(height: height, duration: duration)
    }

    /// 应用键盘 inset 并延迟执行键盘相关 JS
    fileprivate func ko_applyKeyboardInset(height: CGFloat, duration: Double) {
        ko_webView.scrollView.setContentOffset(.zero, animated: false)
        let delay = height == 0 ? 0.1 : 0.0
        let dur = height == 0 ? 0.0 : duration
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + delay) { [weak self] in
            guard let self = self else { return }
            let jsScript = self.ko_viewModel.ko_buildKeyboardInsetScript(height: height, duration: dur)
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
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
        guard let rootVC = appDelegate.window?.rootViewController as? UINavigationController else { return }
        let vc = KoSimpleWebViewController()
        let urlStr = data["url"]
        vc.ko_url = urlStr != nil ? URL(string: urlStr!) : nil
        vc.ko_prefersNavigationBarHidden = (data["show"] != "1")
        vc.title = (data["title"] != nil) ? data["title"]! : ""
        rootVC.pushViewController(vc, animated: true)
    }
    
    /// 展示Safari浏览器控制器
    func ko_presentSafariViewController(with url: URL) {
        let safari = SFSafariViewController(url: url)
        present(safari, animated: true)
    }
    
    /// 打开外部URL
    func ko_openExternalURL(_ url: URL) {
        var opts = [UIApplication.OpenExternalURLOptionsKey: Any]()
        UIApplication.shared.open(url, options: opts, completionHandler: nil)
    }
    
    /// 打开应用设置页面
    func ko_presentAppSettings() {
        let scheme = UIApplication.openSettingsURLString
        guard let url = URL(string: scheme) else { return }
        UIApplication.shared.open(url)
    }
    
    /// 展示应用商店评价页面
    func ko_presentAppStoreReview() {
        if #available(iOS 14.0, *) {
            let scenes = UIApplication.shared.connectedScenes
            let first = scenes.first
            if let scene = first as? UIWindowScene {
                SKStoreReviewController.requestReview(in: scene)
                return
            }
        }
        let fmt = "https://apps.apple.com/app/id%@?action=write-review"
        let urlStr = String(format: fmt, KoApp.default.ko_appId)
        if let url = URL(string: urlStr) {
            var opts = [UIApplication.OpenExternalURLOptionsKey: Any]()
            UIApplication.shared.open(url, options: opts, completionHandler: nil)
        }
    }
    
    /// 切换到登录界面
    func ko_switchToLoginScreen() {
        KoDependencyContainer.default.ko_userRepository.ko_clearUser()
        KoRemotePushService.ko_shared.ko_finish(nil)
        ko_webView.navigationDelegate = nil
        ko_webView.uiDelegate = nil
        let appdelegate = UIApplication.shared.delegate
        if let ad = appdelegate as? AppDelegate {
            ad.changeRootViewController()
        }
    }
}

extension KoWebViewController {
    /// 处理JavaScript消息事件
    func ko_handleScriptMessage(_ name: String, _ body: Any) {
        if name == "EnableEdgePan" {
            ko_handleEnableEdgePanMessage(body: body)
            return
        }
        if name == "DidMoveToMainPage" {
            ko_handleDidMoveToMainPageMessage()
            return
        }
        if name == "newTppClose" {
            ko_evaluateJavaScript("newTppClose();", completion: nil)
            return
        }
        if name == "openVipService" {
            ko_evaluateJavaScript("openVipService();", completion: nil)
            return
        }
        if name == "recharge" {
            ko_evaluateJavaScript("recharge();", completion: nil)
            return
        }
        if name == "Logout" {
            ko_switchToLoginScreen()
            return
        }
        if name == "OpenAppBrowser" {
            if let urlStr = body as? String, let url = URL(string: urlStr) {
                ko_presentSafariViewController(with: url)
            }
            return
        }
        if name == "OpenLink" {
            if let urlStr = body as? String, let url = URL(string: urlStr) {
                ko_openExternalURL(url)
            }
            return
        }
        if name == "LogPurchase" {
            guard let dictionary = body as? [String: Any] else { return }
            ko_viewModel.ko_logPurchase(data: dictionary)
            return
        }
        if name == "OpenAppStoreReview" {
            ko_presentAppStoreReview()
            return
        }
        if name == "OpenAppSettings" {
            ko_presentAppSettings()
            return
        }
        if name == "OpenInternalWeb" {
            if let dictionary = body as? [String: String] {
                ko_navigateToSimpleWeb(data: dictionary)
            }
            return
        }
        if name == "UpdateLanguage" {
            if let lang = body as? String {
                ko_container.ko_languageService.ko_setLanguageCode(lang)
            }
            return
        }
        if name == "CallNativeAction" {
            ko_parseAndHandleCallNativeAction(body: body)
            return
        }
    }

    /// 处理 EnableEdgePan 脚本消息
    fileprivate func ko_handleEnableEdgePanMessage(body: Any) {
        guard let dict = body as? [String: Any] else { return }
        guard let enable = dict["enable"] as? String else { return }
        guard let isLeftEdge = dict["left"] as? String else { return }
        ko_updateEdgePanGesture(enable: enable == "1", type: isLeftEdge == "1")
        if enable == "1" {
            ko_evaluateJavaScript("HttpTool.NativeToJs('recharge')", completion: nil)
        }
    }

    /// 处理 DidMoveToMainPage 脚本消息：过渡动画、待执行 JS、推送回调
    fileprivate func ko_handleDidMoveToMainPageMessage() {
        ko_progressView?.ko_setProgress(progress: 1)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self, let launch = self.ko_launchView, self.ko_launchView?.superview != nil else { return }
            UIView.transition(from: launch, to: self.ko_webView, duration: 0.1, options: [.transitionCrossDissolve, .curveEaseInOut]) { _ in
                self.ko_launchView?.removeFromSuperview()
                self.ko_progressView?.removeFromSuperview()
                self.ko_launchView = nil
                self.ko_progressView = nil
            }
        }
        ko_didMoveToMain = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
            guard let s = self else { return }
            if let js = s.ko_jsWhenMoveToMain {
                s.ko_jsWhenMoveToMain = nil
                s.ko_evaluateJavaScript(js, completion: nil)
            }
        }
        KoRemotePushService.ko_shared.ko_evaluateJs = { [weak self] js in
            self?.ko_evaluateJavaScript(js, completion: nil)
        }
        KoRemotePushService.ko_shared.ko_onLocalPush = { [weak self] userInfo in
            self?.ko_callNativeActionResult(action: "clickLocalNotification", code: 1, actionId: "0", extraData: userInfo)
        }
        KoRemotePushService.ko_shared.ko_onWebJsReady()
    }

    /// 解析 CallNativeAction 的 body 并派发到 ko_handleWebAction
    fileprivate func ko_parseAndHandleCallNativeAction(body: Any) {
        guard let jsonString = body as? String else { return }
        guard let data = jsonString.data(using: .utf8) else { return }
        guard let dict = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return }
        guard let action = dict["action"] as? String else { return }
        guard let param = dict["param"] as? [String: Any] else { return }
        ko_handleWebAction(action, param)
    }
}

extension KoWebViewController: WKScriptMessageHandler {
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            self.ko_handleScriptMessage(message.name, message.body)
        }
    }
}

extension KoWebViewController {
    func ko_handleWebAction(_ action: String, _ param: [String: Any]) {
        guard let actionId = param["actionId"] as? String else { return }
        if action == "saveImage" {
            guard let width = param["width"] as? CGFloat,
                  let qrUrl = param["qrUrl"] as? String,
                  let text = param["text"] as? String else { return }
            ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
            return
        }
        if action == "shareToNotes" {
            guard let text = param["text"] as? String else { return }
            ko_shareToNotes(text: text, actionId: actionId)
            return
        }
        if action == "sendLocalNotification" {
            let title = param["title"] as? String
            let content = param["content"] as? String
            let payload = param["payload"] as? String
            if title == nil || content == nil || payload == nil {
                var extra = [String: Any]()
                extra["error"] = "Invalid parameters"
                ko_callNativeActionResult(action: action, code: 0, actionId: actionId, extraData: extra)
                return
            }
            ko_sendLocalNotification(title: title!, content: content!, payload: payload!, actionId: actionId)
            return
        }
        if action == "silenceLogin" {
            ko_handleSilenceLogin(action, param)
            return
        }
        if action == "toCLogout" {
            UserDefaults.standard.set(true, forKey: "toC")
            KoDependencyContainer.default.ko_userRepository.ko_clearUser()
            return
        }
        if action == "isTestFlightInstalled" {
            let installed = ko_canOpenURLScheme(scheme: "itms-beta://")
            ko_callNativeActionResult(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
            return
        }
        if action == "onPurchase" {
            ko_callNativeActionResult(action: action, code: 1, actionId: actionId, extraData: nil)
            return
        }
        if action == "onCreateOrder" {
            ko_container.ko_analyticsService.ko_ajCreateOrderEvent()
            ko_callNativeActionResult(action: action, code: 1, actionId: actionId, extraData: nil)
            return
        }
        if action == "isWhatsAppInstalled" {
            let installed = ko_canOpenURLScheme(scheme: "whatsapp://send")
            ko_callNativeActionResult(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
            return
        }
        if action == "isTelegramInstalled" {
            let installed = ko_canOpenURLScheme(scheme: "tg://resolve")
            ko_callNativeActionResult(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
            return
        }
    }

    /// 根据 URL scheme 判断是否能打开
    fileprivate func ko_canOpenURLScheme(scheme: String) -> Bool {
        guard let url = URL(string: scheme) else { return false }
        return UIApplication.shared.canOpenURL(url)
    }
    
    private func ko_showLoginMessage(_ message: String?) {
        let msg = message ?? ""
        if msg.isEmpty { return }
        let alert = UIAlertController(title: nil, message: msg, preferredStyle: .alert)
        let ok = UIAlertAction(title: "OK".ko_localized, style: .default)
        alert.addAction(ok)
        present(alert, animated: true)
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
                let aid = (param["actionId"] as? String) ?? ""
                self.ko_callNativeActionResult(action: action, code: 1, actionId: aid)
            }
        } else {
            ko_viewModel.ko_isNetworkAvailable { [weak self] available in
                guard let self = self else { return }
                if available {
                    let fallback = "No Internet Connection".ko_localized
                    let msg = (result.message != nil && !(result.message!.isEmpty)) ? result.message! : fallback
                    self.ko_showLoginMessage(msg)
                } else {
                    self.ko_showNetworkAlert()
                }
                DispatchQueue.main.async {
                    let aid = (param["actionId"] as? String) ?? ""
                    self.ko_callNativeActionResult(action: action, code: 0, actionId: aid)
                }
            }
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        let title = "No Network Connection".ko_localized
        let message = "No network connection. Please check your internet settings.".ko_localized
        let alert = UIAlertController(title: title, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "Cancel".ko_localized, style: .cancel))
        alert.addAction(UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            let scheme = UIApplication.openSettingsURLString
            if let settingsURL = URL(string: scheme) {
                UIApplication.shared.open(settingsURL)
            }
        })
        present(alert, animated: true)
    }
    
    
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
        let auth = KoDependencyContainer.default.ko_authService
        auth.ko_manualLogin(inviteCode: nil) { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data, action: action, param: param)
        }
    }
    
    // 通知发送
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
        ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload) { [weak self] success, error in
            guard let self = self else { return }
            var extra: [String: Any]?
            if let e = error {
                var dict = [String: Any]()
                dict["error"] = e
                extra = dict
            }
            self.ko_callNativeActionResult(action: "sendLocalNotification", code: success ? 1 : 0, actionId: actionId, extraData: extra)
        }
    }
    
    func ko_getKeyWindowRootViewController() -> UIViewController? {
        if #available(iOS 13.0, *) {
            let scenes = UIApplication.shared.connectedScenes
            for obj in scenes {
                if let scene = obj as? UIWindowScene {
                    for w in scene.windows {
                        if w.isKeyWindow {
                            return w.rootViewController
                        }
                    }
                }
            }
        }
        let kw = UIApplication.shared.keyWindow
        return kw?.rootViewController
    }
    
    /// 通用保存到备忘录
    func ko_shareToNotes(text: String, actionId: String) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            var items = [Any]()
            items.append(text)
            let activityVC = UIActivityViewController(activityItems: items, applicationActivities: nil)
            activityVC.completionWithItemsHandler = { [weak self] activityType, completed, _, error in
                var code = 0
                var extra: [String: Any]?
                if completed {
                    let raw = activityType?.rawValue ?? ""
                    if raw == "com.apple.mobilenotes.SharingExtension" {
                        code = 1
                    }
                }
                if let e = error {
                    var dict = [String: Any]()
                    dict["error"] = e.localizedDescription
                    extra = dict
                }
                self?.ko_callNativeActionResult(action: "shareToNotes", code: code, actionId: actionId, extraData: extra)
            }
            let topVC = self.ko_getKeyWindowRootViewController()
            if let vc = topVC {
                vc.present(activityVC, animated: true, completion: nil)
            }
        }
    }

    /// 通用回调 Flutter Web 方法
    func ko_callNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) {
        guard let jsString = ko_viewModel.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData) else { return }
        DispatchQueue.main.async { [weak self] in
            self?.ko_evaluateJavaScript(jsString, completion: nil)
        }
    }

    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        ko_viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text) { [weak self] success, error in
            guard let self = self else { return }
            var extra: [String: Any]?
            if let e = error {
                var dict = [String: Any]()
                dict["error"] = e
                extra = dict
            }
            self.ko_callNativeActionResult(action: "saveImage", code: success ? 1 : 0, actionId: actionId, extraData: extra)
        }
    }
}
