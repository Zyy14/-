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
        defer {
            ko_setupWebViewObservers()
            ko_setupEdgeGesture()
        }
        
        let idleDisabled = true
        UIApplication.shared.isIdleTimerDisabled = idleDisabled
        let bgColor = UIColor.black
        view.backgroundColor = bgColor
        
        ko_setupWebView()
        ko_setupLaunchImageView()
        ko_setupProgressIndicator()
    }
    
    /// 设置WebView实例
    private func ko_setupWebView() {
        let webConfig = KoWebConfiguration.ko_config()
        let contentController = ko_viewModel.ko_createUserContentController(self)
        webConfig.userContentController = contentController
        
        let webInstance = KoWebView(frame: .zero, configuration: webConfig)
        let clearBg = UIColor.clear
        webInstance.backgroundColor = clearBg
        let rasterizeDisabled = false
        webInstance.layer.shouldRasterize = rasterizeDisabled
        webInstance.navigationDelegate = self
        webInstance.uiDelegate = self
        
        ko_configureScrollView(webInstance.scrollView)
        
        let linkPreviewDisabled = false
        webInstance.allowsLinkPreview = linkPreviewDisabled
        let gestureNavDisabled = false
        webInstance.allowsBackForwardNavigationGestures = gestureNavDisabled
        
        let initialURL = ko_viewModel.ko_getInitialURL()
        let initialRequest = URLRequest(url: initialURL)
        webInstance.load(initialRequest)
        
        ko_webView = webInstance
        
        view.addSubview(ko_webView)
        ko_webView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
    }
    
    /// 配置ScrollView属性
    private func ko_configureScrollView(_ scrollView: UIScrollView) {
        if #available(iOS 13.0, *) {
            let autoAdjustDisabled = false
            scrollView.automaticallyAdjustsScrollIndicatorInsets = autoAdjustDisabled
        }
        
        let insetBehavior = UIScrollView.ContentInsetAdjustmentBehavior.never
        scrollView.contentInsetAdjustmentBehavior = insetBehavior
        
        let verticalIndicator = false
        scrollView.showsVerticalScrollIndicator = verticalIndicator
        let horizontalIndicator = false
        scrollView.showsHorizontalScrollIndicator = horizontalIndicator
        let bouncesEnabled = false
        scrollView.bounces = bouncesEnabled
        let verticalBounce = false
        scrollView.alwaysBounceVertical = verticalBounce
        let scrollEnabled = false
        scrollView.isScrollEnabled = scrollEnabled
        
        let panGesture = scrollView.panGestureRecognizer
        let touchesDisabled = false
        panGesture.cancelsTouchesInView = touchesDisabled
        let touchDelayDisabled = false
        scrollView.delaysContentTouches = touchDelayDisabled
        
        let keyboardMode = UIScrollView.KeyboardDismissMode.none
        scrollView.keyboardDismissMode = keyboardMode
        
        let keyPathString = "contentOffset"
        let observeOptions: NSKeyValueObservingOptions = .new
        let observeContext: UnsafeMutableRawPointer? = nil
        scrollView.addObserver(self, forKeyPath: keyPathString, options: observeOptions, context: observeContext)
    }
    
    /// 设置启动图
    private func ko_setupLaunchImageView() {
        let imageName = KoApp.default.ko_bStartupBgName
        let launchImage = ko_viewModel.ko_imageWithName(name: imageName)
        let imageView = UIImageView(image: launchImage)
        
        let contentMode = UIView.ContentMode.scaleAspectFill
        imageView.contentMode = contentMode
        let screenBounds = UIScreen.main.bounds
        imageView.frame = screenBounds
        
        ko_launchView = imageView
        view.addSubview(ko_launchView!)
    }
    
    /// 设置进度指示器
    private func ko_setupProgressIndicator() {
        let progressInstance = KoProgressView(frame: .zero)
        let transparentBg = UIColor.clear
        progressInstance.backgroundColor = transparentBg
        
        ko_progressView = progressInstance
        view.addSubview(ko_progressView!)
        
        ko_progressView!.snp.makeConstraints { make in
            make.bottom.equalTo(view.safeAreaLayoutGuide).inset(60)
            make.height.equalTo(30)
            make.leading.trailing.equalToSuperview().inset(40)
        }
    }
    
    /// 设置WebView观察者
    private func ko_setupWebViewObservers() {
        let progressKeyPath = "estimatedProgress"
        let observeOptions: NSKeyValueObservingOptions = .new
        let observeContext: UnsafeMutableRawPointer? = nil
        ko_webView.addObserver(self, forKeyPath: progressKeyPath, options: observeOptions, context: observeContext)
    }
    
    /// 设置边缘手势识别器
    private func ko_setupEdgeGesture() {
        let edgeRecognizer = UIScreenEdgePanGestureRecognizer(target: self, action: #selector(ko_handleEdgePan(_:)))
        let edgeDirection = UIRectEdge.left
        edgeRecognizer.edges = edgeDirection
        let gestureDisabled = false
        edgeRecognizer.isEnabled = gestureDisabled
        
        ko_edgePanGesture = edgeRecognizer
        ko_webView.addGestureRecognizer(ko_edgePanGesture!)
    }
    
    
    /// 处理屏幕边缘手势
    @objc func ko_handleEdgePan(_ recognizer: UIScreenEdgePanGestureRecognizer) {
        let stateValidator: (UIGestureRecognizer.State) -> Bool = { currentState in
            let completedState = UIGestureRecognizer.State.ended
            let isValid = (currentState == completedState)
            return isValid
        }
        
        let recognizerState = recognizer.state
        let shouldProceed = stateValidator(recognizerState)
        
        guard shouldProceed else { return }
        
        let commandMap: [String: String] = [
            "action": "newTppClose();"
        ]
        
        guard let jsCommand = commandMap["action"] else { return }
        
        let executor: (String, (() -> Void)?) -> Void = { [weak self] script, handler in
            guard let self = self else { return }
            self.ko_evaluateJavaScript(script, completion: handler)
        }
        
        let completionHandler: (() -> Void)? = nil
        executor(jsCommand, completionHandler)
    }
    
    /// 更新边缘手势识别器状态
    func ko_updateEdgePanGesture(enable: Bool, type: Bool) {
        guard let gestureRecognizer = ko_edgePanGesture else { return }
        
        switch enable {
        case true:
            let edgeDirection = type ? UIRectEdge.left : UIRectEdge.right
            gestureRecognizer.edges = edgeDirection
            gestureRecognizer.isEnabled = true
        case false:
            gestureRecognizer.isEnabled = false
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
        let methodName = "evaluateJavaScript:completionHandler:"
        let methodSelector = NSSelectorFromString(methodName)
        
        let canRespond = ko_webView.responds(to: methodSelector)
        guard canRespond else { return }
        
        guard let methodImplementation = ko_webView.method(for: methodSelector) else { return }
        
        typealias JSEvalFunction = @convention(c) (AnyObject, Selector, String, @escaping (Any?, Error?) -> Void) -> Void
        let jsFunction = unsafeBitCast(methodImplementation, to: JSEvalFunction.self)
        
        let resultHandler: (Any?, Error?) -> Void = { _, _ in
            guard let completionBlock = completion else { return }
            completionBlock()
        }
        
        jsFunction(ko_webView, methodSelector, script, resultHandler)
    }
}

extension KoWebViewController {
    /// 设置系统通知监听
    fileprivate func ko_setupNotifications() {
        let notificationMappings: [(Selector, Notification.Name)] = [
            (#selector(ko_notifyScreenshotTaken), UIApplication.userDidTakeScreenshotNotification),
            (#selector(ko_notifyScreenRecordingChanged), UIScreen.capturedDidChangeNotification),
            (#selector(ko_handleAppBecomeActive), UIApplication.didBecomeActiveNotification),
            (#selector(ko_handleAppEnterBackground), UIApplication.didEnterBackgroundNotification),
            (#selector(ko_handleKeyboardNotification(_:)), UIResponder.keyboardWillChangeFrameNotification),
            (#selector(ko_onBindInviteCode(_:)), Notification.Name(rawValue: "BindInviteCodeNotification"))
        ]
        
        let notificationCenter = NotificationCenter.default
        let observerTarget = self
        let observerObject: Any? = nil
        
        notificationMappings.forEach { selectorMethod, notificationName in
            notificationCenter.addObserver(observerTarget, selector: selectorMethod, name: notificationName, object: observerObject)
        }
    }
    
    @objc func ko_onBindInviteCode(_ n: NSNotification) {
        let dataExtractor: (NSNotification) -> [String: Any]? = { notification in
            guard let info = notification.userInfo else { return nil }
            guard let data = info as? Dictionary<String, Any> else { return nil }
            return data
        }
        
        guard let extractedData = dataExtractor(n) else { return }
        
        let bindProcessor: ([String: Any]) -> Void = { [weak self] bindInfo in
            guard let self = self else { return }
            self.ko_handleBind(bindInfo)
        }
        
        bindProcessor(extractedData)
    }
    
    func ko_handleBind(_ info: [String: Any]) {
        let scriptGenerator: ([String: Any]) -> String? = { [weak self] bindInfo in
            guard let self = self else { return nil }
            return self.ko_viewModel.ko_handleBind(bindInfo)
        }
        
        guard let generatedScript = scriptGenerator(info) else { return }
        
        let scriptHandlers: [Bool: (String) -> Void] = [
            true: { [weak self] script in
                guard let self = self else { return }
                let noHandler: (() -> Void)? = nil
                self.ko_evaluateJavaScript(script, completion: noHandler)
            },
            false: { [weak self] script in
                guard let self = self else { return }
                self.ko_jsWhenMoveToMain = script
            }
        ]
        
        let hasReachedMain = ko_didMoveToMain
        guard let handler = scriptHandlers[hasReachedMain] else { return }
        handler(generatedScript)
    }
    
    /// 处理应用变为活跃状态
    @objc func ko_handleAppBecomeActive() {
        let operations: [() -> Void] = [
            { [weak self] in
                guard let self = self else { return }
                let idleTimerDisabled = true
                let appInstance = UIApplication.shared
                appInstance.isIdleTimerDisabled = idleTimerDisabled
            },
            { [weak self] in
                guard let self = self else { return }
                let stateString = "resumed"
                let lifecycleScript = self.ko_viewModel.ko_buildAppLifecycleScript(state: stateString)
                let noHandler: (() -> Void)? = nil
                self.ko_evaluateJavaScript(lifecycleScript, completion: noHandler)
            }
        ]
        operations.forEach { $0() }
    }
    
    /// 处理应用进入后台状态
    @objc func ko_handleAppEnterBackground() {
        let scriptBuilder: (String) -> String = { [weak self] state in
            guard let self = self else { return "" }
            return self.ko_viewModel.ko_buildAppLifecycleScript(state: state)
        }
        
        let backgroundState = "paused"
        let jsScript = scriptBuilder(backgroundState)
        
        guard !jsScript.isEmpty else { return }
        
        let completionHandler: (() -> Void)? = nil
        ko_evaluateJavaScript(jsScript, completion: completionHandler)
    }
    
    /// 处理截屏事件
    @objc func ko_notifyScreenshotTaken() {
        let scriptGenerator: () -> String = { [weak self] in
            guard let self = self else { return "" }
            return self.ko_viewModel.ko_buildScreenshotScript()
        }
        
        let generatedScript = scriptGenerator()
        
        defer {
            let completionBlock: (() -> Void)? = nil
            ko_evaluateJavaScript(generatedScript, completion: completionBlock)
        }
    }
    
    /// 处理屏幕录制状态变化
    @objc func ko_notifyScreenRecordingChanged() {
        let captureDetector: () -> Bool = {
            let primaryScreen = UIScreen.main
            let isCaptured = primaryScreen.isCaptured
            return isCaptured
        }
        
        let recordingActive = captureDetector()
        let scriptContent = ko_viewModel.ko_buildScreenRecordingScript(isRecording: recordingActive)
        
        let executeScript: (String) -> Void = { [weak self] script in
            guard let self = self else { return }
            let noCompletion: (() -> Void)? = nil
            self.ko_evaluateJavaScript(script, completion: noCompletion)
        }
        
        executeScript(scriptContent)
    }
    
    /// 处理键盘显示/隐藏通知
    @objc func ko_handleKeyboardNotification(_ notification: Notification) {
        let keyExtractor: (Notification) -> (CGRect, UIWindow, Double)? = { notif in
            guard let info = notif.userInfo else { return nil }
            guard let frame = info[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect else { return nil }
            guard let win = UIApplication.shared.windows.first else { return nil }
            guard let dur = info[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double else { return nil }
            return (frame, win, dur)
        }
        
        guard let (endFrame, window, duration) = keyExtractor(notification) else { return }
        
        let heightCalculator: (CGRect, UIWindow) -> CGFloat = { frame, win in
            let windowHeight = win.frame.height
            let frameOriginY = frame.origin.y
            let calculatedHeight = windowHeight - frameOriginY
            return calculatedHeight
        }
        
        let keyboardHeight = heightCalculator(endFrame, window)
        
        let scrollResetter: () -> Void = { [weak self] in
            guard let self = self else { return }
            let zeroOffset = CGPoint.zero
            let noAnimation = false
            self.ko_webView.scrollView.setContentOffset(zeroOffset, animated: noAnimation)
        }
        scrollResetter()
        
        let delayCalculator: (CGFloat) -> TimeInterval = { height in
            let isHiding = (height == 0)
            let delay: TimeInterval = isHiding ? 0.1 : 0
            return delay
        }
        
        let delayTime = delayCalculator(keyboardHeight)
        let deadlineTime = DispatchTime.now() + delayTime
        
        DispatchQueue.main.asyncAfter(deadline: deadlineTime) { [weak self] in
            guard let self = self else { return }
            
            let durationAdjuster: (CGFloat, Double) -> Double = { height, originalDuration in
                let shouldAdjust = (height == 0)
                let adjustedDuration = shouldAdjust ? 0 : originalDuration
                return adjustedDuration
            }
            
            let finalDuration = durationAdjuster(keyboardHeight, duration)
            let scriptContent = self.ko_viewModel.ko_buildKeyboardInsetScript(height: keyboardHeight, duration: finalDuration)
            let completionHandler: (() -> Void)? = nil
            self.ko_evaluateJavaScript(scriptContent, completion: completionHandler)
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
        let navigationResolver: () -> UINavigationController? = {
            guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else { return nil }
            guard let window = appDelegate.window else { return nil }
            guard let navController = window.rootViewController as? UINavigationController else { return nil }
            return navController
        }
        
        guard let rootNavController = navigationResolver() else { return }
        
        let vcBuilder: ([String: String]) -> KoSimpleWebViewController = { dataMap in
            let viewController = KoSimpleWebViewController()
            
            let urlMapper: (String?) -> URL? = { urlString in
                guard let urlStr = urlString else { return nil }
                return URL(string: urlStr)
            }
            viewController.ko_url = urlMapper(dataMap["url"])
            
            let navBarHiddenChecker: (String?) -> Bool = { showValue in
                let shouldShow = (showValue == "1")
                let shouldHide = !shouldShow
                return shouldHide
            }
            viewController.ko_prefersNavigationBarHidden = navBarHiddenChecker(dataMap["show"])
            
            let titleOrEmpty = dataMap["title"] ?? ""
            viewController.title = titleOrEmpty
            
            return viewController
        }
        
        let targetVC = vcBuilder(data)
        let withAnimation = true
        rootNavController.pushViewController(targetVC, animated: withAnimation)
    }
    
    /// 展示Safari浏览器控制器
    func ko_presentSafariViewController(with url: URL) {
        let safariFactory: (URL) -> SFSafariViewController = { targetURL in
            let safariController = SFSafariViewController(url: targetURL)
            return safariController
        }
        
        let safariVC = safariFactory(url)
        let withAnimation = true
        let completionHandler: (() -> Void)? = nil
        present(safariVC, animated: withAnimation, completion: completionHandler)
    }
    
    /// 打开外部URL
    func ko_openExternalURL(_ url: URL) {
        let appInstance = UIApplication.shared
        let emptyOptions: [UIApplication.OpenExternalURLOptionsKey: Any] = [:]
        let noCompletion: ((Bool) -> Void)? = nil
        appInstance.open(url, options: emptyOptions, completionHandler: noCompletion)
    }
    
    /// 打开应用设置页面
    func ko_presentAppSettings() {
        let urlBuilder: () -> URL? = {
            let settingsURLString = UIApplication.openSettingsURLString
            let settingsURL = URL(string: settingsURLString)
            return settingsURL
        }
        
        guard let settingsURL = urlBuilder() else { return }
        
        let urlOpener: (URL) -> Void = { url in
            let application = UIApplication.shared
            application.open(url)
        }
        
        urlOpener(settingsURL)
    }
    
    /// 展示应用商店评价页面
    func ko_presentAppStoreReview() {
        let reviewStrategies: [() -> Bool] = [
            { [weak self] in
                guard self != nil else { return false }
                guard #available(iOS 14.0, *) else { return false }
                
                let sceneResolver: () -> UIWindowScene? = {
                    let appInstance = UIApplication.shared
                    let connectedScenes = appInstance.connectedScenes
                    let firstScene = connectedScenes.first
                    let windowScene = firstScene as? UIWindowScene
                    return windowScene
                }
                
                guard let targetScene = sceneResolver() else { return false }
                
                SKStoreReviewController.requestReview(in: targetScene)
                return true
            },
            { [weak self] in
                guard self != nil else { return false }
                
                let urlFormatter: (String) -> URL? = { appId in
                    let formatString = "https://apps.apple.com/app/id%@?action=write-review"
                    let urlString = String(format: formatString, appId)
                    let reviewURL = URL(string: urlString)
                    return reviewURL
                }
                
                let appIdentifier = KoApp.default.ko_appId
                guard let reviewURL = urlFormatter(appIdentifier) else { return false }
                
                let application = UIApplication.shared
                let emptyOptions: [UIApplication.OpenExternalURLOptionsKey: Any] = [:]
                let noHandler: ((Bool) -> Void)? = nil
                application.open(reviewURL, options: emptyOptions, completionHandler: noHandler)
                return true
            }
        ]
        
        for strategy in reviewStrategies {
            let succeeded = strategy()
            if succeeded { break }
        }
    }
    
    /// 切换到登录界面
    func ko_switchToLoginScreen() {
        let cleanupOperations: [() -> Void] = [
            {
                let container = KoDependencyContainer.default
                let userRepo = container.ko_userRepository
                userRepo.ko_clearUser()
            },
            {
                let pushService = KoRemotePushService.ko_shared
                let nilCompletion: String? = nil
                pushService.ko_finish(nilCompletion)
            },
            { [weak self] in
                guard let self = self else { return }
                let webView = self.ko_webView
                let nilDelegate: (any WKNavigationDelegate)? = nil
                webView?.navigationDelegate = nilDelegate
                let nilUIDelegate: (any WKUIDelegate)? = nil
                webView?.uiDelegate = nilUIDelegate
            },
            {
                let delegateResolver: () -> AppDelegate? = {
                    let application = UIApplication.shared
                    let appDelegate = application.delegate as? AppDelegate
                    return appDelegate
                }
                
                guard let delegate = delegateResolver() else { return }
                delegate.changeRootViewController()
            }
        ]
        
        cleanupOperations.forEach { $0() }
    }
}

extension KoWebViewController {
    /// 处理JavaScript消息事件
    func ko_handleScriptMessage(_ name: String, _ body: Any) {
        var messageHandlers: [String: (Any) -> Void] = [:]
        
        messageHandlers["EnableEdgePan"] = { [weak self] bodyData in
            guard let self = self else { return }
            self.ko_processEdgePan(bodyData)
        }
        
        messageHandlers["DidMoveToMainPage"] = { [weak self] _ in
            guard let self = self else { return }
            self.ko_processDidMoveToMain()
        }
        
        messageHandlers["newTppClose"] = { [weak self] _ in
            guard let self = self else { return }
            let script = "newTppClose();"
            let noHandler: (() -> Void)? = nil
            self.ko_evaluateJavaScript(script, completion: noHandler)
        }
        
        messageHandlers["openVipService"] = { [weak self] _ in
            guard let self = self else { return }
            let script = "openVipService();"
            let noHandler: (() -> Void)? = nil
            self.ko_evaluateJavaScript(script, completion: noHandler)
        }
        
        messageHandlers["recharge"] = { [weak self] _ in
            guard let self = self else { return }
            let script = "recharge();"
            let noHandler: (() -> Void)? = nil
            self.ko_evaluateJavaScript(script, completion: noHandler)
        }
        
        messageHandlers["Logout"] = { [weak self] _ in
            guard let self = self else { return }
            self.ko_switchToLoginScreen()
        }
        
        messageHandlers["OpenAppBrowser"] = { [weak self] bodyData in
            guard let self = self else { return }
            guard let urlStr = bodyData as? String, let url = URL(string: urlStr) else { return }
            self.ko_presentSafariViewController(with: url)
        }
        
        messageHandlers["OpenLink"] = { [weak self] bodyData in
            guard let self = self else { return }
            guard let urlStr = bodyData as? String, let url = URL(string: urlStr) else { return }
            self.ko_openExternalURL(url)
        }
        
        messageHandlers["LogPurchase"] = { [weak self] bodyData in
            guard let self = self else { return }
            guard let dictionary = bodyData as? [String: Any] else { return }
            self.ko_viewModel.ko_logPurchase(data: dictionary)
        }
        
        messageHandlers["OpenAppStoreReview"] = { [weak self] _ in
            guard let self = self else { return }
            self.ko_presentAppStoreReview()
        }
        
        messageHandlers["OpenAppSettings"] = { [weak self] _ in
            guard let self = self else { return }
            self.ko_presentAppSettings()
        }
        
        messageHandlers["OpenInternalWeb"] = { [weak self] bodyData in
            guard let self = self else { return }
            guard let dictionary = bodyData as? [String: String] else { return }
            self.ko_navigateToSimpleWeb(data: dictionary)
        }
        
        messageHandlers["UpdateLanguage"] = { [weak self] bodyData in
            guard let self = self else { return }
            guard let lang = bodyData as? String else { return }
            self.ko_container.ko_languageService.ko_setLanguageCode(lang)
        }
        
        messageHandlers["CallNativeAction"] = { [weak self] bodyData in
            guard let self = self else { return }
            self.ko_processCallNativeAction(bodyData)
        }
        
        messageHandlers["OpenAppPurchase"] = { [weak self] bodyData in
            guard let self = self else { return }
            guard let dictionary = bodyData as? [String: Any] else { return }
            self.ko_openInAppPurchase(data: dictionary)
        }
        
        guard let handler = messageHandlers[name] else { return }
        handler(body)
    }
    
    /// 处理边缘手势消息
    private func ko_processEdgePan(_ body: Any) {
        let dataExtractor: (Any) -> (String, String)? = { bodyData in
            guard let dict = bodyData as? [String: Any] else { return nil }
            guard let enable = dict["enable"] as? String else { return nil }
            guard let isLeftEdge = dict["left"] as? String else { return nil }
            return (enable, isLeftEdge)
        }
        
        guard let (enableStr, leftStr) = dataExtractor(body) else { return }
        
        let enableFlag = (enableStr == "1")
        let leftFlag = (leftStr == "1")
        ko_updateEdgePanGesture(enable: enableFlag, type: leftFlag)
        
        if enableFlag {
            let rechargeScript = "HttpTool.NativeToJs('recharge')"
            let noCompletion: (() -> Void)? = nil
            ko_evaluateJavaScript(rechargeScript, completion: noCompletion)
        }
    }
    
    /// 处理CallNativeAction消息
    private func ko_processCallNativeAction(_ body: Any) {
        let jsonParser: (Any) -> (String, [String: Any])? = { bodyData in
            guard let jsonString = bodyData as? String else { return nil }
            guard let data = jsonString.data(using: .utf8) else { return nil }
            guard let dict = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return nil }
            guard let action = dict["action"] as? String else { return nil }
            guard let param = dict["param"] as? [String: Any] else { return nil }
            return (action, param)
        }
        
        guard let (action, param) = jsonParser(body) else { return }
        ko_handleWebAction(action, param)
    }
    
    /// 处理DidMoveToMainPage消息
    private func ko_processDidMoveToMain() {
        ko_progressView?.ko_setProgress(progress: 1)
        
        let transitionDelay: TimeInterval = 0.1
        DispatchQueue.main.asyncAfter(deadline: .now() + transitionDelay) { [weak self] in
            guard let self = self, let launch = self.ko_launchView, self.ko_launchView?.superview != nil else { return }
            
            let transitionDuration: TimeInterval = 0.1
            let transitionOptions: UIView.AnimationOptions = [.transitionCrossDissolve, .curveEaseInOut]
            UIView.transition(from: launch, to: self.ko_webView, duration: transitionDuration, options: transitionOptions) { [weak self] _ in
                guard let self = self else { return }
                self.ko_launchView?.removeFromSuperview()
                self.ko_progressView?.removeFromSuperview()
                self.ko_launchView = nil
                self.ko_progressView = nil
            }
        }
        
        ko_didMoveToMain = true
        
        let scriptDelay: TimeInterval = 0.2
        DispatchQueue.main.asyncAfter(deadline: .now() + scriptDelay) { [weak self] in
            guard let self = self else { return }
            guard let js = self.ko_jsWhenMoveToMain else { return }
            self.ko_jsWhenMoveToMain = nil
            let noCompletion: (() -> Void)? = nil
            self.ko_evaluateJavaScript(js, completion: noCompletion)
        }
        
        KoRemotePushService.ko_shared.ko_evaluateJs = { [weak self] js in
            guard let self = self else { return }
            let noCompletion: (() -> Void)? = nil
            self.ko_evaluateJavaScript(js, completion: noCompletion)
        }
        
        KoRemotePushService.ko_shared.ko_onLocalPush = { [weak self] userInfo in
            guard let self = self else { return }
            self.ko_callNativeActionResult(action: "clickLocalNotification", code: 1, actionId: "0", extraData: userInfo)
        }
        
        KoRemotePushService.ko_shared.ko_onWebJsReady()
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
        let actionIdExtractor: ([String: Any]) -> String? = { parameters in
            return parameters["actionId"] as? String
        }
        
        guard let actionIdentifier = actionIdExtractor(param) else { return }
        
        var actionHandlers: [String: ([String: Any], String) -> Void] = [:]
        
        actionHandlers["saveImage"] = { [weak self] parameters, actId in
            guard let self = self else { return }
            self.ko_processSaveImage(parameters, actId)
        }
        
        actionHandlers["shareToNotes"] = { [weak self] parameters, actId in
            guard let self = self else { return }
            guard let text = parameters["text"] as? String else { return }
            self.ko_shareToNotes(text: text, actionId: actId)
        }
        
        actionHandlers["sendLocalNotification"] = { [weak self] parameters, actId in
            guard let self = self else { return }
            self.ko_processSendNotification(action, parameters, actId)
        }
        
        actionHandlers["silenceLogin"] = { [weak self] parameters, _ in
            guard let self = self else { return }
            self.ko_handleSilenceLogin(action, parameters)
        }
        
        actionHandlers["toCLogout"] = { [weak self] _, _ in
            guard let self = self else { return }
            self.ko_processToCLogout()
        }
        
        actionHandlers["isTestFlightInstalled"] = { [weak self] _, actId in
            guard let self = self else { return }
            self.ko_checkTestFlightInstalled(action, actId)
        }
        
        actionHandlers["onPurchase"] = { [weak self] _, actId in
            guard let self = self else { return }
            let successCode = 1
            let noData: [String: Any]? = nil
            self.ko_callNativeActionResult(action: action, code: successCode, actionId: actId, extraData: noData)
        }
        
        actionHandlers["onCreateOrder"] = { [weak self] _, actId in
            guard let self = self else { return }
            let analyticsService = self.ko_container.ko_analyticsService
            analyticsService.ko_ajCreateOrderEvent()
            let successCode = 1
            let noData: [String: Any]? = nil
            self.ko_callNativeActionResult(action: action, code: successCode, actionId: actId, extraData: noData)
        }
        
        guard let handler = actionHandlers[action] else { return }
        handler(param, actionIdentifier)
    }
    
    /// 处理保存图片动作
    private func ko_processSaveImage(_ param: [String: Any], _ actionId: String) {
        let imageDataExtractor: ([String: Any]) -> (CGFloat, String, String)? = { parameters in
            guard let width = parameters["width"] as? CGFloat else { return nil }
            guard let qrUrl = parameters["qrUrl"] as? String else { return nil }
            guard let text = parameters["text"] as? String else { return nil }
            return (width, qrUrl, text)
        }
        
        guard let (imageWidth, qrCodeUrl, imageText) = imageDataExtractor(param) else { return }
        ko_generateAndSaveQRCodeImage(width: imageWidth, qrUrl: qrCodeUrl, text: imageText, actionId: actionId)
    }
    
    /// 处理发送通知动作
    private func ko_processSendNotification(_ action: String, _ param: [String: Any], _ actionId: String) {
        let notificationDataExtractor: ([String: Any]) -> (String, String, String)? = { parameters in
            guard let title = parameters["title"] as? String else { return nil }
            guard let content = parameters["content"] as? String else { return nil }
            guard let payload = parameters["payload"] as? String else { return nil }
            return (title, content, payload)
        }
        
        guard let (notifTitle, notifContent, notifPayload) = notificationDataExtractor(param) else {
            let failureCode = 0
            let errorData: [String: Any] = ["error": "Invalid parameters"]
            ko_callNativeActionResult(action: action, code: failureCode, actionId: actionId, extraData: errorData)
            return
        }
        
        ko_sendLocalNotification(title: notifTitle, content: notifContent, payload: notifPayload, actionId: actionId)
    }
    
    /// 处理toC登出动作
    private func ko_processToCLogout() {
        let operations: [() -> Void] = [
            {
                let defaults = UserDefaults.standard
                let toCValue = true
                let toCKey = "toC"
                defaults.set(toCValue, forKey: toCKey)
            },
            {
                let container = KoDependencyContainer.default
                let userRepository = container.ko_userRepository
                userRepository.ko_clearUser()
            }
        ]
        operations.forEach { $0() }
    }
    
    /// 检查TestFlight是否安装
    private func ko_checkTestFlightInstalled(_ action: String, _ actionId: String) {
        let testFlightChecker: () -> Bool = {
            let testFlightScheme = "itms-beta://"
            guard let testFlightURL = URL(string: testFlightScheme) else { return false }
            let application = UIApplication.shared
            let canOpen = application.canOpenURL(testFlightURL)
            return canOpen
        }
        
        let isInstalled = testFlightChecker()
        let resultCode = isInstalled ? 1 : 0
        let noExtraData: [String: Any]? = nil
        ko_callNativeActionResult(action: action, code: resultCode, actionId: actionId, extraData: noExtraData)
    }
    
    private func ko_showLoginMessage(_ message: String?) {
        let messageValidator: (String?) -> String? = { text in
            guard let msg = text else { return nil }
            let isEmpty = msg.isEmpty
            guard !isEmpty else { return nil }
            return msg
        }
        
        guard let validMessage = messageValidator(message) else { return }
        
        let alertBuilder: (String) -> UIAlertController = { messageText in
            let noTitle: String? = nil
            let alertStyle = UIAlertController.Style.alert
            let alertController = UIAlertController(title: noTitle, message: messageText, preferredStyle: alertStyle)
            
            let okText = KoStringUtil.ko_localized(text: "OK")
            let defaultStyle = UIAlertAction.Style.default
            let noHandler: ((UIAlertAction) -> Void)? = nil
            let okAction = UIAlertAction(title: okText, style: defaultStyle, handler: noHandler)
            alertController.addAction(okAction)
            
            return alertController
        }
        
        let alertController = alertBuilder(validMessage)
        let withAnimation = true
        let noCompletion: (() -> Void)? = nil
        present(alertController, animated: withAnimation, completion: noCompletion)
    }
    
    /// 启动应用内购买流程
    private func ko_openInAppPurchase(data: [String: Any]) {
        let goodsCodeExtractor: ([String: Any]) -> String? = { dataMap in
            return dataMap["goodsCode"] as? String
        }
        
        guard let productCode = goodsCodeExtractor(data) else { return }
        
        let logSetup: () -> Void = { [weak self] in
            guard let self = self else { return }
            let orderRepo = self.ko_container.ko_orderRepository
            orderRepo.ko_addLog = { [weak self] json in
                guard let self = self else { return }
                let logScript = self.ko_viewModel.ko_buildIapLogScript(json: json)
                let mainQueue = DispatchQueue.main
                mainQueue.async {
                    let noCompletion: (() -> Void)? = nil
                    self.ko_evaluateJavaScript(logScript, completion: noCompletion)
                }
            }
        }
        logSetup()
        
        let paramBuilder: ([String: Any], String) -> [String: String] = { dataMap, code in
            var parameters: [String: String] = [:]
            parameters["goodsCode"] = code
            parameters["payChannel"] = "IAP"
            
            let paySourceExtractor: ([String: Any]) -> String = { map in
                return (map["paySource"] as? String) ?? ""
            }
            parameters["entry"] = paySourceExtractor(dataMap)
            
            let invitationExtractor: ([String: Any]) -> String = { map in
                return (map["invitationId"] as? String) ?? ""
            }
            parameters["source"] = invitationExtractor(dataMap)
            
            return parameters
        }
        
        let purchaseParams = paramBuilder(data, productCode)
        SVProgressHUD.show()
        
        let statusHandlers: [String: (Any) -> Void] = ko_buildPurchaseStatusHandlers()
        
        let iapService = ko_container.ko_iapService
        iapService.ko_startPurchase(data: purchaseParams) { [weak self] status, responseData in
            guard let self = self else { return }
            guard let handler = statusHandlers[status] else {
                SVProgressHUD.dismiss()
                return
            }
            handler(responseData)
        }
    }
    
    /// 构建购买状态处理器
    private func ko_buildPurchaseStatusHandlers() -> [String: (Any) -> Void] {
        var handlers: [String: (Any) -> Void] = [:]
        
        handlers["success"] = { [weak self] data in
            guard let self = self else { return }
            SVProgressHUD.dismiss()
            
            guard let orderData = data as? [String: Any] else { return }
            
            let successAction = "iapSuccess"
            let successCode = 1
            let defaultActionId = "0"
            self.ko_callNativeActionResult(action: successAction, code: successCode, actionId: defaultActionId, extraData: orderData)
        }
        
        handlers["failed"] = { data in
            let errorMessageHandler: (Any) -> String = { responseData in
                if let errorMsg = responseData as? String {
                    return errorMsg
                } else {
                    return KoStringUtil.ko_localized(text: "Purchase failed")
                }
            }
            
            let statusMessage = errorMessageHandler(data)
            SVProgressHUD.showInfo(withStatus: statusMessage)
        }
        
        return handlers
    }
    
    
    /// 处理登录响应结果
    func ko_handleLoginResp(_ data: [String: Any], action: String, param: [String: Any]) {
        let responseParser: ([String: Any]) -> (Bool, String?, String?) = { [weak self] responseData in
            guard let self = self else { return (false, nil, nil) }
            let result = self.ko_viewModel.ko_handleLoginResponse(data: responseData)
            return (result.success, result.jsScript, result.message)
        }
        
        let (isSuccess, jsScript, errorMessage) = responseParser(data)
        
        let responseStrategies: [Bool: () -> Void] = [
            true: { [weak self] in
                guard let self = self else { return }
                self.ko_handleSuccessResponse(jsScript, action, param)
            },
            false: { [weak self] in
                guard let self = self else { return }
                self.ko_handleFailureResponse(errorMessage, action, param)
            }
        ]
        
        guard let strategy = responseStrategies[isSuccess] else { return }
        strategy()
    }
    
    /// 处理成功响应
    private func ko_handleSuccessResponse(_ jsScript: String?, _ action: String, _ param: [String: Any]) {
        let scriptExecutor: (String?) -> Void = { [weak self] script in
            guard let self = self, let validScript = script else { return }
            let noCompletion: (() -> Void)? = nil
            self.ko_evaluateJavaScript(validScript, completion: noCompletion)
        }
        scriptExecutor(jsScript)
        
        let defaultsCleaner: () -> Void = {
            let defaults = UserDefaults.standard
            let toCKey = "toC"
            defaults.removeObject(forKey: toCKey)
        }
        defaultsCleaner()
        
        let delayTime: TimeInterval = 1
        let deadline = DispatchTime.now() + delayTime
        DispatchQueue.main.asyncAfter(deadline: deadline) { [weak self] in
            guard let self = self else { return }
            let actionIdExtractor: ([String: Any]) -> String = { parameters in
                return (parameters["actionId"] as? String) ?? ""
            }
            let actionIdentifier = actionIdExtractor(param)
            let successCode = 1
            self.ko_callNativeActionResult(action: action, code: successCode, actionId: actionIdentifier)
        }
    }
    
    /// 处理失败响应
    private func ko_handleFailureResponse(_ errorMessage: String?, _ action: String, _ param: [String: Any]) {
        ko_viewModel.ko_isNetworkAvailable { [weak self] networkAvailable in
            guard let self = self else { return }
            
            let messageDisplayer: (Bool, String?) -> Void = { [weak self] isAvailable, message in
                guard let self = self else { return }
                
                switch isAvailable {
                case true:
                    let messageResolver: (String?) -> String = { msg in
                        guard let validMsg = msg, !validMsg.isEmpty else {
                            return KoStringUtil.ko_localized(text: "No Internet Connection")
                        }
                        return validMsg
                    }
                    let displayMessage = messageResolver(message)
                    self.ko_showLoginMessage(displayMessage)
                case false:
                    self.ko_showNetworkAlert()
                }
            }
            
            messageDisplayer(networkAvailable, errorMessage)
            
            let mainQueue = DispatchQueue.main
            mainQueue.async { [weak self] in
                guard let self = self else { return }
                let actionIdGetter: ([String: Any]) -> String = { parameters in
                    return (parameters["actionId"] as? String) ?? ""
                }
                let actionIdentifier = actionIdGetter(param)
                let failureCode = 0
                self.ko_callNativeActionResult(action: action, code: failureCode, actionId: actionIdentifier)
            }
        }
    }
    
    /// 显示网络异常警告框
    func ko_showNetworkAlert() {
        let alertContentBuilder: () -> (String, String) = {
            let titleText = KoStringUtil.ko_localized(text: "No Network Connection")
            let messageText = KoStringUtil.ko_localized(text: "No network connection. Please check your internet settings.")
            return (titleText, messageText)
        }
        
        let (alertTitle, alertMessage) = alertContentBuilder()
        let alertStyle = UIAlertController.Style.alert
        let alertController = UIAlertController(title: alertTitle, message: alertMessage, preferredStyle: alertStyle)
        
        let actionBuilders: [() -> UIAlertAction] = [
            {
                let cancelText = KoStringUtil.ko_localized(text: "Cancel")
                let cancelStyle = UIAlertAction.Style.cancel
                let noHandler: ((UIAlertAction) -> Void)? = nil
                return UIAlertAction(title: cancelText, style: cancelStyle, handler: noHandler)
            },
            {
                let settingsText = KoStringUtil.ko_localized(text: "Open Settings")
                let defaultStyle = UIAlertAction.Style.default
                let settingsHandler: (UIAlertAction) -> Void = { _ in
                    let urlString = UIApplication.openSettingsURLString
                    guard let settingsURL = URL(string: urlString) else { return }
                    let application = UIApplication.shared
                    application.open(settingsURL)
                }
                return UIAlertAction(title: settingsText, style: defaultStyle, handler: settingsHandler)
            }
        ]
        
        actionBuilders.forEach { builder in
            let action = builder()
            alertController.addAction(action)
        }
        
        let withAnimation = true
        let noCompletion: (() -> Void)? = nil
        present(alertController, animated: withAnimation, completion: noCompletion)
    }
    
    
    func ko_handleSilenceLogin(_ action: String, _ param: [String: Any]) {
        let authServiceProvider: () -> Any = {
            let container = KoDependencyContainer.default
            let authService = container.ko_authService
            return authService
        }
        
        let authService = authServiceProvider() as? KoAuthService
        let noInviteCode: String? = nil
        
        let loginResponseHandler: (String, [String: Any]) -> ([String: Any]) -> Void = { [weak self] actionName, parameters in
            return { [weak self] responseData in
                guard let self = self else { return }
                self.ko_handleLoginResp(responseData, action: actionName, param: parameters)
            }
        }
        
        let responseHandler = loginResponseHandler(action, param)
        authService?.ko_manualLogin(inviteCode: noInviteCode, completion: responseHandler)
    }
    
    // 通知发送
    func ko_sendLocalNotification(title: String, content: String, payload: String, actionId: String) {
        let notificationSender: () -> Void = { [weak self] in
            guard let self = self else { return }
            let viewModel = self.ko_viewModel
            
            let completionBuilder: (String) -> (Bool, String?) -> Void = { [weak self] actId in
                return { [weak self] isSuccess, errorMsg in
                    guard let self = self else { return }
                    
                    let extraDataBuilder: (String?) -> [String: Any]? = { error in
                        guard let errorMessage = error else { return nil }
                        var errorData: [String: Any] = [:]
                        errorData["error"] = errorMessage
                        return errorData
                    }
                    
                    let extraData = extraDataBuilder(errorMsg)
                    let actionName = "sendLocalNotification"
                    let resultCode = isSuccess ? 1 : 0
                    
                    self.ko_callNativeActionResult(action: actionName, code: resultCode, actionId: actId, extraData: extraData)
                }
            }
            
            let completionHandler = completionBuilder(actionId)
            viewModel.ko_sendLocalNotification(title: title, content: content, payload: payload, completion: completionHandler)
        }
        
        notificationSender()
    }
    
    func ko_getKeyWindowRootViewController() -> UIViewController? {
        let resolvers: [() -> UIViewController?] = [
            {
                guard #available(iOS 13.0, *) else { return nil }
                
                let sceneResolver: () -> UIViewController? = {
                    let application = UIApplication.shared
                    let scenes = application.connectedScenes
                    
                    let windowSceneMapper: (UIScene) -> UIWindowScene? = { scene in
                        return scene as? UIWindowScene
                    }
                    let windowScenes = scenes.compactMap(windowSceneMapper)
                    
                    let windowsExtractor: (UIWindowScene) -> [UIWindow] = { windowScene in
                        return windowScene.windows
                    }
                    let allWindows = windowScenes.flatMap(windowsExtractor)
                    
                    let keyWindowFilter: (UIWindow) -> Bool = { window in
                        return window.isKeyWindow
                    }
                    let keyWindow = allWindows.first(where: keyWindowFilter)
                    
                    return keyWindow?.rootViewController
                }
                
                return sceneResolver()
            },
            {
                let application = UIApplication.shared
                let keyWindow = application.keyWindow
                return keyWindow?.rootViewController
            }
        ]
        
        for resolver in resolvers {
            let result = resolver()
            if result != nil {
                return result
            }
        }
        
        return nil
    }
    
    /// 通用保存到备忘录
    func ko_shareToNotes(text: String, actionId: String) {
        let mainQueue = DispatchQueue.main
        mainQueue.async { [weak self] in
            guard let self = self else { return }
            
            let activityItemsBuilder: (String) -> [Any] = { textContent in
                var items: [Any] = []
                items.append(textContent)
                return items
            }
            
            let activityItems = activityItemsBuilder(text)
            let noApplicationActivities: [UIActivity]? = nil
            let activityController = UIActivityViewController(activityItems: activityItems, applicationActivities: noApplicationActivities)
            
            let completionBuilder: (String) -> UIActivityViewController.CompletionWithItemsHandler = { [weak self] actId in
                return { activityType, isCompleted, returnedItems, error in
                    guard let self = self else { return }
                    
                    let resultAnalyzer: (UIActivity.ActivityType?, Bool, Error?) -> (Int, [String: Any]?) = { type, completed, err in
                        var resultCode = 0
                        var extraData: [String: Any]? = nil
                        
                        let successChecker: (UIActivity.ActivityType?, Bool) -> Bool = { actType, isCompleted in
                            guard isCompleted else { return false }
                            guard let typeValue = actType else { return false }
                            let notesExtension = "com.apple.mobilenotes.SharingExtension"
                            return typeValue.rawValue == notesExtension
                        }
                        
                        let isSuccess = successChecker(type, completed)
                        if isSuccess {
                            resultCode = 1
                        } else if let errorObj = err {
                            let errorMessage = errorObj.localizedDescription
                            var errorMap: [String: Any] = [:]
                            errorMap["error"] = errorMessage
                            extraData = errorMap
                        }
                        
                        return (resultCode, extraData)
                    }
                    
                    let (code, extra) = resultAnalyzer(activityType, isCompleted, error)
                    let actionName = "shareToNotes"
                    self.ko_callNativeActionResult(action: actionName, code: code, actionId: actId, extraData: extra)
                }
            }
            
            activityController.completionWithItemsHandler = completionBuilder(actionId)
            
            let presenterFinder: () -> UIViewController? = { [weak self] in
                guard let self = self else { return nil }
                return self.ko_getKeyWindowRootViewController()
            }
            
            guard let presenter = presenterFinder() else { return }
            let withAnimation = true
            let noCompletion: (() -> Void)? = nil
            presenter.present(activityController, animated: withAnimation, completion: noCompletion)
        }
    }

    /// 通用回调 Flutter Web 方法
    func ko_callNativeActionResult(action: String, code: Int, actionId: String, extraData: [String: Any]? = nil) {
        let scriptBuilder: (String, Int, String, [String: Any]?) -> String? = { [weak self] actionName, resultCode, actId, extra in
            guard let self = self else { return nil }
            let viewModel = self.ko_viewModel
            let jsScript = viewModel.ko_buildNativeActionResult(action: actionName, code: resultCode, actionId: actId, extraData: extra)
            return jsScript
        }
        
        guard let jsScript = scriptBuilder(action, code, actionId, extraData) else { return }
        
        let executor: (String) -> Void = { [weak self] script in
            guard let self = self else { return }
            let mainQueue = DispatchQueue.main
            mainQueue.async { [weak self] in
                guard let self = self else { return }
                let noCompletion: (() -> Void)? = nil
                self.ko_evaluateJavaScript(script, completion: noCompletion)
            }
        }
        
        executor(jsScript)
    }

    func ko_generateAndSaveQRCodeImage(width: CGFloat, qrUrl: String, text: String, actionId: String) {
        let completionBuilder: (String) -> (Bool, String?) -> Void = { [weak self] actId in
            return { [weak self] isSuccess, errorMessage in
                guard let self = self else { return }
                
                let extraDataBuilder: (String?) -> [String: Any]? = { error in
                    guard let errorMsg = error else { return nil }
                    var errorData: [String: Any] = [:]
                    errorData["error"] = errorMsg
                    return errorData
                }
                
                let extraData = extraDataBuilder(errorMessage)
                let actionName = "saveImage"
                let resultCode = isSuccess ? 1 : 0
                
                let resultCallback: (String, Int, String, [String: Any]?) -> Void = { [weak self] action, code, actionIdentifier, extra in
                    guard let self = self else { return }
                    self.ko_callNativeActionResult(action: action, code: code, actionId: actionIdentifier, extraData: extra)
                }
                
                resultCallback(actionName, resultCode, actId, extraData)
            }
        }
        
        let completionHandler = completionBuilder(actionId)
        
        let imageGenerator: () -> Void = { [weak self] in
            guard let self = self else { return }
            let viewModel = self.ko_viewModel
            viewModel.ko_generateAndSaveQRCodeImage(width: width, qrUrl: qrUrl, text: text, completion: completionHandler)
        }
        
        imageGenerator()
    }
}
