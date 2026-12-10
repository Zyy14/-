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
    
    private lazy var ko_scriptHandlerMap: [String: (Any) -> Void] = {
        return ko_buildScriptHandlerMap()
    }()
    
    private lazy var ko_webActionHandlerMap: [String: (String, [String: Any]) -> Void] = {
        return ko_buildWebActionHandlerMap()
    }()
    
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
        UIApplication.shared.isIdleTimerDisabled = true
        view.backgroundColor = .black
        
        ko_initializeWebView()
        ko_initializeLaunchView()
        ko_initializeProgressView()
        ko_initializeEdgeGesture()
    }
    
    /// 初始化WebView
    private func ko_initializeWebView() {
        let webConfig = KoWebConfiguration.ko_config()
        webConfig.userContentController = ko_viewModel.ko_createUserContentController(self)
        
        ko_webView = KoWebView(frame: .zero, configuration: webConfig)
        ko_configureWebViewAppearance()
        ko_configureWebViewScrollBehavior()
        ko_configureWebViewGestures()
        
        let initialUrl = ko_viewModel.ko_getInitialURL()
        ko_webView.load(URLRequest(url: initialUrl))
        
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
        
        ko_webView.addObserver(self, forKeyPath: "estimatedProgress", options: .new, context: nil)
    }
    
    /// 配置WebView外观
    private func ko_configureWebViewAppearance() {
        ko_webView.backgroundColor = .clear
        ko_webView.layer.shouldRasterize = false
        ko_webView.navigationDelegate = self
        ko_webView.uiDelegate = self
        ko_webView.allowsLinkPreview = false
        ko_webView.allowsBackForwardNavigationGestures = false
    }
    
    /// 配置WebView滚动行为
    private func ko_configureWebViewScrollBehavior() {
        let scrollView = ko_webView.scrollView
        
        if #available(iOS 13.0, *) {
            scrollView.automaticallyAdjustsScrollIndicatorInsets = false
        }
        
        scrollView.contentInsetAdjustmentBehavior = .never
        scrollView.showsVerticalScrollIndicator = false
        scrollView.showsHorizontalScrollIndicator = false
        scrollView.bounces = false
        scrollView.alwaysBounceVertical = false
        scrollView.delaysContentTouches = false
        scrollView.isScrollEnabled = false
        scrollView.keyboardDismissMode = .none
        scrollView.addObserver(self, forKeyPath: "contentOffset", options: .new, context: nil)
    }
    
    /// 配置WebView手势
    private func ko_configureWebViewGestures() {
        ko_webView.scrollView.panGestureRecognizer.cancelsTouchesInView = false
    }
    
    /// 初始化启动图
    private func ko_initializeLaunchView() {
        let launchImageName = KoApp.default.ko_bStartupBgName
        let launchImage = ko_viewModel.ko_imageWithName(name: launchImageName)
        
        ko_launchView = UIImageView(image: launchImage)
        ko_launchView!.contentMode = .scaleAspectFill
        ko_launchView!.frame = UIScreen.main.bounds
        view.addSubview(ko_launchView!)
    }
    
    /// 初始化进度视图
    private func ko_initializeProgressView() {
        ko_progressView = KoProgressView(frame: .zero)
        ko_progressView?.backgroundColor = .clear
        view.addSubview(ko_progressView!)
        ko_progressView!.snp.makeConstraints { make in
            make.bottom.equalTo(view.safeAreaLayoutGuide).inset(60)
            make.height.equalTo(30)
            make.leading.trailing.equalToSuperview().inset(40)
        }
    }
    
    /// 初始化边缘手势
    private func ko_initializeEdgeGesture() {
        ko_edgePanGesture = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        ko_edgePanGesture!.edges = .left
        ko_edgePanGesture!.isEnabled = false
        ko_webView.addGestureRecognizer(ko_edgePanGesture!)
    }
    
    
    /// 处理屏幕边缘手势
    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        let gestureCompleted = recognizer.state == .ended
        guard gestureCompleted else { return }
        ko_evaluateJavaScript("newTppClose();", completion: nil)
    }
    
    /// 更新边缘手势识别器状态
    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        guard enable else {
            ko_edgePanGesture?.isEnabled = false
            return
        }
        
        let edgeDirection: UIRectEdge = type ? .left : .right
        ko_edgePanGesture?.edges = edgeDirection
        ko_edgePanGesture?.isEnabled = true
    }
    
    public override func observeValue(forKeyPath keyPath: String?, of object: Any?, change: [NSKeyValueChangeKey : Any]?, context: UnsafeMutableRawPointer?) {
        let observerActions: [String: () -> Void] = [
            "estimatedProgress": { [weak self] in
                self?.ko_handleProgressChange()
            },
            "contentOffset": { [weak self] in
                self?.ko_handleContentOffsetChange()
            }
        ]
        
        guard let path = keyPath, let action = observerActions[path] else { return }
        action()
    }
    
    /// 处理进度变化
    private func ko_handleProgressChange() {
        let currentProgress = ko_webView.estimatedProgress
        let adjustedProgress = max(0, currentProgress - 0.05)
        ko_progressView?.ko_setProgress(progress: adjustedProgress, animated: true)
    }
    
    /// 处理内容偏移变化
    private func ko_handleContentOffsetChange() {
        let offsetY = ko_webView.scrollView.contentOffset.y
        let isResetting = ko_viewModel.ko_isRestoringOffset
        let needsReset = offsetY != 0 && !isResetting
        
        guard needsReset else { return }
        
        ko_viewModel.ko_isRestoringOffset = true
        ko_webView.scrollView.setContentOffset(.zero, animated: false)
        ko_viewModel.ko_isRestoringOffset = false
    }
    
    /// 执行JavaScript脚本
    func ko_evaluateJavaScript(_ script: String, completion: ( () -> Void)?) {
        let jsCompletion: (Any?, Error?) -> Void = { _, _ in
            completion?()
        }
        ko_webView.evaluateJavaScript(script, completionHandler: jsCompletion)
    }
}

extension KoWebViewController {
    /// 设置系统通知监听
    fileprivate func ko_setupNotifications() {
        let notificationBindings: [(Notification.Name, Selector)] = [
            (UIApplication.userDidTakeScreenshotNotification, #selector(ko_notifyScreenshotTaken)),
            (UIScreen.capturedDidChangeNotification, #selector(ko_notifyScreenRecordingChanged)),
            (UIApplication.didBecomeActiveNotification, #selector(ko_handleAppBecomeActive)),
            (UIApplication.didEnterBackgroundNotification, #selector(ko_handleAppEnterBackground)),
            (UIResponder.keyboardWillChangeFrameNotification, #selector(ko_handleKeyboardNotification(_:))),
            (Notification.Name(rawValue: "BindInviteCodeNotification"), #selector(ko_onBindInviteCode(_:)))
        ]
        
        let notificationCenter = NotificationCenter.default
        notificationBindings.forEach { binding in
            notificationCenter.addObserver(self, selector: binding.1, name: binding.0, object: nil)
        }
    }
    
    @objc func ko_onBindInviteCode(_ n: NSNotification) {
        guard let bindInfo = n.userInfo as? Dictionary<String, Any> else { return }
        ko_handleBind(bindInfo)
    }
    
    func ko_handleBind(_ info: [String: Any]) {
        guard let bindScript = ko_viewModel.ko_handleBind(info) else { return }
        
        let executeImmediate = ko_didMoveToMain
        guard executeImmediate else {
            ko_jsWhenMoveToMain = bindScript
            return
        }
        ko_evaluateJavaScript(bindScript, completion: nil)
    }
    
    /// 处理应用变为活跃状态
    @objc func ko_handleAppBecomeActive() {
        UIApplication.shared.isIdleTimerDisabled = true
        ko_dispatchLifecycleEvent(state: "resumed")
    }
    
    /// 处理应用进入后台状态
    @objc func ko_handleAppEnterBackground() {
        ko_dispatchLifecycleEvent(state: "paused")
    }
    
    /// 分发生命周期事件
    private func ko_dispatchLifecycleEvent(state: String) {
        let lifecycleScript = ko_viewModel.ko_buildAppLifecycleScript(state: state)
        ko_evaluateJavaScript(lifecycleScript, completion: nil)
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
        guard let keyboardInfo = ko_extractKeyboardInfo(notification: notification) else { return }
        
        ko_webView.scrollView.setContentOffset(.zero, animated: false)
        
        let keyboardHeight = keyboardInfo["height"] as! CGFloat
        let animDuration = keyboardInfo["duration"] as! Double
        let delayTime = keyboardHeight == 0 ? 0.1 : 0.0
        
        DispatchQueue.main.asyncAfter(deadline: DispatchTime.now() + delayTime) { [weak self] in
            self?.ko_notifyKeyboardChange(height: keyboardHeight, duration: animDuration)
        }
    }
    
    /// 提取键盘信息
    private func ko_extractKeyboardInfo(notification: Notification) -> [String: Any]? {
        guard let userInfo = notification.userInfo else { return nil }
        guard let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect else { return nil }
        guard let window = UIApplication.shared.windows.first else { return nil }
        guard let duration = userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double else { return nil }
        
        let calculatedHeight = window.frame.height - endFrame.origin.y
        return ["height": calculatedHeight, "duration": duration]
    }
    
    /// 通知键盘变化
    private func ko_notifyKeyboardChange(height: CGFloat, duration: Double) {
        let effectiveDuration = height == 0 ? 0 : duration
        let jsScript = ko_viewModel.ko_buildKeyboardInsetScript(height: height, duration: effectiveDuration)
        ko_evaluateJavaScript(jsScript, completion: nil)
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
        guard let navigationRoot = ko_findNavigationController() else { return }
        
        let simpleWebVC = ko_createSimpleWebController(data: data)
        navigationRoot.pushViewController(simpleWebVC, animated: true)
    }
    
    /// 查找导航控制器
    private func ko_findNavigationController() -> UINavigationController? {
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return nil }
        return appDelegate.window?.rootViewController as? UINavigationController
    }
    
    /// 创建简单Web控制器
    private func ko_createSimpleWebController(data: [String: String]) -> KoSimpleWebViewController {
        let controller = KoSimpleWebViewController()
        
        let urlString = data["url"]
        controller.ko_url = urlString.flatMap { URL(string: $0) }
        controller.ko_prefersNavigationBarHidden = data["show"] != "1"
        controller.title = data["title"] ?? ""
        
        return controller
    }
    
    /// 展示Safari浏览器控制器
    func ko_presentSafariViewController(with url: URL) {
        let safariController = SFSafariViewController(url: url)
        present(safariController, animated: true)
    }
    
    /// 打开外部URL
    func ko_openExternalURL(_ url: URL) {
        UIApplication.shared.open(url, options: [:], completionHandler: nil)
    }
    
    /// 打开应用设置页面
    func ko_presentAppSettings() {
        guard let settingsUrl = URL(string: UIApplication.openSettingsURLString) else { return }
        UIApplication.shared.open(settingsUrl)
    }
    
    /// 展示应用商店评价页面
    func ko_presentAppStoreReview() {
        let requestReviewAction: () -> Void
        
        if #available(iOS 14.0, *) {
            requestReviewAction = {
                guard let windowScene = UIApplication.shared.connectedScenes.first as? UIWindowScene else { return }
                SKStoreReviewController.requestReview(in: windowScene)
            }
        } else {
            requestReviewAction = {
                let reviewUrlString = String(format: "https://apps.apple.com/app/id%@?action=write-review", KoApp.default.ko_appId)
                guard let reviewUrl = URL(string: reviewUrlString) else { return }
                UIApplication.shared.open(reviewUrl, options: [:], completionHandler: nil)
            }
        }
        
        requestReviewAction()
    }
    
    /// 切换到登录界面
    func ko_switchToLoginScreen() {
        let cleanupActions: [() -> Void] = [
            { KoDependencyContainer.default.ko_userRepository.ko_clearUser() },
            { KoRemotePushService.ko_shared.ko_finish(nil) },
            { [weak self] in self?.ko_webView.navigationDelegate = nil },
            { [weak self] in self?.ko_webView.uiDelegate = nil }
        ]
        
        cleanupActions.forEach { $0() }
        
        guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return }
        appDelegate.changeRootViewController()
    }
}

extension KoWebViewController {
    /// 构建脚本处理器映射表
    private func ko_buildScriptHandlerMap() -> [String: (Any) -> Void] {
        var handlers: [String: (Any) -> Void] = [:]
        
        handlers["EnableEdgePan"] = { [weak self] body in
            self?.ko_handleEnableEdgePan(body: body)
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
            guard let dict = body as? [String: Any] else { return }
            self?.ko_viewModel.ko_logPurchase(data: dict)
        }
        handlers["OpenAppStoreReview"] = { [weak self] _ in
            self?.ko_presentAppStoreReview()
        }
        handlers["OpenAppSettings"] = { [weak self] _ in
            self?.ko_presentAppSettings()
        }
        handlers["OpenInternalWeb"] = { [weak self] body in
            guard let dict = body as? [String: String] else { return }
            self?.ko_navigateToSimpleWeb(data: dict)
        }
        handlers["UpdateLanguage"] = { [weak self] body in
            guard let lang = body as? String else { return }
            self?.ko_container.ko_languageService.ko_setLanguageCode(lang)
        }
        handlers["CallNativeAction"] = { [weak self] body in
            self?.ko_handleCallNativeAction(body: body)
        }
        handlers["OpenAppPurchase"] = { [weak self] body in
            
        }
        
        return handlers
    }
    
    /// 处理JavaScript消息事件
    func ko_handleScriptMessage(_ name: String, _ body: Any) {
        guard let handler = ko_scriptHandlerMap[name] else { return }
        handler(body)
    }
    
    /// 处理EnableEdgePan消息
    private func ko_handleEnableEdgePan(body: Any) {
        guard let dict = body as? [String: Any] else { return }
        guard let enableStr = dict["enable"] as? String else { return }
        guard let leftStr = dict["left"] as? String else { return }
        
        let isEnabled = enableStr == "1"
        let isLeftEdge = leftStr == "1"
        
        ko_updateEdgePanGesture(enable: isEnabled, type: isLeftEdge)
        
        guard isEnabled else { return }
        ko_evaluateJavaScript("HttpTool.NativeToJs('recharge')", completion: nil)
    }
    
    /// 处理DidMoveToMainPage消息
    private func ko_handleDidMoveToMainPage() {
        ko_progressView?.ko_setProgress(progress: 1)
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in
            self?.ko_performLaunchTransition()
        }
        
        ko_didMoveToMain = true
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
            self?.ko_executePendingScript()
        }
        
        ko_setupPushServiceCallbacks()
        KoRemotePushService.ko_shared.ko_onWebJsReady()
    }
    
    /// 执行启动页过渡动画
    private func ko_performLaunchTransition() {
        guard let launchView = ko_launchView else { return }
        guard launchView.superview != nil else { return }
        
        UIView.transition(
            from: launchView,
            to: ko_webView,
            duration: 0.1,
            options: [.transitionCrossDissolve, .curveEaseInOut]
        ) { [weak self] _ in
            self?.ko_launchView?.removeFromSuperview()
            self?.ko_progressView?.removeFromSuperview()
            self?.ko_launchView = nil
            self?.ko_progressView = nil
        }
    }
    
    /// 执行待处理的脚本
    private func ko_executePendingScript() {
        guard let pendingScript = ko_jsWhenMoveToMain else { return }
        ko_jsWhenMoveToMain = nil
        ko_evaluateJavaScript(pendingScript, completion: nil)
    }
    
    /// 设置推送服务回调
    private func ko_setupPushServiceCallbacks() {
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
    }
    
    /// 处理CallNativeAction消息
    private func ko_handleCallNativeAction(body: Any) {
        guard let jsonString = body as? String else { return }
        guard let jsonData = jsonString.data(using: .utf8) else { return }
        guard let parsedDict = try? JSONSerialization.jsonObject(with: jsonData) as? [String: Any] else { return }
        guard let action = parsedDict["action"] as? String else { return }
        guard let param = parsedDict["param"] as? [String: Any] else { return }
        
        ko_handleWebAction(action, param)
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
    /// 构建Web动作处理器映射表
    private func ko_buildWebActionHandlerMap() -> [String: (String, [String: Any]) -> Void] {
        var handlers: [String: (String, [String: Any]) -> Void] = [:]
        
        handlers["saveImage"] = { [weak self] actionId, param in
            self?.ko_handleSaveImageAction(actionId: actionId, param: param)
        }
        handlers["shareToNotes"] = { [weak self] actionId, param in
            guard let text = param["text"] as? String else { return }
            self?.ko_shareToNotes(text: text, actionId: actionId)
        }
        handlers["sendLocalNotification"] = { [weak self] actionId, param in
            self?.ko_handleSendNotificationAction(actionId: actionId, param: param)
        }
        handlers["silenceLogin"] = { [weak self] _, param in
            self?.ko_handleSilenceLogin("silenceLogin", param)
        }
        handlers["toCLogout"] = { _, _ in
            UserDefaults.standard.set(true, forKey: "toC")
            KoDependencyContainer.default.ko_userRepository.ko_clearUser()
        }
        handlers["isTestFlightInstalled"] = { [weak self] actionId, _ in
            self?.ko_handleTestFlightCheck(actionId: actionId)
        }
        handlers["isWhatsAppInstalled"] = { [weak self] actionId, _ in
            var installed = false
            if let url = URL(string: "whatsapp://send") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            self?.ko_callNativeActionResult(action: "isWhatsAppInstalled", code: installed ? 1 : 0, actionId: actionId, extraData: nil)
        }
        handlers["isTelegramInstalled"] = { [weak self] actionId, _ in
            var installed = false
            if let url = URL(string: "tg://resolve") {
                installed = UIApplication.shared.canOpenURL(url)
            }
            self?.ko_callNativeActionResult(action: "isTelegramInstalled", code: installed ? 1 : 0, actionId: actionId, extraData: nil)
        }
        handlers["onPurchase"] = { [weak self] actionId, _ in
            self?.ko_callNativeActionResult(action: "onPurchase", code: 1, actionId: actionId, extraData: nil)
        }
        handlers["onCreateOrder"] = { [weak self] actionId, _ in
            self?.ko_container.ko_analyticsService.ko_ajCreateOrderEvent()
            self?.ko_callNativeActionResult(action: "onCreateOrder", code: 1, actionId: actionId, extraData: nil)
        }
        
        return handlers
    }
    
    func ko_handleWebAction(_ action: String, _ param: [String: Any]) {
        guard let actionId = param["actionId"] as? String else { return }
        guard let handler = ko_webActionHandlerMap[action] else { return }
        handler(actionId, param)
    }
    
    /// 处理保存图片动作
    private func ko_handleSaveImageAction(actionId: String, param: [String: Any]) {
        guard let width = param["width"] as? CGFloat else { return }
        guard let qrUrl = param["qrUrl"] as? String else { return }
        guard let text = param["text"] as? String else { return }
        ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, actionId: actionId)
    }
    
    /// 处理发送通知动作
    private func ko_handleSendNotificationAction(actionId: String, param: [String: Any]) {
        guard let title = param["title"] as? String,
              let content = param["content"] as? String,
              let payload = param["payload"] as? String else {
            ko_callNativeActionResult(action: "sendLocalNotification", code: 0, actionId: actionId, extraData: ["error": "Invalid parameters"])
            return
        }
        ko_sendLocalNotification(title: title, content: content, payload: payload, actionId: actionId)
    }
    
    /// 处理TestFlight检查
    private func ko_handleTestFlightCheck(actionId: String) {
        var isInstalled = false
        let testFlightUrl = URL(string: "itms-beta://")
        
        if let url = testFlightUrl {
            isInstalled = UIApplication.shared.canOpenURL(url)
        }
        
        let resultCode = isInstalled ? 1 : 0
        ko_callNativeActionResult(action: "isTestFlightInstalled", code: resultCode, actionId: actionId, extraData: nil)
    }
    
    private func ko_showLoginMessage(_ message: String?) {
        guard let displayMessage = message else { return }
        guard !displayMessage.isEmpty else { return }
        
        let alertController = UIAlertController(title: nil, message: displayMessage, preferredStyle: .alert)
        let confirmAction = UIAlertAction(title: "OK".ko_localized, style: .default)
        alertController.addAction(confirmAction)
        present(alertController, animated: true)
    }
    
    /// 构建购买参数
    private func ko_buildPurchaseParams(goodsCode: String, data: [String: Any]) -> [String: String] {
        var params: [String: String] = [:]
        params["goodsCode"] = goodsCode
        params["payChannel"] = "IAP"
        params["entry"] = (data["paySource"] as? String) ?? ""
        params["source"] = (data["invitationId"] as? String) ?? ""
        return params
    }
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any], action: String, param: [String: Any]) {
        let loginResult = ko_viewModel.ko_handleLoginResponse(data: data)
        let extractedActionId = (param["actionId"] as? String) ?? ""
        
        guard loginResult.success else {
            ko_handleLoginFailure(result: loginResult, action: action, actionId: extractedActionId)
            return
        }
        
        ko_handleLoginSuccess(result: loginResult, action: action, actionId: extractedActionId)
    }
    
    /// 处理登录成功
    private func ko_handleLoginSuccess(result: (success: Bool, message: String?, jsScript: String?), action: String, actionId: String) {
        if let script = result.jsScript {
            ko_evaluateJavaScript(script, completion: nil)
        }
        
        UserDefaults.standard.removeObject(forKey: "toC")
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
            self?.ko_callNativeActionResult(action: action, code: 1, actionId: actionId, extraData: nil)
        }
    }
    
    /// 处理登录失败
    private func ko_handleLoginFailure(result: (success: Bool, message: String?, jsScript: String?), action: String, actionId: String) {
        ko_viewModel.ko_isNetworkAvailable { [weak self] networkAvailable in
            guard let self = self else { return }
            
            self.ko_displayLoginError(networkAvailable: networkAvailable, message: result.message)
            
            DispatchQueue.main.async {
                self.ko_callNativeActionResult(action: action, code: 0, actionId: actionId, extraData: nil)
            }
        }
    }
    
    /// 显示登录错误
    private func ko_displayLoginError(networkAvailable: Bool, message: String?) {
        guard networkAvailable else {
            ko_showNetworkAlert()
            return
        }
        
        let errorMessage = (message?.isEmpty == false) ? message : "No Internet Connection".ko_localized
        ko_showLoginMessage(errorMessage)
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        let alertTitle = "No Network Connection".ko_localized
        let alertMessage = "No network connection. Please check your internet settings.".ko_localized
        
        let alertController = UIAlertController(title: alertTitle, message: alertMessage, preferredStyle: .alert)
        
        let cancelAction = UIAlertAction(title: "Cancel".ko_localized, style: .cancel)
        let settingsAction = UIAlertAction(title: "Open Settings".ko_localized, style: .default) { _ in
            guard let settingsUrl = URL(string: UIApplication.openSettingsURLString) else { return }
            UIApplication.shared.open(settingsUrl)
        }
        
        alertController.addAction(cancelAction)
        alertController.addAction(settingsAction)
        present(alertController, animated: true)
    }
    
    
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
        let loginCompletion: ([String: Any]) -> Void = { [weak self] responseData in
            self?.ko_handleLoginResp(responseData, action: action, param: param)
        }
        KoDependencyContainer.default.ko_authService.ko_manualLogin(inviteCode: nil, completion: loginCompletion)
    }
    
    // 通知发送
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
        let notificationCallback: (Bool, String?) -> Void = { [weak self] success, errorMsg in
            let resultCode = success ? 1 : 0
            let extraData = errorMsg.map { ["error": $0] as [String: Any] }
            self?.ko_callNativeActionResult(action: "sendLocalNotification", code: resultCode, actionId: actionId, extraData: extraData)
        }
        
        ko_viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload, completion: notificationCallback)
    }
    
    func ko_getKeyWindowRootViewController() -> UIViewController? {
        if #available(iOS 13.0, *) {
            let windowScenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
            let allWindows = windowScenes.flatMap { $0.windows }
            let keyWindow = allWindows.first { $0.isKeyWindow }
            if let rootController = keyWindow?.rootViewController {
                return rootController
            }
        }
        return UIApplication.shared.keyWindow?.rootViewController
    }
    
    /// 通用保存到备忘录
    func ko_shareToNotes(text: String, actionId: String) {
        let shareAction: () -> Void = { [weak self] in
            guard let self = self else { return }
            
            let shareController = UIActivityViewController(activityItems: [text], applicationActivities: nil)
            
            shareController.completionWithItemsHandler = { [weak self] activityType, completed, _, error in
                self?.ko_handleShareCompletion(activityType: activityType, completed: completed, error: error, actionId: actionId)
            }
            
            guard let presentingController = self.ko_getKeyWindowRootViewController() else { return }
            presentingController.present(shareController, animated: true, completion: nil)
        }
        
        DispatchQueue.main.async(execute: shareAction)
    }
    
    /// 处理分享完成
    private func ko_handleShareCompletion(activityType: UIActivity.ActivityType?, completed: Bool, error: Error?, actionId: String) {
        let isNotesShare = activityType?.rawValue == "com.apple.mobilenotes.SharingExtension"
        let shareSucceeded = completed && isNotesShare
        
        let resultCode = shareSucceeded ? 1 : 0
        var extraData: [String: Any]?
        
        if let shareError = error {
            extraData = ["error": shareError.localizedDescription]
        }
        
        ko_callNativeActionResult(action: "shareToNotes", code: resultCode, actionId: actionId, extraData: extraData)
    }

    /// 通用回调 Flutter Web 方法
    func ko_callNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) {
        guard let callbackScript = ko_viewModel.ko_buildNativeActionResult(action: action, code: code, actionId: actionId, extraData: extraData) else { return }
        
        let executeCallback: () -> Void = { [weak self] in
            self?.ko_evaluateJavaScript(callbackScript, completion: nil)
        }
        DispatchQueue.main.async(execute: executeCallback)
    }

    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        let saveCompletion: (Bool, String?) -> Void = { [weak self] saveSuccess, errorMessage in
            let resultCode = saveSuccess ? 1 : 0
            let errorData = errorMessage.map { ["error": $0] as [String: Any] }
            self?.ko_callNativeActionResult(action: "saveImage", code: resultCode, actionId: actionId, extraData: errorData)
        }
        
        ko_viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, completion: saveCompletion)
    }
}
