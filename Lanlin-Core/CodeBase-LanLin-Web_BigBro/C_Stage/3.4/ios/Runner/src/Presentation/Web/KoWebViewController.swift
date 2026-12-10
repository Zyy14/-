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
        ko_applyInitialAppState()
        let config = ko_buildWebViewConfig()
        ko_webView = ko_createWebView(config: config)
        ko_configureWebViewScroll()
        ko_loadInitialURL()
        ko_addWebViewToHierarchy()
        ko_addLaunchView()
        ko_addProgressView()
        ko_attachWebViewObservers()
        ko_attachEdgePanGesture()
    }
    
    private func ko_applyInitialAppState() {
        UIApplication.shared.isIdleTimerDisabled = true
        view.backgroundColor = .black
    }
    
    private func ko_buildWebViewConfig() -> WKWebViewConfiguration {
        let config = KoWebConfiguration.ko_config()
        config.userContentController = ko_viewModel.ko_createUserContentController(self)
        return config
    }
    
    private func ko_createWebView(config: WKWebViewConfiguration) -> KoWebView {
        let web = KoWebView(frame: .zero, configuration: config)
        web.backgroundColor = .clear
        web.layer.shouldRasterize = false
        web.navigationDelegate = self
        web.uiDelegate = self
        web.allowsLinkPreview = false
        web.allowsBackForwardNavigationGestures = false
        return web
    }
    
    private func ko_configureWebViewScroll() {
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
    }
    
    private func ko_loadInitialURL() {
        let url = ko_viewModel.ko_getInitialURL()
        ko_webView.load(URLRequest(url: url))
    }
    
    private func ko_addWebViewToHierarchy() {
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
    }
    
    private func ko_addLaunchView() {
        let img = ko_viewModel.ko_imageWithName(name: KoApp.default.ko_bStartupBgName)
        let launch = UIImageView(image: img)
        launch.contentMode = .scaleAspectFill
        launch.frame = UIScreen.main.bounds
        ko_launchView = launch
        view.addSubview(launch)
    }
    
    private func ko_addProgressView() {
        let progress = KoProgressView(frame: .zero)
        progress.backgroundColor = .clear
        ko_progressView = progress
        view.addSubview(progress)
        progress.snp.makeConstraints { make in
            make.bottom.equalTo(view.safeAreaLayoutGuide).inset(60)
            make.height.equalTo(30)
            make.leading.trailing.equalToSuperview().inset(40)
        }
    }
    
    private func ko_attachWebViewObservers() {
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)
    }
    
    private func ko_attachEdgePanGesture() {
        let gesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        gesture.edges = .left
        gesture.isEnabled = false
        ko_edgePanGesture = gesture
        ko_webView.addGestureRecognizer(gesture)
    }
    
    
    /// 处理屏幕边缘手势
    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        if recognizer.state == .ended {
            ko_runNewTppCloseScript()
        }
    }
    
    /// 更新边缘手势识别器状态
    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        if enable {
            ko_enableEdgePanGesture(type: type)
        } else {
            ko_edgePanGesture?.isEnabled = false
        }
    }
    
    private func ko_runNewTppCloseScript() {
        ko_evaluateJavaScript("newTppClose();", completion: nil)
    }
    
    private func ko_enableEdgePanGesture(type: Bool) {
        ko_edgePanGesture?.edges = type ? .left : .right
        ko_edgePanGesture?.isEnabled = true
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
        ko_performEvaluateJavaScript(script: script, completion: completion)
    }
    
    private func ko_performEvaluateJavaScript(script: String, completion: ( () -> Void)?) {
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
        ko_addScreenshotAndRecordingObservers()
        ko_addAppLifecycleObservers()
        ko_addKeyboardAndBindObservers()
    }
    
    private func ko_addScreenshotAndRecordingObservers() {
        let nc = NotificationCenter.default
        nc.addObserver(self, selector: #selector(ko_notifyScreenshotTaken), name: UIApplication.userDidTakeScreenshotNotification, object: nil)
        nc.addObserver(self, selector: #selector(ko_notifyScreenRecordingChanged), name: UIScreen.capturedDidChangeNotification, object: nil)
    }
    
    private func ko_addAppLifecycleObservers() {
        let nc = NotificationCenter.default
        nc.addObserver(self, selector: #selector(ko_handleAppBecomeActive), name: UIApplication.didBecomeActiveNotification, object: nil)
        nc.addObserver(self, selector: #selector(ko_handleAppEnterBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
    }
    
    private func ko_addKeyboardAndBindObservers() {
        let nc = NotificationCenter.default
        nc.addObserver(self, selector: #selector(ko_handleKeyboardNotification(_:)), name: UIResponder.keyboardWillChangeFrameNotification, object: nil)
        nc.addObserver(self, selector: #selector(ko_onBindInviteCode(_:)), name: Notification.Name(rawValue: "BindInviteCodeNotification"), object: nil)
    }
    
    @objc func ko_onBindInviteCode(_ n: NSNotification) {
        guard let info = n.userInfo as? [String: Any] else { return }
        ko_handleBind(info)
    }
    
    func ko_handleBind(_ info: [String: Any]) {
        guard let js = ko_viewModel.ko_handleBind(info) else { return }
        ko_applyBindResult(js)
    }
    
    private func ko_applyBindResult(_ js: String) {
        if ko_didMoveToMain {
            ko_evaluateJavaScript(js, completion: nil)
        } else {
            ko_jsWhenMoveToMain = js
        }
    }
    
    /// 处理应用变为活跃状态
    @objc func ko_handleAppBecomeActive() {
        UIApplication.shared.isIdleTimerDisabled = true
        ko_runLifecycleScript(state: "resumed")
    }
    
    /// 处理应用进入后台状态
    @objc func ko_handleAppEnterBackground() {
        ko_runLifecycleScript(state: "paused")
    }
    
    /// 处理截屏事件
    @objc func ko_notifyScreenshotTaken() {
        let jsScript = ko_viewModel.ko_buildScreenshotScript()
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    private func ko_runLifecycleScript(state: String) {
        let jsScript = ko_viewModel.ko_buildAppLifecycleScript(state: state)
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    /// 处理屏幕录制状态变化
    @objc func ko_notifyScreenRecordingChanged() {
        let isRecording = UIScreen.main.isCaptured
        ko_runScreenRecordingScript(isRecording: isRecording)
    }
    
    private func ko_runScreenRecordingScript(isRecording: Bool) {
        let jsScript = ko_viewModel.ko_buildScreenRecordingScript(isRecording: isRecording)
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    /// 处理键盘显示/隐藏通知
    @objc func ko_handleKeyboardNotification(_ notification: Notification) {
        guard let height = ko_keyboardHeight(from: notification), let duration = ko_keyboardDuration(from: notification) else { return }
        ko_webView.scrollView.setContentOffset(.zero, animated: false)
        let delay = height == 0 ? 0.1 : 0.0
        let durationForScript = height == 0 ? 0.0 : duration
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + delay) { [weak self] in
            guard let self = self else { return }
            let jsScript = self.ko_viewModel.ko_buildKeyboardInsetScript(height: height, duration: durationForScript)
            self.ko_evaluateJavaScript(jsScript, completion: nil)
        }
    }
    
    private func ko_keyboardHeight(from notification: Notification) -> CGFloat? {
        guard let userInfo = notification.userInfo,
              let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect,
              let window = UIApplication.shared.windows.first else { return nil }
        return window.frame.height - endFrame.origin.y
    }
    
    private func ko_keyboardDuration(from notification: Notification) -> Double? {
        notification.userInfo?[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double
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
        guard let rootVC = ko_appNavigationController() else { return }
        let vc = ko_makeSimpleWebViewController(data: data)
        rootVC.pushViewController(vc, animated: true)
    }
    
    private func ko_appNavigationController() -> UINavigationController? {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate,
              let rootVC = appDelegate.window?.rootViewController as? UINavigationController else { return nil }
        return rootVC
    }
    
    private func ko_makeSimpleWebViewController(data: [String: String]) -> KoSimpleWebViewController {
        let vc = KoSimpleWebViewController()
        vc.ko_url = data["url"] != nil ? URL(string: data["url"]!) : nil
        vc.ko_prefersNavigationBarHidden = data["show"] != "1"
        vc.title = data["title"] ?? ""
        return vc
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
        guard let url = URL(string: UIApplication.openSettingsURLString) else { return }
        UIApplication.shared.open(url)
    }
    
    /// 展示应用商店评价页面
    func ko_presentAppStoreReview() {
        if #available(iOS 14.0, *) {
            ko_requestReviewInScene()
        } else {
            ko_openAppStoreReviewURL()
        }
    }
    
    @available(iOS 14.0, *)
    private func ko_requestReviewInScene() {
        guard let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene else { return }
        SKStoreReviewController.requestReview(in: scene)
    }
    
    private func ko_openAppStoreReviewURL() {
        let urlString = String(format: "https://apps.apple.com/app/id%@?action=write-review", KoApp.default.ko_appId)
        guard let url = URL(string: urlString) else { return }
        UIApplication.shared.open(url, options: [:], completionHandler: nil)
    }
    
    /// 切换到登录界面
    func ko_switchToLoginScreen() {
        ko_clearUserAndFinishPush()
        ko_webView.navigationDelegate = nil
        ko_webView.uiDelegate = nil
        if let appdelegate = UIApplication.shared.delegate as? AppDelegate {
            appdelegate.changeRootViewController()
        }
    }
    
    private func ko_clearUserAndFinishPush() {
        KoDependencyContainer.default.ko_userRepository.ko_clearUser()
        KoRemotePushService.ko_shared.ko_finish(nil)
    }
}

extension KoWebViewController {
    /// 处理JavaScript消息事件
    func ko_handleScriptMessage(_ name: String, _ body: Any) {
        switch name {
        case "EnableEdgePan": ko_handleEnableEdgePanBody(body)
        case "DidMoveToMainPage": ko_handleDidMoveToMainPage()
        case "newTppClose": ko_runNewTppCloseScript()
        case "openVipService": ko_evaluateJavaScript("openVipService();", completion: nil)
        case "recharge": ko_evaluateJavaScript("recharge();", completion: nil)
        case "Logout": ko_switchToLoginScreen()
        case "OpenAppBrowser": ko_handleOpenAppBrowserBody(body)
        case "OpenLink": ko_handleOpenLinkBody(body)
        case "LogPurchase": ko_handleLogPurchaseBody(body)
        case "OpenAppStoreReview": ko_presentAppStoreReview()
        case "OpenAppSettings": ko_presentAppSettings()
        case "OpenInternalWeb": ko_handleOpenInternalWebBody(body)
        case "UpdateLanguage": ko_handleUpdateLanguageBody(body)
        case "CallNativeAction": ko_handleCallNativeActionBody(body)
        case "OpenAppPurchase": ko_handleOpenAppPurchaseBody(body)
        default: break
        }
    }
    
    private func ko_handleEnableEdgePanBody(_ body: Any) {
        guard let dict = body as? [String: Any],
              let enable = dict["enable"] as? String,
              let isLeftEdge = dict["left"] as? String else { return }
        ko_updateEdgePanGesture(enable: enable == "1", type: isLeftEdge == "1")
        if enable == "1" {
            ko_evaluateJavaScript("HttpTool.NativeToJs('recharge')", completion: nil)
        }
    }
    
    private func ko_handleDidMoveToMainPage() {
        ko_progressView?.ko_setProgress(progress: 1)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            self?.ko_transitionFromLaunchToWeb()
        }
        ko_didMoveToMain = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
            self?.ko_runJsWhenMoveToMainIfNeeded()
        }
        KoRemotePushService.ko_shared.ko_evaluateJs = { [weak self] js in
            self?.ko_evaluateJavaScript(js, completion: nil)
        }
        KoRemotePushService.ko_shared.ko_onLocalPush = { [weak self] userInfo in
            self?.ko_callNativeActionResult(action: "clickLocalNotification", code: 1, actionId: "0", extraData: userInfo)
        }
        KoRemotePushService.ko_shared.ko_onWebJsReady()
    }
    
    private func ko_transitionFromLaunchToWeb() {
        guard let launch = ko_launchView, launch.superview != nil else { return }
        UIView.transition(from: launch, to: ko_webView, duration: 0.1, options: [.transitionCrossDissolve, .curveEaseInOut]) { [weak self] _ in
            self?.ko_launchView?.removeFromSuperview()
            self?.ko_progressView?.removeFromSuperview()
            self?.ko_launchView = nil
            self?.ko_progressView = nil
        }
    }
    
    private func ko_runJsWhenMoveToMainIfNeeded() {
        guard let js = ko_jsWhenMoveToMain else { return }
        ko_jsWhenMoveToMain = nil
        ko_evaluateJavaScript(js, completion: nil)
    }
    
    private func ko_handleOpenAppBrowserBody(_ body: Any) {
        guard let urlStr = body as? String, let url = URL(string: urlStr) else { return }
        ko_presentSafariViewController(with: url)
    }
    
    private func ko_handleOpenLinkBody(_ body: Any) {
        guard let urlStr = body as? String, let url = URL(string: urlStr) else { return }
        ko_openExternalURL(url)
    }
    
    private func ko_handleLogPurchaseBody(_ body: Any) {
        guard let dictionary = body as? [String: Any] else { return }
        ko_viewModel.ko_logPurchase(data: dictionary)
    }
    
    private func ko_handleOpenInternalWebBody(_ body: Any) {
        guard let dictionary = body as? [String: String] else { return }
        ko_navigateToSimpleWeb(data: dictionary)
    }
    
    private func ko_handleUpdateLanguageBody(_ body: Any) {
        guard let lang = body as? String else { return }
        ko_container.ko_languageService.ko_setLanguageCode(lang)
    }
    
    private func ko_handleCallNativeActionBody(_ body: Any) {
        guard let jsonString = body as? String,
              let data = jsonString.data(using: .utf8),
              let dict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let action = dict["action"] as? String,
              let param = dict["param"] as? [String: Any] else { return }
        ko_handleWebAction(action, param)
    }
    
    private func ko_handleOpenAppPurchaseBody(_ body: Any) {
        guard let dictionary = body as? [String: Any] else { return }
        ko_openInAppPurchase(data: dictionary)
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
        guard let actionId = param["actionId"] as? String else { return }
        switch action {
        case "saveImage": ko_handleSaveImageAction(param: param, actionId: actionId)
        case "shareToNotes": ko_handleShareToNotesAction(param: param, actionId: actionId)
        case "sendLocalNotification": ko_handleSendLocalNotificationAction(action: action, param: param)
        case "silenceLogin": ko_handleSilenceLogin(action, param)
        case "toCLogout": ko_handleToCLogout()
        case "isTestFlightInstalled": ko_handleIsTestFlightInstalledAction(action: action, actionId: actionId)
        case "onPurchase": ko_callNativeActionResult(action: action, code: 1, actionId: actionId, extraData: nil)
        case "onCreateOrder": ko_handleOnCreateOrderAction(action: action, actionId: actionId)
        case "isWhatsAppInstalled": ko_handleIsWhatsAppInstalledAction(action: action, actionId: actionId)
        case "isTelegramInstalled": ko_handleIsTelegramInstalledAction(action: action, actionId: actionId)
        default: break
        }
    }
    
    private func ko_handleSaveImageAction(param: [String: Any], actionId: String) {
        guard let width = param["width"] as? CGFloat,
              let qrUrl = param["qrUrl"] as? String,
              let text = param["text"] as? String else { return }
        ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
    }
    
    private func ko_handleShareToNotesAction(param: [String: Any], actionId: String) {
        guard let text = param["text"] as? String else { return }
        ko_shareToNotes(text: text, actionId: actionId)
    }
    
    private func ko_handleSendLocalNotificationAction(action: String, param: [String: Any]) {
        guard let actionId = param["actionId"] as? String else { return }
        guard let title = param["title"] as? String,
              let content = param["content"] as? String,
              let payload = param["payload"] as? String else {
            ko_callNativeActionResult(action: action, code: 0, actionId: actionId, extraData: ["error": "Invalid parameters"])
            return
        }
        ko_sendLocalNotification(title: title, content: content, payload: payload, actionId: actionId)
    }
    
    private func ko_handleToCLogout() {
        UserDefaults.standard.set(true, forKey: "toC")
        KoDependencyContainer.default.ko_userRepository.ko_clearUser()
    }
    
    private func ko_handleIsTestFlightInstalledAction(action: String, actionId: String) {
        var installed = false
        if let url = URL(string: "itms-beta://") {
            installed = UIApplication.shared.canOpenURL(url)
        }
        ko_callNativeActionResult(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
    }
    
    private func ko_handleOnCreateOrderAction(action: String, actionId: String) {
        ko_container.ko_analyticsService.ko_ajCreateOrderEvent()
        ko_callNativeActionResult(action: action, code: 1, actionId: actionId, extraData: nil)
    }
    
    private func ko_handleIsWhatsAppInstalledAction(action: String, actionId: String) {
        var installed = false
        if let url = URL(string: "whatsapp://send") {
            installed = UIApplication.shared.canOpenURL(url)
        }
        ko_callNativeActionResult(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
    }
    
    private func ko_handleIsTelegramInstalledAction(action: String, actionId: String) {
        var installed = false
        if let url = URL(string: "tg://resolve") {
            installed = UIApplication.shared.canOpenURL(url)
        }
        ko_callNativeActionResult(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
    }
    
    private func ko_showLoginMessage(_ message: String?) {
        guard let msg = message, !msg.isEmpty else { return }
        let alert = ko_makeLoginAlert(message: msg)
        present(alert, animated: true)
    }
    
    private func ko_makeLoginAlert(message: String) -> UIAlertController {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK".ko_localized, style: .default))
        return alert
    }
    
    /// 启动应用内购买流程
    private func ko_openInAppPurchase(data: [String: Any]) {
        guard let goodsCode = data["goodsCode"] as? String else { return }
        ko_setupIapAddLogCallback()
        let param = ko_buildIapParam(goodsCode: goodsCode, data: data)
        SVProgressHUD.show()
        ko_container.ko_iapService.ko_startPurchase(data: param) { [weak self] status, resultData in
            self?.ko_handleIapPurchaseResult(status: status, data: resultData)
        }
    }
    
    private func ko_setupIapAddLogCallback() {
        ko_container.ko_orderRepository.ko_addLog = { [weak self] json in
            guard let self = self else { return }
            let jsScript = self.ko_viewModel.ko_buildIapLogScript(json: json)
            DispatchQueue.main.async {
                self.ko_evaluateJavaScript(jsScript, completion: nil)
            }
        }
    }
    
    private func ko_buildIapParam(goodsCode: String, data: [String: Any]) -> [String: String] {
        var param: [String: String] = [:]
        param["goodsCode"] = goodsCode
        param["payChannel"] = "IAP"
        param["entry"] = (data["paySource"] as? String ?? "")
        param["source"] = (data["invitationId"] as? String ?? "")
        return param
    }
    
    private func ko_handleIapPurchaseResult(status: String, data: Any?) {
        switch status {
        case "success":
            SVProgressHUD.dismiss()
            if let order = data as? [String: Any] {
                ko_callNativeActionResult(action: "iapSuccess", code: 1, actionId: "0", extraData: order)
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
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any], action: String, param: [String: Any]) {
        let result = ko_viewModel.ko_handleLoginResponse(data: data)
        var ctx: [String: Any] = [:]
        ctx["action"] = action
        ctx["param"] = param
        if result.success {
            ko_handleLoginSuccess(result: result, context: ctx)
        } else {
            ko_handleLoginFailure(result: result, context: ctx)
        }
    }
    
    private func ko_handleLoginSuccess(result: (success: Bool, message: String?, jsScript: String?), context: [String: Any]) {
        if let jsScript = result.jsScript {
            ko_evaluateJavaScript(jsScript, completion: nil)
        }
        UserDefaults.standard.removeObject(forKey: "toC")
        let action = context["action"] as? String ?? ""
        let param = context["param"] as? [String: Any] ?? [:]
        let actionId = (param["actionId"] as? String) ?? ""
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
            self?.ko_callNativeActionResult(action: action, code: 1, actionId: actionId)
        }
    }
    
    private func ko_handleLoginFailure(result: (success: Bool, message: String?, jsScript: String?), context: [String: Any]) {
        ko_viewModel.ko_isNetworkAvailable { [weak self] available in
            guard let self = self else { return }
            let action = context["action"] as? String ?? ""
            let param = context["param"] as? [String: Any] ?? [:]
            if available {
                if let msg = result.message, !msg.isEmpty {
                    self.ko_showLoginMessage(msg)
                } else {
                    self.ko_showLoginMessage("No Internet Connection".ko_localized)
                }
            } else {
                self.ko_showNetworkAlert()
            }
            let actionId = (param["actionId"] as? String) ?? ""
            DispatchQueue.main.async {
                self.ko_callNativeActionResult(action: action, code: 0, actionId: actionId)
            }
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        let alert = ko_makeNetworkAlert()
        present(alert, animated: true)
    }
    
    private func ko_makeNetworkAlert() -> UIAlertController {
        let alert = UIAlertController(title: "No Network Connection".ko_localized,
                                     message: "No network connection. Please check your internet settings.".ko_localized,
                                     preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "Cancel".ko_localized, style: .cancel))
        alert.addAction(UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            if let settingsURL = URL(string: UIApplication.openSettingsURLString) {
                UIApplication.shared.open(settingsURL)
            }
        })
        return alert
    }
    
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
        KoDependencyContainer.default.ko_authService.ko_manualLogin(inviteCode: nil) { [weak self] data in
            self?.ko_handleLoginResp(data, action: action, param: param)
        }
    }
    
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
        ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload) { [weak self] (success: Bool, error: String?) in
            guard let self = self else { return }
            let extra: [String: Any]? = self.ko_extraFromErrorString(error)
            self.ko_callNativeActionResult(action: "sendLocalNotification", code: success ? 1 : 0, actionId: actionId, extraData: extra)
        }
    }
    
    private func ko_extraFromError(_ error: Error?) -> [String: Any]? {
        guard let error = error else { return nil }
        var extra: [String: Any] = [:]
        extra["error"] = error
        return extra
    }
    
    private func ko_extraFromErrorString(_ error: String?) -> [String: Any]? {
        guard let error = error else { return nil }
        var extra: [String: Any] = [:]
        extra["error"] = error
        return extra
    }
    
    func ko_getKeyWindowRootViewController() -> UIViewController? {
        if #available(iOS 13.0, *) {
            if let root = ko_keyWindowRootFromScene() {
                return root
            }
        }
        return UIApplication.shared.keyWindow?.rootViewController
    }
    
    @available(iOS 13.0, *)
    private func ko_keyWindowRootFromScene() -> UIViewController? {
        let scenes = UIApplication.shared.connectedScenes
        let windowScenes = scenes.compactMap { $0 as? UIWindowScene }
        let windows = windowScenes.flatMap { $0.windows }
        let keyWindow = windows.first(where: { $0.isKeyWindow })
        return keyWindow?.rootViewController
    }
    
    func ko_shareToNotes(text: String, actionId: String) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            let activityVC = UIActivityViewController(activityItems: [text], applicationActivities: nil)
            activityVC.completionWithItemsHandler = { [weak self] activityType, completed, items, error in
                var code = 0
                var extra: [String: Any]?
                if completed && activityType?.rawValue == "com.apple.mobilenotes.SharingExtension" {
                    code = 1
                } else if let err = error {
                    extra = ["error": err.localizedDescription]
                }
                var payload: [String: Any] = [:]
                payload["actionId"] = actionId
                payload["extra"] = extra as Any
                self?.ko_reportShareToNotesResult(code: code, payload: payload)
            }
            if let topVC = self.ko_getKeyWindowRootViewController() {
                topVC.present(activityVC, animated: true, completion: nil)
            }
        }
    }
    
    private func ko_reportShareToNotesResult(code: Int, payload: [String: Any]) {
        let actionId = payload["actionId"] as? String ?? ""
        let extra = payload["extra"] as? [String: Any]
        ko_callNativeActionResult(action: "shareToNotes", code: code, actionId: actionId, extraData: extra)
    }
    
    func ko_callNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) {
        guard let jsString = ko_viewModel.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData) else { return }
        DispatchQueue.main.async { [weak self] in
            self?.ko_evaluateJavaScript(jsString, completion: nil)
        }
    }
    
    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        ko_viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text) { [weak self] (success: Bool, error: String?) in
            guard let self = self else { return }
            let extra: [String: Any]? = self.ko_extraFromErrorString(error)
            self.ko_callNativeActionResult(action: "saveImage", code: success ? 1 : 0, actionId: actionId, extraData: extra)
        }
    }
}
