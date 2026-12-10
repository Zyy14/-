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
    
    private lazy var ko_scriptMessageHandlers: [String: (Any) -> Void] = {
        return ko_buildScriptMessageHandlers()
    }()
    
    private lazy var ko_webActionHandlers: [String: ([String: Any], String) -> Void] = {
        return ko_buildWebActionHandlers()
    }()
    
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
        
        UIApplication.shared.isIdleTimerDisabled = true
        view.backgroundColor = .black
        
        ko_initializeWebView()
        ko_configureScrollView(ko_webView.scrollView)
        ko_attachWebViewToHierarchy()
        ko_initializeLaunchView()
        ko_initializeProgressView()
        ko_setupObserversAndGestures()
    }
    
    /// 初始化WebView实例
    private func ko_initializeWebView() {
        let config = KoWebConfiguration.ko_config()
        config.userContentController = ko_viewModel.ko_createUserContentController(self)
        ko_webView = KoWebView(frame: .zero, configuration: config)
        ko_webView.backgroundColor = .clear
        ko_webView.layer.shouldRasterize = false
        ko_webView.navigationDelegate = self
        ko_webView.uiDelegate = self
        ko_webView.allowsLinkPreview = false
        ko_webView.allowsBackForwardNavigationGestures = false
    }
    
    /// 配置ScrollView属性
    private func ko_configureScrollView(_ scrollView: UIScrollView) {
        if #available(iOS 13.0, *) {
            scrollView.automaticallyAdjustsScrollIndicatorInsets = false
        }
        let scrollConfig: [String: Any] = [
            "contentInsetAdjustmentBehavior": UIScrollView.ContentInsetAdjustmentBehavior.never,
            "showsVerticalScrollIndicator": false,
            "showsHorizontalScrollIndicator": false,
            "bounces": false,
            "alwaysBounceVertical": false,
            "delaysContentTouches": false,
            "isScrollEnabled": false
        ]
        scrollView.contentInsetAdjustmentBehavior = scrollConfig["contentInsetAdjustmentBehavior"] as! UIScrollView.ContentInsetAdjustmentBehavior
        scrollView.showsVerticalScrollIndicator = scrollConfig["showsVerticalScrollIndicator"] as! Bool
        scrollView.showsHorizontalScrollIndicator = scrollConfig["showsHorizontalScrollIndicator"] as! Bool
        scrollView.bounces = scrollConfig["bounces"] as! Bool
        scrollView.alwaysBounceVertical = scrollConfig["alwaysBounceVertical"] as! Bool
        scrollView.delaysContentTouches = scrollConfig["delaysContentTouches"] as! Bool
        scrollView.isScrollEnabled = scrollConfig["isScrollEnabled"] as! Bool
        scrollView.panGestureRecognizer.cancelsTouchesInView = false
        scrollView.keyboardDismissMode = .none
    }
    
    /// 将WebView添加到视图层级
    private func ko_attachWebViewToHierarchy() {
        ko_webView.load(URLRequest(url: ko_viewModel.ko_getInitialURL()))
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
    }
    
    /// 初始化启动页
    private func ko_initializeLaunchView() {
        let launchImage = ko_viewModel.ko_imageWithName(name: KoApp.default.ko_bStartupBgName)
        ko_launchView = UIImageView(image: launchImage)
        ko_launchView?.contentMode = .scaleAspectFill
        ko_launchView?.frame = UIScreen.main.bounds
        view.addSubview(ko_launchView!)
    }
    
    /// 初始化进度条视图
    private func ko_initializeProgressView() {
        ko_progressView = KoProgressView(frame: .zero)
        ko_progressView?.backgroundColor = .clear
        view.addSubview(ko_progressView!)
        ko_progressView?.snp.makeConstraints { make in
            make.bottom.equalTo(view.safeAreaLayoutGuide).inset(60)
            make.height.equalTo(30)
            make.leading.trailing.equalToSuperview().inset(40)
        }
    }
    
    /// 设置观察者和手势
    private func ko_setupObserversAndGestures() {
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)
        ko_webView.scrollView.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
        
        let gesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        gesture.edges = .left
        gesture.isEnabled = false
        ko_edgePanGesture = gesture
        ko_webView.addGestureRecognizer(gesture)
    }
    
    /// 处理屏幕边缘手势
    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        
        let stateMatched = recognizer.state == .ended
        guard stateMatched else { return }
        ko_evaluateJavaScript("newTppClose();", completion: nil)
    }
    
    /// 更新边缘手势识别器状态
    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        
        let gestureConfig = ko_resolveGestureConfig(["enable": enable, "type": type])
        let shouldUpdateEdges = gestureConfig["shouldUpdateEdges"] as? Bool ?? false
        if shouldUpdateEdges {
            ko_edgePanGesture?.edges = gestureConfig["edges"] as! UIRectEdge
        }
        ko_edgePanGesture?.isEnabled = gestureConfig["isEnabled"] as! Bool
    }
    
    /// 解析手势配置
    private func ko_resolveGestureConfig(_ params: [String: Bool]) -> [String: Any] {
        let enableFlag = params["enable"] ?? false
        let typeFlag = params["type"] ?? false
        var config: [String: Any] = [:]
        config["isEnabled"] = enableFlag
        config["shouldUpdateEdges"] = enableFlag
        config["edges"] = typeFlag ? UIRectEdge.left : UIRectEdge.right
        return config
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
        
        let notificationConfigs: [(Notification.Name, Selector)] = [
            (UIApplication.userDidTakeScreenshotNotification, #selector(ko_notifyScreenshotTaken)),
            (UIScreen.capturedDidChangeNotification, #selector(ko_notifyScreenRecordingChanged)),
            (UIApplication.didBecomeActiveNotification, #selector(ko_handleAppBecomeActive)),
            (UIApplication.didEnterBackgroundNotification, #selector(ko_handleAppEnterBackground)),
            (UIResponder.keyboardWillChangeFrameNotification, #selector(ko_handleKeyboardNotification(_:))),
            (Notification.Name(rawValue: "BindInviteCodeNotification"), #selector(ko_onBindInviteCode(_:)))
        ]
        notificationConfigs.forEach { config in
            NotificationCenter.default.addObserver(self, selector: config.1, name: config.0, object: nil)
        }
    }
    
    @objc func ko_onBindInviteCode(_ n: NSNotification) {
        
        guard let info = n.userInfo as? [String: Any] else { return }
        ko_handleBind(info)
    }
    
    func ko_handleBind(_ info: [String: Any]) {
        
        let jsResult = ko_viewModel.ko_handleBind(info)
        let executeBlock: (String) -> Void = { [weak self] script in
            guard let self = self else { return }
            let canExecuteNow = self.ko_didMoveToMain
            canExecuteNow ? self.ko_evaluateJavaScript(script, completion: nil) : { self.ko_jsWhenMoveToMain = script }()
        }
        jsResult.map(executeBlock)
    }
    
    /// 处理应用变为活跃状态
    @objc func ko_handleAppBecomeActive() {
        
        ko_performLifecycleAction(["state": "resumed", "disableTimer": true])
    }
    
    /// 处理应用进入后台状态
    @objc func ko_handleAppEnterBackground() {
        
        ko_performLifecycleAction(["state": "paused", "disableTimer": false])
    }
    
    /// 执行生命周期相关动作
    private func ko_performLifecycleAction(_ params: [String: Any]) {
        let disableTimer = params["disableTimer"] as? Bool ?? false
        let state = params["state"] as? String ?? ""
        if disableTimer {
            UIApplication.shared.isIdleTimerDisabled = true
        }
        let jsScript = ko_viewModel.ko_buildAppLifecycleScript(state: state)
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    /// 处理截屏事件
    @objc func ko_notifyScreenshotTaken() {
        
        ko_dispatchScreenEvent(["type": "screenshot"])
    }
    
    /// 处理屏幕录制状态变化
    @objc func ko_notifyScreenRecordingChanged() {
        
        ko_dispatchScreenEvent(["type": "recording", "isCaptured": UIScreen.main.isCaptured])
    }
    
    /// 分发屏幕事件
    private func ko_dispatchScreenEvent(_ params: [String: Any]) {
        let eventType = params["type"] as? String ?? ""
        var jsScript: String
        switch eventType {
        case "screenshot":
            jsScript = ko_viewModel.ko_buildScreenshotScript()
        case "recording":
            let isCaptured = params["isCaptured"] as? Bool ?? false
            jsScript = ko_viewModel.ko_buildScreenRecordingScript(isRecording: isCaptured)
        default:
            return
        }
        ko_evaluateJavaScript(jsScript, completion: nil)
    }
    
    /// 处理键盘显示/隐藏通知
    @objc func ko_handleKeyboardNotification(_ notification: Notification) {
        
        let keyboardParams = ko_extractKeyboardParams(notification)
        guard let params = keyboardParams else { return }
        ko_processKeyboardChange(params)
    }
    
    /// 提取键盘参数
    private func ko_extractKeyboardParams(_ notification: Notification) -> [String: Any]? {
        guard let userInfo = notification.userInfo else { return nil }
        guard let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect else { return nil }
        guard let window = UIApplication.shared.windows.first else { return nil }
        guard let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double else { return nil }
        let height = window.frame.height - endFrame.origin.y
        return ["height": height, "duration": duration]
    }
    
    /// 处理键盘变化
    private func ko_processKeyboardChange(_ params: [String: Any]) {
        let height = params["height"] as? CGFloat ?? 0
        let duration = params["duration"] as? Double ?? 0
        ko_webView.scrollView.setContentOffset(.zero, animated: false)
        let delay = height == 0 ? 0.1 : 0.0
        let actualDuration = height == 0 ? 0.0 : duration
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
            guard let self = self else { return }
            let jsScript = self.ko_viewModel.ko_buildKeyboardInsetScript(height: height, duration: actualDuration)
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
        
        let navController = ko_fetchRootNavigationController()
        guard let rootVC = navController else { return }
        let vc = ko_buildSimpleWebController(data)
        rootVC.pushViewController(vc, animated: true)
    }
    
    /// 获取根导航控制器
    private func ko_fetchRootNavigationController() -> UINavigationController? {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return nil }
        return appDelegate.window?.rootViewController as? UINavigationController
    }
    
    /// 构建简单Web控制器
    private func ko_buildSimpleWebController(_ data: [String: String]) -> KoSimpleWebViewController {
        let vc = KoSimpleWebViewController()
        let urlString = data["url"]
        vc.ko_url = urlString.flatMap { URL(string: $0) }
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
        
        URL(string: UIApplication.openSettingsURLString).map { UIApplication.shared.open($0) }
    }
    
    /// 展示应用商店评价页面
    func ko_presentAppStoreReview() {
        
        let reviewAction = ko_resolveReviewAction()
        reviewAction()
    }
    
    /// 解析评价动作
    private func ko_resolveReviewAction() -> () -> Void {
        if #available(iOS 14.0, *) {
            return { [weak self] in
                guard self != nil else { return }
                guard let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene else { return }
                SKStoreReviewController.requestReview(in: scene)
            }
        } else {
            return {
                let urlString = String(format: "https://apps.apple.com/app/id%@?action=write-review", KoApp.default.ko_appId)
                guard let url = URL(string: urlString) else { return }
                UIApplication.shared.open(url, options: [:], completionHandler: nil)
            }
        }
    }
    
    /// 切换到登录界面
    func ko_switchToLoginScreen() {
        
        let cleanupSteps: [() -> Void] = [
            { KoDependencyContainer.default.ko_userRepository.ko_clearUser() },
            { KoRemotePushService.ko_shared.ko_finish(nil) },
            { [weak self] in self?.ko_webView.navigationDelegate = nil },
            { [weak self] in self?.ko_webView.uiDelegate = nil },
            {
                guard let appdelegate = UIApplication.shared.delegate as? AppDelegate else { return }
                appdelegate.changeRootViewController()
            }
        ]
        cleanupSteps.forEach { $0() }
    }
}

extension KoWebViewController {
    
    /// 构建脚本消息处理器映射表
    private func ko_buildScriptMessageHandlers() -> [String: (Any) -> Void] {
        var handlers: [String: (Any) -> Void] = [:]
        
        handlers["EnableEdgePan"] = { [weak self] body in
            self?.ko_handleEnableEdgePan(body)
        }
        handlers["DidMoveToMainPage"] = { [weak self] _ in
            self?.ko_handleDidMoveToMainPage()
        }
        handlers["newTppClose"] = { [weak self] _ in
            self?.ko_evaluateJavaScript("newTppClose();", completion: nil)
        }
        handlers["openVipService"] = { [weak self] _ in
            self?.ko_evaluateJavaScript("openVipService();", completion: nil)
        }
        handlers["recharge"] = { [weak self] _ in
            self?.ko_evaluateJavaScript("recharge();", completion: nil)
        }
        handlers["Logout"] = { [weak self] _ in
            self?.ko_switchToLoginScreen()
        }
        handlers["OpenAppBrowser"] = { [weak self] body in
            guard let urlStr = body as? String, let url = URL(string: urlStr) else { return }
            self?.ko_presentSafariViewController(with: url)
        }
        handlers["OpenLink"] = { [weak self] body in
            guard let urlStr = body as? String, let url = URL(string: urlStr) else { return }
            self?.ko_openExternalURL(url)
        }
        handlers["LogPurchase"] = { [weak self] body in
            guard let dictionary = body as? [String: Any] else { return }
            self?.ko_viewModel.ko_logPurchase(data: dictionary)
        }
        handlers["OpenAppStoreReview"] = { [weak self] _ in
            self?.ko_presentAppStoreReview()
        }
        handlers["OpenAppSettings"] = { [weak self] _ in
            self?.ko_presentAppSettings()
        }
        handlers["OpenInternalWeb"] = { [weak self] body in
            guard let dictionary = body as? [String: String] else { return }
            self?.ko_navigateToSimpleWeb(data: dictionary)
        }
        handlers["UpdateLanguage"] = { [weak self] body in
            guard let lang = body as? String else { return }
            self?.ko_container.ko_languageService.ko_setLanguageCode(lang)
        }
        handlers["CallNativeAction"] = { [weak self] body in
            self?.ko_handleCallNativeAction(body)
        }
        handlers["OpenAppPurchase"] = { [weak self] body in
            guard let dictionary = body as? [String: Any] else { return }
            self?.ko_openInAppPurchase(data: dictionary)
        }
        
        return handlers
    }
    
    /// 处理EnableEdgePan消息
    private func ko_handleEnableEdgePan(_ body: Any) {
        guard let dict = body as? [String: Any] else { return }
        guard let enable = dict["enable"] as? String else { return }
        guard let isLeftEdge = dict["left"] as? String else { return }
        ko_updateEdgePanGesture(enable: enable == "1", type: isLeftEdge == "1")
        let shouldNotifyRecharge = enable == "1"
        guard shouldNotifyRecharge else { return }
        ko_evaluateJavaScript("HttpTool.NativeToJs('recharge')", completion: nil)
    }
    
    /// 处理DidMoveToMainPage消息
    private func ko_handleDidMoveToMainPage() {
        ko_progressView?.ko_setProgress(progress: 1)
        ko_performMainPageTransition()
        ko_didMoveToMain = true
        ko_schedulePendingJsExecution()
        ko_bindPushServiceCallbacks()
    }
    
    /// 执行主页面过渡动画
    private func ko_performMainPageTransition() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            guard let self = self else { return }
            guard let launch = self.ko_launchView else { return }
            guard launch.superview != nil else { return }
            UIView.transition(
                from: launch,
                to: self.ko_webView,
                duration: 0.1,
                options: [.transitionCrossDissolve, .curveEaseInOut]
            ) { _ in
                self.ko_launchView?.removeFromSuperview()
                self.ko_progressView?.removeFromSuperview()
                self.ko_launchView = nil
                self.ko_progressView = nil
            }
        }
    }
    
    /// 调度待执行的JS
    private func ko_schedulePendingJsExecution() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
            guard let self = self else { return }
            guard let js = self.ko_jsWhenMoveToMain else { return }
            self.ko_jsWhenMoveToMain = nil
            self.ko_evaluateJavaScript(js, completion: nil)
        }
    }
    
    /// 绑定推送服务回调
    private func ko_bindPushServiceCallbacks() {
        KoRemotePushService.ko_shared.ko_evaluateJs = { [weak self] js in
            self?.ko_evaluateJavaScript(js, completion: nil)
        }
        KoRemotePushService.ko_shared.ko_onLocalPush = { [weak self] userInfo in
            self?.ko_callNativeActionResult(
                action: "clickLocalNotification",
                code: 1,
                actionId: "0",
                extraData: userInfo
            )
        }
        KoRemotePushService.ko_shared.ko_onWebJsReady()
    }
    
    /// 处理CallNativeAction消息
    private func ko_handleCallNativeAction(_ body: Any) {
        guard let jsonString = body as? String else { return }
        guard let data = jsonString.data(using: .utf8) else { return }
        guard let dict = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return }
        guard let action = dict["action"] as? String else { return }
        guard let param = dict["param"] as? [String: Any] else { return }
        ko_handleWebAction(action, param)
    }
    
    /// 处理JavaScript消息事件
    func ko_handleScriptMessage(_ name: String, _ body: Any) {
        
        guard let handler = ko_scriptMessageHandlers[name] else { return }
        handler(body)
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
    
    /// 构建Web Action处理器映射表
    private func ko_buildWebActionHandlers() -> [String: ([String: Any], String) -> Void] {
        var handlers: [String: ([String: Any], String) -> Void] = [:]
        
        handlers["saveImage"] = { [weak self] param, actionId in
            self?.ko_processSaveImageAction(param, actionId: actionId)
        }
        handlers["shareToNotes"] = { [weak self] param, actionId in
            guard let text = param["text"] as? String else { return }
            self?.ko_shareToNotes(text: text, actionId: actionId)
        }
        handlers["sendLocalNotification"] = { [weak self] param, actionId in
            self?.ko_processSendNotificationAction(param, actionId: actionId)
        }
        handlers["silenceLogin"] = { [weak self] param, actionId in
            self?.ko_handleSilenceLogin("silenceLogin", param)
        }
        handlers["toCLogout"] = { [weak self] _, _ in
            guard self != nil else { return }
            UserDefaults.standard.set(true, forKey: "toC")
            KoDependencyContainer.default.ko_userRepository.ko_clearUser()
        }
        handlers["isTestFlightInstalled"] = { [weak self] _, actionId in
            self?.ko_checkAppInstallation(["scheme": "itms-beta://", "action": "isTestFlightInstalled", "actionId": actionId])
        }
        handlers["onPurchase"] = { [weak self] _, actionId in
            self?.ko_callNativeActionResult(action: "onPurchase", code: 1, actionId: actionId, extraData: nil)
        }
        handlers["onCreateOrder"] = { [weak self] _, actionId in
            self?.ko_container.ko_analyticsService.ko_ajCreateOrderEvent()
            self?.ko_callNativeActionResult(action: "onCreateOrder", code: 1, actionId: actionId, extraData: nil)
        }
        handlers["isWhatsAppInstalled"] = { [weak self] _, actionId in
            self?.ko_checkAppInstallation(["scheme": "whatsapp://send", "action": "isWhatsAppInstalled", "actionId": actionId])
        }
        handlers["isTelegramInstalled"] = { [weak self] _, actionId in
            self?.ko_checkAppInstallation(["scheme": "tg://resolve", "action": "isTelegramInstalled", "actionId": actionId])
        }
        
        return handlers
    }
    
    /// 处理保存图片动作
    private func ko_processSaveImageAction(_ param: [String: Any], actionId: String) {
        guard let width = param["width"] as? CGFloat else { return }
        guard let qrUrl = param["qrUrl"] as? String else { return }
        guard let text = param["text"] as? String else { return }
        ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
    }
    
    /// 处理发送通知动作
    private func ko_processSendNotificationAction(_ param: [String: Any], actionId: String) {
        let title = param["title"] as? String
        let content = param["content"] as? String
        let payload = param["payload"] as? String
        let hasValidParams = title != nil && content != nil && payload != nil
        guard hasValidParams else {
            ko_callNativeActionResult(action: "sendLocalNotification", code: 0, actionId: actionId, extraData: ["error": "Invalid parameters"])
            return
        }
        ko_sendLocalNotification(title: title!, content: content!, payload: payload!, actionId: actionId)
    }
    
    /// 检查应用安装状态
    private func ko_checkAppInstallation(_ params: [String: Any]) {
        let scheme = params["scheme"] as? String ?? ""
        let action = params["action"] as? String ?? ""
        let actionId = params["actionId"] as? String ?? ""
        var installed = false
        if let url = URL(string: scheme) {
            installed = UIApplication.shared.canOpenURL(url)
        }
        ko_callNativeActionResult(action: action, code: installed ? 1 : 0, actionId: actionId, extraData: nil)
    }
    
    func ko_handleWebAction(_ action: String, _ param: [String: Any]) {
        
        guard let actionId = param["actionId"] as? String else { return }
        guard let handler = ko_webActionHandlers[action] else { return }
        handler(param, actionId)
    }
    
    private func ko_showLoginMessage(_ message: String?) {
        
        let validMessage = [message].compactMap { $0 }.filter { !$0.isEmpty }.first
        guard let msg = validMessage else { return }
        let alert = ko_createAlertController(["message": msg, "buttonTitle": "OK".ko_localized])
        present(alert, animated: true)
    }
    
    /// 创建警告控制器
    private func ko_createAlertController(_ config: [String: Any]) -> UIAlertController {
        let message = config["message"] as? String
        let buttonTitle = config["buttonTitle"] as? String ?? "OK"
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: buttonTitle, style: .default))
        return alert
    }
    
    /// 启动应用内购买流程
    private func ko_openInAppPurchase(data: [String: Any]) {
        
        guard let goodsCode = data["goodsCode"] as? String else { return }
        ko_setupIapLogCallback()
        let param = ko_buildIapParam(data, goodsCode: goodsCode)
        SVProgressHUD.show()
        ko_container.ko_iapService.ko_startPurchase(data: param) { [weak self] status, responseData in
            self?.ko_handleIapResult(["status": status, "data": responseData as Any])
        }
    }
    
    /// 设置IAP日志回调
    private func ko_setupIapLogCallback() {
        ko_container.ko_orderRepository.ko_addLog = { [weak self] json in
            guard let self = self else { return }
            let jsScript = self.ko_viewModel.ko_buildIapLogScript(json: json)
            DispatchQueue.main.async {
                self.ko_evaluateJavaScript(jsScript, completion: nil)
            }
        }
    }
    
    /// 构建IAP参数
    private func ko_buildIapParam(_ data: [String: Any], goodsCode: String) -> [String: String] {
        var param: [String: String] = [:]
        param["goodsCode"] = goodsCode
        param["payChannel"] = "IAP"
        param["entry"] = (data["paySource"] as? String ?? "")
        param["source"] = (data["invitationId"] as? String ?? "")
        return param
    }
    
    /// 处理IAP结果
    private func ko_handleIapResult(_ result: [String: Any]) {
        let status = result["status"] as? String ?? ""
        let responseData = result["data"]
        let statusHandlers: [String: () -> Void] = [
            "success": { [weak self] in
                SVProgressHUD.dismiss()
                guard let order = responseData as? [String: Any] else { return }
                self?.ko_callNativeActionResult(action: "iapSuccess", code: 1, actionId: "0", extraData: order)
            },
            "failed": {
                let errorMessage: String
                if let message = responseData as? String {
                    errorMessage = "Purchase failed: " + message
                } else {
                    errorMessage = "Purchase failed".ko_localized
                }
                SVProgressHUD.showInfo(withStatus: errorMessage)
            }
        ]
        let defaultHandler: () -> Void = { SVProgressHUD.dismiss() }
        let handler = statusHandlers[status] ?? defaultHandler
        handler()
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any], action: String, param: [String: Any]) {
        
        let result = ko_viewModel.ko_handleLoginResponse(data: data)
        let actionId = (param["actionId"] as? String) ?? ""
        let context: [String: Any] = ["action": action, "actionId": actionId, "result": result]
        result.success ? ko_processLoginSuccess(context) : ko_processLoginFailure(context)
    }
    
    /// 处理登录成功
    private func ko_processLoginSuccess(_ context: [String: Any]) {
        let result = context["result"] as! (success: Bool, message: String?, jsScript: String?)
        let action = context["action"] as! String
        let actionId = context["actionId"] as! String
        result.jsScript.map { ko_evaluateJavaScript($0, completion: nil) }
        UserDefaults.standard.removeObject(forKey: "toC")
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
            self?.ko_callNativeActionResult(action: action, code: 1, actionId: actionId)
        }
    }
    
    /// 处理登录失败
    private func ko_processLoginFailure(_ context: [String: Any]) {
        let result = context["result"] as! (success: Bool, message: String?, jsScript: String?)
        let action = context["action"] as! String
        let actionId = context["actionId"] as! String
        ko_viewModel.ko_isNetworkAvailable { [weak self] available in
            guard let self = self else { return }
            if available {
                let hasValidMessage = result.message != nil && !result.message!.isEmpty
                let messageToShow = hasValidMessage ? result.message : "No Internet Connection".ko_localized
                self.ko_showLoginMessage(messageToShow)
            } else {
                self.ko_showNetworkAlert()
            }
            DispatchQueue.main.async {
                self.ko_callNativeActionResult(action: action, code: 0, actionId: actionId)
            }
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        
        let alertConfig: [String: Any] = [
            "title": "No Network Connection".ko_localized,
            "message": "No network connection. Please check your internet settings.".ko_localized
        ]
        let alert = ko_buildNetworkAlertController(alertConfig)
        present(alert, animated: true)
    }
    
    /// 构建网络警告控制器
    private func ko_buildNetworkAlertController(_ config: [String: Any]) -> UIAlertController {
        let title = config["title"] as? String
        let message = config["message"] as? String
        let alert = UIAlertController(title: title, message: message, preferredStyle: .alert)
        let cancelAction = UIAlertAction(title: "Cancel".ko_localized, style: .cancel)
        let settingsAction = UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            URL(string: UIApplication.openSettingsURLString).map { UIApplication.shared.open($0) }
        }
        [cancelAction, settingsAction].forEach { alert.addAction($0) }
        return alert
    }
    
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
        
        let loginContext: [String: Any] = ["action": action, "param": param]
        KoDependencyContainer.default.ko_authService.ko_manualLogin(inviteCode: nil) { [weak self] data in
            guard let self = self else { return }
            let action = loginContext["action"] as! String
            let param = loginContext["param"] as! [String: Any]
            self.ko_handleLoginResp(data, action: action, param: param)
        }
    }
    
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
        
        let notificationParams: [String: String] = ["title": title, "content": content, "payload": payload, "actionId": actionId]
        ko_executeLocalNotification(notificationParams)
    }
    
    /// 执行本地通知
    private func ko_executeLocalNotification(_ params: [String: String]) {
        let title = params["title"] ?? ""
        let content = params["content"] ?? ""
        let payload = params["payload"] ?? ""
        let actionId = params["actionId"] ?? ""
        ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload) { [weak self] success, error in
            guard let self = self else { return }
            let extra: [String: Any]? = error.map { ["error": $0] }
            self.ko_callNativeActionResult(action: "sendLocalNotification", code: success ? 1 : 0, actionId: actionId, extraData: extra)
        }
    }
    
    func ko_getKeyWindowRootViewController() -> UIViewController? {
        
        let rootVCResolver: () -> UIViewController? = {
            if #available(iOS 13.0, *) {
                let scenes = UIApplication.shared.connectedScenes
                let windowScenes = scenes.compactMap { $0 as? UIWindowScene }
                let allWindows = windowScenes.flatMap { $0.windows }
                let keyWindow = allWindows.first { $0.isKeyWindow }
                if let root = keyWindow?.rootViewController {
                    return root
                }
            }
            return UIApplication.shared.keyWindow?.rootViewController
        }
        return rootVCResolver()
    }
    
    /// 通用保存到备忘录
    func ko_shareToNotes(text: String, actionId: String) {
        
        let shareContext: [String: String] = ["text": text, "actionId": actionId]
        DispatchQueue.main.async { [weak self] in
            self?.ko_presentShareActivity(shareContext)
        }
    }
    
    /// 展示分享活动控制器
    private func ko_presentShareActivity(_ context: [String: String]) {
        let text = context["text"] ?? ""
        let actionId = context["actionId"] ?? ""
        let activityVC = UIActivityViewController(activityItems: [text], applicationActivities: nil)
        activityVC.completionWithItemsHandler = { [weak self] activityType, completed, items, error in
            let result = self?.ko_resolveShareResult(["activityType": activityType?.rawValue as Any, "completed": completed, "error": error])
            let code = result?["code"] as? Int ?? 0
            let extra = result?["extra"] as? [String: Any]
            self?.ko_callNativeActionResult(action: "shareToNotes", code: code, actionId: actionId, extraData: extra)
        }
        ko_getKeyWindowRootViewController()?.present(activityVC, animated: true)
    }
    
    /// 解析分享结果
    private func ko_resolveShareResult(_ params: [String: Any]) -> [String: Any] {
        let activityType = params["activityType"] as? String
        let completed = params["completed"] as? Bool ?? false
        let error = params["error"] as? Error
        var result: [String: Any] = [:]
        let isNotesExtension = activityType == "com.apple.mobilenotes.SharingExtension"
        let isSuccess = completed && isNotesExtension
        result["code"] = isSuccess ? 1 : 0
        if !isSuccess, let err = error {
            result["extra"] = ["error": err.localizedDescription]
        }
        return result
    }

    /// 通用回调 Flutter Web 方法
    func ko_callNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) {
        
        let resultParams: [String: Any] = ["action": action, "code": code, "actionId": actionId, "extraData": extraData as Any]
        ko_dispatchNativeActionResult(resultParams)
    }
    
    /// 分发原生动作结果
    private func ko_dispatchNativeActionResult(_ params: [String: Any]) {
        let action = params["action"] as? String ?? ""
        let code = params["code"] as? Int ?? 0
        let actionId = params["actionId"] as? String ?? ""
        let extraData = params["extraData"] as? [String: Any]
        guard let jsString = ko_viewModel.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData) else { return }
        DispatchQueue.main.async { [weak self] in
            self?.ko_evaluateJavaScript(jsString, completion: nil)
        }
    }

    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        
        let qrParams: [String: Any] = ["width": width, "qrUrl": qrUrl, "text": text, "actionId": actionId]
        ko_executeQRCodeGeneration(qrParams)
    }
    
    /// 执行二维码生成
    private func ko_executeQRCodeGeneration(_ params: [String: Any]) {
        let width = params["width"] as? CGFloat ?? 0
        let qrUrl = params["qrUrl"] as? String ?? ""
        let text = params["text"] as? String ?? ""
        let actionId = params["actionId"] as? String ?? ""
        ko_viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text) { [weak self] success, error in
            guard let self = self else { return }
            let extra: [String: Any]? = error.map { ["error": $0] }
            self.ko_callNativeActionResult(action: "saveImage", code: success ? 1 : 0, actionId: actionId, extraData: extra)
        }
    }
}
